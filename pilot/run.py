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
from decimal import Decimal, InvalidOperation
from pathlib import Path

from collector import ENDPOINT, collect
from billing import RATE_KEYS, checked, combined, rate_card, reconcile

TASKS = Path(__file__).resolve().parent / "tasks"
HARNESSES = ("freehand", "codex")
CLI_VERSIONS = {"freehand": "0.1.5", "codex": "0.177.4"}
API_BASE = ENDPOINT
SERVICE_TIER = "default"  # API spelling for explicit Standard processing
FREEHAND_CONFIG = {
    "provider": "openai-responses", "auth": "api_key",
    "api_base": API_BASE, "api_key_env": "OPENAI_API_KEY",
    "service_tier": SERVICE_TIER,
}


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def usage(harness, log, model):
    """Only price completed telemetry. A truncated run can have unreported spend."""
    events = [json.loads(line) for line in log.splitlines() if line.strip()]
    if not events:
        raise ValueError("empty CLI log")
    if harness == "freehand":
        last = events[-1]
        if last["type"] != "result" or last["model"] != model:
            raise ValueError("missing final result or different model")
        totals = last["usage"]
        return checked(totals["input_tokens"], totals["cached_tokens"],
                       totals["cache_write_tokens"], totals["output_tokens"],
                       model_calls=totals.get("model_calls"))
    if harness != "codex" or not events or events[-1]["type"] != "turn.completed":
        raise ValueError("missing final turn")
    turns = [e["usage"] for e in events if e["type"] == "turn.completed"]
    return combined([checked(t["input_tokens"], t["cached_input_tokens"],
                             t["cache_write_input_tokens"], t["output_tokens"]) for t in turns])


def worker_command(harness, model, effort, prompt):
    if harness == "freehand":
        return ["freehand", "--provider", FREEHAND_CONFIG["provider"], "--model", model,
                "--effort", effort, "--json", "-p", prompt]
    if harness == "codex":
        return ["codex", "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "--json",
                "-m", model, "-c", f'model_reasoning_effort="{effort}"',
                "-c", f'service_tier="{SERVICE_TIER}"', "-c", 'model_provider="openai"',
                "-c", f'openai_base_url="{API_BASE}"', "-c", 'forced_login_method="api"', prompt]
    raise ValueError(f"unknown harness: {harness}")


def container_command(command):
    if command[0] != "freehand":
        return command
    # Freehand 0.1.5 exposes service_tier through config.json, not a CLI flag.
    # Write only non-secret configuration into the fresh, writable tmpfs HOME.
    script = (
        "import os, sys; from pathlib import Path; "
        "home = Path.home() / '.freehand'; home.mkdir(mode=0o700, parents=True, exist_ok=True); "
        "os.environ['FREEHAND_HOME'] = str(home); "
        "(home / 'config.json').write_text(sys.argv[1]); "
        "os.execvp(sys.argv[2], sys.argv[2:])"
    )
    return ["python3", "-B", "-c", script, json.dumps(FREEHAND_CONFIG), *command]


def container(image, mounts, command, timeout, *, grading=False, offline=False, relay=None):
    name = "nordbench-" + uuid.uuid4().hex
    args = ["docker", "run", "--rm", "--pull=never", "--name", name, "--user", f"{os.getuid()}:{os.getgid()}",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256",
            "--memory=2g", "--cpus=2", "--read-only", "--tmpfs", "/tmp:rw,exec,mode=1777",
            "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1", "-w", "/work"]
    env = {"PATH": os.defpath}
    if grading or offline:
        args += ["--network=none"]
    elif relay:
        args += ["--network=container:" + relay, "-e", "OPENAI_API_KEY=DUMMY_ONLY",
                 "-e", "CODEX_API_KEY=DUMMY_ONLY"]
    else:
        raise ValueError("controlled egress required")
    for source, target in mounts:
        args += ["-v", f"{source}:{target}"]
    try:
        return subprocess.run(args + [image] + container_command(command), capture_output=True,
                              timeout=timeout, env=env)
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, env=env)


