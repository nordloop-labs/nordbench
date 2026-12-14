import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import run


class PilotTests(unittest.TestCase):
    def test_tasks_fail_then_pass(self):
        fixes = {
            "availability": ("cursor = right", "cursor = max(cursor, right)"),
            "pages": ('        if not page["items"]:\n            break\n', ""),
            "overrides": ("elif value:", "else:"),
        }
        for task in run.TASKS.iterdir():
            with self.subTest(task=task.name), tempfile.TemporaryDirectory() as tmp:
                subject = Path(tmp) / "subject.py"
                original = (task / "subject.py").read_text()
                for fixed in (False, True):
                    subject.write_text(original.replace(*fixes[task.name]) if fixed else original)
                    for name in ("public.py", "hidden.py"):
                        test = Path(tmp) / name
                        test.write_bytes((task / name).read_bytes())
                        result = subprocess.run([sys.executable, "-B", test], capture_output=True, timeout=5)
                        self.assertEqual(result.returncode == 0, fixed, (task.name, name, result.stderr))

    def test_paired_pipeline(self):
        model = "test-snapshot"
        cfg = dict(model=model, effort="medium", image="test", rates=["10", "1", "20"],
                   timeout=10, tasks=["overrides"], repeats=1)
        def fake(image, mounts, command, timeout, grading=False):
            work = mounts[0][0]
            if grading:
                return subprocess.run(command, cwd=work, capture_output=True, timeout=timeout)
            self.assertFalse((work / "hidden.py").exists())
            subject = work / "subject.py"
            subject.write_text(subject.read_text().replace("elif value:", "else:"))
            counts = dict(input_tokens=100, output_tokens=20)
            if command[0] == "freehand":
                event = dict(type="result", model=model, usage=dict(**counts, cached_tokens=80))
            else:
                event = dict(type="turn.completed", usage=dict(**counts, cached_input_tokens=80))
            return subprocess.CompletedProcess(command, 0, json.dumps(event).encode(), b"")

        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "container", fake):
            root = Path(tmp)
            (root / "review").mkdir()
            run.save(root / "config.json", cfg)
            for harness in run.HARNESSES:
                row = run.attempt(cfg, root, run.TASKS / "overrides", harness, 1)
                self.assertTrue(row["tests"])
                self.assertEqual(row["usd"], "0.00068")
            ids = [f.stem for f in (root / "review").iterdir()]
            for decisions in ({}, dict.fromkeys(ids, "accept")):
                run.save(root / "decisions.json", decisions)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    run.report(root)
                for line in buf.getvalue().splitlines():
                    self.assertEqual(json.loads(line)["usd_per_accepted_patch"], "0.00068" if decisions else None)

    def test_worker_timeout_keeps_partial_trace_and_unknown_cost(self):
        cfg = dict(model="test-snapshot", effort="medium", image="test",
                   rates=["10", "1", "20"], timeout=10)
        failure = subprocess.TimeoutExpired("worker", 10, output=b'{"type":"started"}\n',
                                            stderr=b"partial stderr")
        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "container", side_effect=failure):
            root = Path(tmp)
            (root / "review").mkdir()
            row = run.attempt(cfg, root, run.TASKS / "overrides", "codex", 1)
            dest = next((root / "runs").iterdir())
            self.assertEqual((dest / "events.jsonl").read_bytes(), failure.output)
            self.assertEqual((dest / "stderr.log").read_bytes(), failure.stderr)
            self.assertIsNone(row["usd"])
            self.assertFalse(row["tests"])
            self.assertTrue(row["timed_out"])

    def test_grade_requires_completion_of_both_test_scripts(self):
        def local_container(image, mounts, command, timeout, grading=False):
            self.assertTrue(grading)
            self.assertEqual(mounts[0][1], "/work:ro")
            return subprocess.run(command, cwd=mounts[0][0], capture_output=True, timeout=timeout)

        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "container", local_container):
            root = Path(tmp)
            task = run.TASKS / "overrides"
            candidate = root / "subject.py"
            for name in ("public.py", "hidden.py"):
                (root / name).write_bytes((task / name).read_bytes())
            for code, expected in (
                ("import os\nos._exit(0)\n", False),
                ("raise SystemExit(0)\n", False),
                ((task / "subject.py").read_text(), False),
                ((task / "subject.py").read_text().replace("elif value:", "elif value or value is False:"), False),
                ((task / "subject.py").read_text().replace("elif value:", "else:"), True),
            ):
                candidate.write_text(code)
                self.assertEqual(run.grade_tests("test", root, root), expected)

    def test_grading_timeout_does_not_pass_and_retains_output(self):
        failure = subprocess.TimeoutExpired("grader", 30, output=b"partial", stderr=b"warning")
        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "container", side_effect=failure):
            root = Path(tmp)
            self.assertFalse(run.grade_tests("test", root, root))
            self.assertEqual((root / "grader-public.py.stdout.log").read_bytes(), b"partial")
            self.assertIn(b"warning", (root / "grader-hidden.py.stderr.log").read_bytes())


    def test_budget_admission_and_unknown_or_overshoot_stop(self):
        task = run.TASKS / "overrides"
        cfg = dict(budget_usd="1", attempt_reserve_usd="0.4", repeats=2,
                   tasks=[task.name])
        for costs, expected_calls, expected_status in (
            (["0.3", "0.35", "0.1"], 2, "budget_reserve"),
            ([None, "0.1"], 1, "unknown_cost"),
            (["0.5", "0.1"], 1, "attempt_reserve_exceeded"),
            (["0.4", "0.4", "0.1"], 2, "budget_reserve"),
            (["0.1", "0.1", "0.1", "0.1"], 4, "complete"),
        ):
            with self.subTest(costs=costs), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(run, "attempt", side_effect=[{"usd": c} for c in costs]) as worker:
                root = Path(tmp)
                self.assertEqual(run.run_matrix(cfg, root, [task])["status"], expected_status)
                self.assertEqual(worker.call_count, expected_calls)
                self.assertTrue((root / "execution.json").is_file())

    def test_missing_telemetry(self):
        with self.assertRaises(ValueError):
            run.usage("codex", '{"type":"turn.started"}', "snapshot")
        with self.assertRaises(ValueError):
            run.usage("freehand", '{"type":"result","model":"different"}', "snapshot")


if __name__ == "__main__":
    unittest.main()
