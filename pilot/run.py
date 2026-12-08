"""Nordbench paired harness pilot. Python 3.11+ and local Docker Engine."""
import argparse
import difflib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
import uuid
from decimal import Decimal
from pathlib import Path

TASKS = Path(__file__).resolve().parent / "tasks"
HARNESSES = ("freehand", "codex")


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def usage(harness, log, model):
    """Only price completed telemetry. A truncated run can have unreported spend."""
    events = [json.loads(line) for line in log.splitlines() if line.strip()]
    if harness == "freehand":
        last = events[-1]
        if last["type"] != "result" or last["model"] != model:
            raise ValueError("missing final result or different model")
        totals = last["usage"]
        keys = ("input_tokens", "cached_tokens", "output_tokens")
    else:
        turns = [e["usage"] for e in events if e["type"] == "turn.completed"]
        if not turns or events[-1]["type"] != "turn.completed":
            raise ValueError("missing final turn")
        keys = ("input_tokens", "cached_input_tokens", "output_tokens")
        totals = {k: sum(turn[k] for turn in turns) for k in keys}
    counts = tuple(totals[k] for k in keys)
    if any(type(n) is not int or n < 0 for n in counts) or counts[1] > counts[0]:
        raise ValueError("invalid usage")
    return counts


def price(counts, rates):
    total, cached, output = counts
    return sum(Decimal(rate) * n for rate, n in zip(rates, (total-cached, cached, output))) / 1_000_000


def container(image, mounts, command, timeout, *, grading=False):
    name = "nordbench-" + uuid.uuid4().hex
    args = ["docker", "run", "--rm", "--name", name, "--user", f"{os.getuid()}:{os.getgid()}",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256",
            "--memory=2g", "--cpus=2", "--read-only", "--tmpfs", "/tmp:rw,exec,mode=1777",
            "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1", "-w", "/work"]
    if grading:
        args += ["--network=none"]
    else:
        args += ["-e", "OPENAI_API_KEY", "-e", "CODEX_API_KEY"]
    for source, target in mounts:
        args += ["-v", f"{source}:{target}"]
    try:
        return subprocess.run(args + [image] + command, capture_output=True,
                              timeout=timeout, env={**os.environ, "CODEX_API_KEY": os.environ.get("OPENAI_API_KEY", "")})
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def attempt(cfg, root, task, harness, repeat):
    ident = uuid.uuid4().hex
    dest = root / "runs" / ident
    dest.mkdir(parents=True)
    record = dict(task=task.name, harness=harness, repeat=repeat, tests=False, usd=None)
    save(dest / "result.json", record)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for file in ("subject.py", "public.py"):
            shutil.copyfile(task / file, work / file)
        prompt = (task / "issue.txt").read_text().strip() + " Edit only subject.py. Run python3 public.py."
        model, effort = cfg["model"], cfg["effort"]
        if harness == "freehand":
            cmd = ["freehand", "--provider", "openai", "--model", model, "--effort", effort, "--json", "-p", prompt]
        else:
            cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "--json",
                   "-m", model, "-c", f'model_reasoning_effort="{effort}"', prompt]
        start = time.monotonic()
        try:
            run = container(cfg["image"], [(work, "/work:rw")], cmd, cfg["timeout"])
            record["seconds"] = round(time.monotonic()-start, 2)
            (dest / "events.jsonl").write_bytes(run.stdout)
            (dest / "stderr.log").write_bytes(run.stderr)
            try:
                counts = usage(harness, run.stdout, model)
                record.update(tokens=counts, usd=str(price(counts, cfg["rates"])))
            except (ValueError, KeyError, IndexError, TypeError) as error:
                record["meter_error"] = str(error)
            if run.returncode:
                raise ValueError(f"harness exit {run.returncode}")
            patch = work / "subject.py"
            if not stat.S_ISREG(patch.lstat().st_mode) or patch.stat().st_size > 100_000:
                raise ValueError("invalid patch file")
            before = (task / "subject.py").read_text().splitlines(True)
            after = patch.read_text().splitlines(True)
            diff = "".join(difflib.unified_diff(before, after, "a/subject.py", "b/subject.py"))
            (root / "review" / f"{ident}.diff").write_text(diff)
            if diff:
                with tempfile.TemporaryDirectory() as clean:
                    grade = Path(clean)
                    shutil.copyfile(patch, grade / "subject.py")
                    for test in ("public.py", "hidden.py"):
                        shutil.copyfile(task / test, grade / test)
                    result = container(cfg["image"], [(grade, "/work:ro")],
                                       ["sh", "-ec", "python3 public.py && python3 hidden.py"], 30, grading=True)
                    record["tests"] = result.returncode == 0
                    (dest / "grader.log").write_bytes(result.stdout + result.stderr)
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            record["error"] = str(error)
        finally:
            save(dest / "result.json", record)
    return record


def report(root):
    cfg = json.loads((root / "config.json").read_text())
    rows = [(p.parent.name, json.loads(p.read_text())) for p in root.glob("runs/*/result.json")]
    decisions = json.loads((root / "decisions.json").read_text())
    for harness in HARNESSES:
        group = [(i, r) for i, r in rows if r["harness"] == harness]
        accepted = sum(r["tests"] and decisions.get(i) == "accept" for i, r in group)
        pending = sum(r["tests"] and decisions.get(i) not in ("accept", "reject") for i, r in group)
        unknown = sum(r["usd"] is None for _, r in group)
        expected = len(cfg["tasks"]) * cfg["repeats"]
        total = sum((Decimal(r["usd"]) for _, r in group if r["usd"] is not None), Decimal(0))
        ready = len(group) == expected and not pending and not unknown
        ratio = str(total / accepted) if ready and accepted else None
        print(json.dumps(dict(harness=harness, attempts=len(group), expected=expected, accepted=accepted,
                              pending_reviews=pending, unknown_costs=unknown, known_usd=str(total),
                              complete=ready, usd_per_accepted_patch=ratio)))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("out", type=Path)
    run.add_argument("--model", required=True, help="exact OpenAI model snapshot supported by both clients")
    run.add_argument("--image", required=True)
    run.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    run.add_argument("--rates", nargs=3, required=True, metavar=("INPUT", "CACHED", "OUTPUT"))
    run.add_argument("--repeats", type=int, default=3)
    run.add_argument("--timeout", type=int, default=600)
    sub.add_parser("report").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.action == "report":
        return report(args.out)
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("set OPENAI_API_KEY for both clients")
    if min(args.repeats, args.timeout) < 1 or any(not Decimal(x).is_finite() or Decimal(x) < 0 for x in args.rates):
        parser.error("invalid limits or rates")
    image = subprocess.check_output(["docker", "image", "inspect", "-f", "{{.Id}}", args.image], text=True).strip()
    tasks = sorted(TASKS.iterdir())
    cfg = dict(image=image, model=args.model, effort=args.effort, rates=args.rates, repeats=args.repeats,
               timeout=args.timeout, tasks=[t.name for t in tasks])
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review").mkdir()
    save(args.out / "config.json", cfg)
    save(args.out / "decisions.json", {})
    for repeat in range(args.repeats):
        for index, task in enumerate(tasks):
            order = HARNESSES[::-1] if (index + repeat) % 2 else HARNESSES
            for harness in order:
                row = attempt(cfg, args.out, task, harness, repeat + 1)
                if row["usd"] is None:
                    print("Stopped on missing accounting. Inspect the trace before spending more.")
                    return 1
    report(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
