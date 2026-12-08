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
                for name in ("public.py", "hidden.py"):
                    subprocess.run([sys.executable, "-B", work / name], check=True)
                return subprocess.CompletedProcess(command, 0, b"", b"")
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

    def test_missing_telemetry(self):
        with self.assertRaises(ValueError):
            run.usage("codex", '{"type":"turn.started"}', "snapshot")
        with self.assertRaises(ValueError):
            run.usage("freehand", '{"type":"result","model":"different"}', "snapshot")


if __name__ == "__main__":
    unittest.main()