def cli_preflight(image, model, effort):
    """Keyless executable/version and argument parser probe; not a provider request."""
    versions = {}
    with tempfile.TemporaryDirectory() as temp:
        mounts = [(temp, "/work:ro")]
        for harness, expected in CLI_VERSIONS.items():
            label = "codex-cli" if harness == "codex" else "freehand"
            try:
                version = container(image, mounts, [harness, "--version"], 30, offline=True)
                output = version.stdout.decode(errors="replace").strip()
                if version.returncode or output != f"{label} {expected}":
                    raise ValueError(f"{harness} expected {label} {expected}; got {output!r} "
                                     f"(exit {version.returncode})")
                # Help goes last so the Freehand parser processes the actual options
                # first. Codex help does not load/validate typed TOML or contact OpenAI.
                cmd = worker_command(harness, model, effort, "offline compatibility probe")
                probe = container(image, mounts, cmd + ["--help"], 30, offline=True)
                if probe.returncode or not probe.stdout.strip():
                    detail = probe.stderr.decode(errors="replace").strip()[-1000:]
                    raise ValueError(f"{harness} CLI compatibility check failed (exit {probe.returncode}): {detail}")
            except (subprocess.TimeoutExpired, OSError) as exc:
                raise ValueError(f"{harness} offline CLI check failed: {exc}") from exc
            versions[harness] = expected
    return dict(image=image, model_requested=model, effort_requested=effort,
                service_tier_requested=SERVICE_TIER, cli_versions=versions,
                cli_parser_check="passed", provider_verified=False)


def captured(data):
    """TimeoutExpired may provide partial bytes, or no output at all."""
    return data.encode() if isinstance(data, str) else (data or b"")


def grade_tests(image, grade, dest):
    """Require each original test script to return normally, not merely exit 0.

    A candidate shares the test interpreter; this is a completion check, not
    a tamper-proof sandbox. Human blind review remains mandatory.
    """
    passed = True
    for test in ("public.py", "hidden.py"):
        marker = "NORDBENCH_TEST_COMPLETE_" + uuid.uuid4().hex
        completion = "\n" + marker
        script = (
            "import runpy; "
            f"runpy.run_path({test!r}, run_name='__main__'); "
            f"print({completion!r}, flush=True)"
        )
        try:
            result = container(image, [(grade, "/work:ro")],
                               ["python3", "-B", "-E", "-c", script], 30, grading=True)
            stdout, stderr = result.stdout, result.stderr
            lines = stdout.splitlines()
            ok = result.returncode == 0 and bool(lines) and lines[-1] == marker.encode()
        except subprocess.TimeoutExpired as error:
            stdout, stderr = captured(error.stdout), captured(error.stderr)
            stderr += b"\nGrader timed out.\n"
            ok = False
        (dest / f"grader-{test}.stdout.log").write_bytes(stdout)
        (dest / f"grader-{test}.stderr.log").write_bytes(stderr)
        passed = passed and ok
    return passed



def attempt(cfg, root, task, harness, repeat, *, seen=None):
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
        cmd = worker_command(harness, model, effort, prompt)
        start = time.monotonic()
        try:
            run = collect(cfg, dest, harness, lambda relay: container(
                cfg["image"], [(work, "/work:rw")], cmd, cfg["timeout"], relay=relay))
            record["seconds"] = round(time.monotonic()-start, 2)
            (dest / "events.jsonl").write_bytes(run.stdout)
            (dest / "stderr.log").write_bytes(run.stderr)
            try:
                counts = usage(harness, run.stdout, model)
                record["tokens"] = counts._asdict()
                ledger = json.loads((dest / "provider-usage.json").read_text())
                cost, charges = reconcile(counts, ledger, cfg, harness, ident,
                                          seen if seen is not None else set())
                record.update(usd=str(cost), requests=charges)
            except (ValueError, KeyError, IndexError, TypeError, OSError, AttributeError, InvalidOperation) as error:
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
                    record["tests"] = grade_tests(cfg["image"], grade, dest)
        except subprocess.TimeoutExpired as error:
            # Final telemetry is not reliable for an interrupted worker.
            (dest / "events.jsonl").write_bytes(captured(error.stdout))
            (dest / "stderr.log").write_bytes(captured(error.stderr))
            record.update(seconds=round(time.monotonic()-start, 2), timed_out=True,
                          usd=None, meter_error="worker timed out; reconcile provider usage",
                          error=str(error))
        except (ValueError, OSError) as error:
            record["error"] = str(error)
        finally:
            save(dest / "result.json", record)
    return record


def provider_evidence_attested(root, cfg, rows):
    """Require a separate operator reconciliation of every attempt, not CLI claims.

    This validates receipt consistency, not authenticity. The operator must
    inspect provider-side evidence and must not invent unavailable metadata.
    """
    try:
        evidence = json.loads((root / "provider-verification.json").read_text())
        if evidence["image"] != cfg["image"] or evidence["requested_model"] != cfg["model"]:
            return False
        if cfg.get("service_tier_requested") != SERVICE_TIER:
            return False
        snapshots = set()
        expected = len(cfg["tasks"]) * cfg["repeats"]
        for harness in HARNESSES:
            receipt = evidence["harnesses"][harness]
            ids = sorted(i for i, row in rows if row["harness"] == harness)
            if not ids or len(ids) != expected or sorted(receipt["attempt_ids"]) != ids:
                return False
            if receipt["reasoning_effort"] != cfg["effort"] or receipt["service_tier"] != SERVICE_TIER:
                return False
            snapshot, source = receipt["resolved_model"], receipt["evidence"]
            if not isinstance(snapshot, str) or not snapshot.strip() or not isinstance(source, str) or not source.strip():
                return False
            snapshots.add(snapshot)
        return len(snapshots) == 1
    except (OSError, ValueError, KeyError, TypeError):
        return False


def report(root):
    cfg = json.loads((root / "config.json").read_text())
    rate_card(cfg)
    rows = [(p.parent.name, json.loads(p.read_text())) for p in root.glob("runs/*/result.json")]
    decisions = json.loads((root / "decisions.json").read_text())
    attested = provider_evidence_attested(root, cfg, rows)
    for harness in HARNESSES:
        group = [(i, r) for i, r in rows if r["harness"] == harness]
        accepted = sum(r["tests"] and decisions.get(i) == "accept" for i, r in group)
        pending = sum(r["tests"] and decisions.get(i) not in ("accept", "reject") for i, r in group)
        unknown = sum(r["usd"] is None for _, r in group)
        expected = len(cfg["tasks"]) * cfg["repeats"]
        total = sum((Decimal(r["usd"]) for _, r in group if r["usd"] is not None), Decimal(0))
        ready = len(group) == expected and not pending and not unknown
        ratio = str(total / accepted) if ready and attested and accepted else None
        print(json.dumps(dict(harness=harness, attempts=len(group), expected=expected, accepted=accepted,
                              pending_reviews=pending, unknown_costs=unknown, known_usd=str(total),
                              complete=ready, provider_evidence_attested=attested,
                              usd_per_accepted_patch=ratio)))


def run_matrix(cfg, root, tasks):
    """Admit one worker at a time against the remaining estimated budget.

    Reservations are not enforced by the provider. A single worker may exceed
    its reservation, so stop immediately after observing an overrun or unknown
    usage and reconcile billing before further execution.
    """
    budget = Decimal(cfg["budget_usd"])
    reserve = Decimal(cfg["attempt_reserve_usd"])
    if not (budget.is_finite() and reserve.is_finite() and 0 < reserve <= budget):
        raise ValueError("require 0 < attempt reserve <= budget")
    spent = Decimal(0)
    attempts = 0
    seen = set()

    def checkpoint(status, unknown=0):
        record = dict(status=status, attempts=attempts, known_usd=str(spent),
                      unknown_costs=unknown, budget_usd=str(budget),
                      attempt_reserve_usd=str(reserve))
        save(root / "execution.json", record)
        return record

    checkpoint("running")
    for repeat in range(cfg["repeats"]):
        for index, task in enumerate(tasks):
            order = HARNESSES[::-1] if (index + repeat) % 2 else HARNESSES
            for harness in order:
                if budget - spent < reserve:
                    return checkpoint("budget_reserve")
                attempts += 1
                checkpoint("attempt_in_flight", unknown=1)
                row = attempt(cfg, root, task, harness, repeat + 1, seen=seen)
                if row["usd"] is None:
                    return checkpoint("unknown_cost", unknown=1)
                cost = Decimal(row["usd"])
                if not cost.is_finite() or cost < 0:
                    return checkpoint("unknown_cost", unknown=1)
                spent += cost
                if cost > reserve:
                    return checkpoint("attempt_reserve_exceeded")
                checkpoint("running")
    return checkpoint("complete")



def money(value):
    try:
        amount = Decimal(value)
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError("expected a decimal amount") from error
    if not amount.is_finite() or amount <= 0:
        raise argparse.ArgumentTypeError("expected a finite positive amount")
    return amount


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("out", type=Path)
    run.add_argument("--model", required=True, help="gpt-6-luna for the reviewed Standard card")
    run.add_argument("--image", required=True)
    run.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    run.add_argument("--rates", nargs=5, required=True, type=money,
                     metavar=("INPUT", "READ", "WRITE_30M", "WRITE_12H", "OUTPUT"))
    run.add_argument("--repeats", type=int, default=3)
    run.add_argument("--timeout", type=int, default=600)
    run.add_argument("--budget-usd", required=True, type=money,
                     help="maximum observed experiment spend before further admission stops")
    run.add_argument("--attempt-reserve-usd", required=True, type=money,
                     help="reserve this much remaining budget before starting each worker")
    preflight = sub.add_parser("preflight", help="keyless, network-disabled CLI compatibility check")
    preflight.add_argument("--model", required=True)
    preflight.add_argument("--image", required=True)
    preflight.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    sub.add_parser("report").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.action == "report":
        return report(args.out)
    try:
        image = subprocess.check_output(["docker", "image", "inspect", "-f", "{{.Id}}", args.image], text=True).strip()
        receipt = cli_preflight(image, args.model, args.effort)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(f"offline preflight failed: {exc}")
    if args.action == "preflight":
        print(json.dumps(receipt, indent=2))
        return 0
    rates = dict(zip(RATE_KEYS, map(str, args.rates)))
    billing = dict(model=args.model, rates=rates, billing="luna-standard-v1")
    try:
        rate_card(billing)
    except ValueError as exc:
        parser.error(str(exc))
    if args.effort != "medium":
        parser.error("controlled gateway requires medium effort")
    if min(args.repeats, args.timeout) < 1:
        parser.error("invalid limits or rates")
    if not (args.budget_usd.is_finite() and args.attempt_reserve_usd.is_finite()
            and 0 < args.attempt_reserve_usd <= args.budget_usd):
        parser.error("require 0 < attempt reserve <= budget")
    tasks = sorted(TASKS.iterdir())
    cfg = dict(image=image, **billing, effort=args.effort, repeats=args.repeats,
               timeout=args.timeout, tasks=[t.name for t in tasks],
               budget_usd=str(args.budget_usd), attempt_reserve_usd=str(args.attempt_reserve_usd),
               service_tier_requested=SERVICE_TIER, cli_versions=receipt["cli_versions"])
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review").mkdir()
    save(args.out / "config.json", cfg)
    save(args.out / "preflight.json", receipt)
    save(args.out / "decisions.json", {})
    outcome = run_matrix(cfg, args.out, tasks)
    print(json.dumps(outcome))
    if outcome["status"] != "complete":
        print("Stopped before further spending. Inspect receipts and reconcile usage.")
        return 1
    report(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
