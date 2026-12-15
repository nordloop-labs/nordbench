import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import run
from billing import LUNA_RATES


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
        model = "gpt-6-luna"
        cfg = dict(model=model, effort="medium", image="test", rates=LUNA_RATES, billing="luna-standard-v1",
                   timeout=10, tasks=["overrides"], repeats=1, service_tier_requested="default")
        def fake(image, mounts, command, timeout, grading=False, relay=None):
            work = mounts[0][0]
            if grading:
                return subprocess.run(command, cwd=work, capture_output=True, timeout=timeout)
            self.assertFalse((work / "hidden.py").exists())
            subject = work / "subject.py"
            subject.write_text(subject.read_text().replace("elif value:", "else:"))
            counts = dict(input_tokens=100, output_tokens=20)
            if command[0] == "freehand":
                self.assertEqual(command[1:7], ["--provider", "openai-responses", "--model", model, "--effort", "medium"])
                event = dict(type="result", model=model, usage=dict(**counts, cached_tokens=80, cache_write_tokens=0))
            else:
                self.assertIn('model_reasoning_effort="medium"', command)
                self.assertIn('service_tier="default"', command)
                self.assertIn('model_provider="openai"', command)
                self.assertIn('openai_base_url="http://127.0.0.1:8901/v1"', command)
                event = dict(type="turn.completed", usage=dict(**counts, cached_input_tokens=80, cache_write_input_tokens=0))
            dest = next(d for d in (root / "runs").iterdir() if not (d / "provider-usage.json").exists())
            details = dict(cached_tokens=80, cache_write_tokens=0,
                           cache_write_tokens_details=dict(ttl_30m_tokens=0, ttl_12h_tokens=0))
            request = dict(request_hash=dest.name, state="completed", returned_model=model,
                           returned_tier="default", regional=False, pricing="standard_text",
                           usage=dict(**counts, total_tokens=120, input_tokens_details=details))
            run.save(dest / "provider-usage.json", dict(attempt_id=dest.name, harness=command[0],
                                                       complete=True, requests=[request]))
            return subprocess.CompletedProcess(command, 0, json.dumps(event).encode(), b"")

        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "container", fake), patch.object(run, "collect", lambda c, d, h, launch: launch("fixture")):
            root = Path(tmp)
            (root / "review").mkdir()
            run.save(root / "config.json", cfg)
            for harness in run.HARNESSES:
                row = run.attempt(cfg, root, run.TASKS / "overrides", harness, 1)
                self.assertTrue(row["tests"])
                self.assertEqual(row["usd"], "0.0000128")
            ids = [f.stem for f in (root / "review").iterdir()]
            by_harness = {row["harness"]: [path.parent.name]
                          for path in root.glob("runs/*/result.json")
                          for row in [json.loads(path.read_text())]}
            evidence = {
                "image": "test", "requested_model": model,
                "harnesses": {h: {"attempt_ids": by_harness[h], "resolved_model": "snapshot-1",
                                  "reasoning_effort": "medium", "service_tier": "default",
                                  "evidence": "local provider request review"}
                              for h in run.HARNESSES},
            }
            def ratios():
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    run.report(root)
                return [json.loads(line)["usd_per_accepted_patch"] for line in buf.getvalue().splitlines()]

            run.save(root / "decisions.json", {})
            self.assertEqual(ratios(), [None, None])
            run.save(root / "decisions.json", dict.fromkeys(ids, "accept"))
            self.assertEqual(ratios(), [None, None], "provider settings remain unverified")
            run.save(root / "provider-verification.json", evidence)
            self.assertEqual(ratios(), ["0.0000128", "0.0000128"])
            evidence["harnesses"]["codex"]["service_tier"] = "priority"
            run.save(root / "provider-verification.json", evidence)
            self.assertEqual(ratios(), [None, None], "a mismatched tier invalidates the pair")
            evidence["harnesses"]["codex"]["service_tier"] = "default"
            evidence["harnesses"]["codex"]["resolved_model"] = "snapshot-2"
            run.save(root / "provider-verification.json", evidence)
            self.assertEqual(ratios(), [None, None], "different resolved models invalidate the pair")
            evidence["harnesses"]["codex"]["resolved_model"] = "snapshot-1"
            evidence["harnesses"]["codex"]["attempt_ids"] = []
            run.save(root / "provider-verification.json", evidence)
            self.assertEqual(ratios(), [None, None], "partial provider evidence invalidates the pair")

    def test_freehand_bootstrap_writes_explicit_api_config_and_preserves_arguments(self):
        launcher = getattr(run, "container_command", None)
        self.assertTrue(callable(launcher), "missing Freehand configuration bootstrap")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cli = home / "freehand"
            cli.write_text("#!/usr/bin/env python3\n"
                           "import json, os, sys\n"
                           "from pathlib import Path\n"
                           "cfg = json.loads((Path(os.environ['FREEHAND_HOME']) / 'config.json').read_text())\n"
                           "print(json.dumps({'config': cfg, 'args': sys.argv[1:]}))\n")
            cli.chmod(0o700)
            args = ["freehand", "--provider", "openai-responses", "-p", "a literal prompt"]
            result = subprocess.run(launcher(args), capture_output=True, check=True,
                                    env={**os.environ, "HOME": tmp, "PATH": tmp + os.pathsep + os.environ["PATH"]})
            payload = json.loads(result.stdout)
            self.assertEqual(payload["args"], args[1:])
            self.assertEqual(payload["config"], {"provider": "openai-responses",
                                                  "auth": "api_key",
                                                  "api_base": "http://127.0.0.1:8901/v1",
                                                  "api_key_env": "OPENAI_API_KEY",
                                                  "service_tier": "default"})

    def test_offline_preflight_probes_real_command_shape_and_rejects_failures(self):
        preflight = getattr(run, "cli_preflight", None)
        self.assertTrue(callable(preflight), "missing offline compatibility gate")
        for fault in (None, "version", "parser"):
            with self.subTest(fault=fault):
                def fake(image, mounts, command, timeout, *, grading=False, offline=False):
                    self.assertTrue(offline)
                    self.assertEqual(mounts[0][1], "/work:ro")
                    if command[1:] == ["--version"]:
                        version = {"freehand": "freehand 0.1.5", "codex": "codex-cli 0.177.4"}[command[0]]
                        if fault == "version" and command[0] == "freehand":
                            version = "freehand 0.1.4"
                        return subprocess.CompletedProcess(command, 0, version.encode(), b"")
                    self.assertEqual(command[-1], "--help")
                    if command[0] == "freehand":
                        self.assertEqual(command[1:7], ["--provider", "openai-responses", "--model", "gpt-6-luna", "--effort", "medium"])
                        if fault == "parser":
                            return subprocess.CompletedProcess(command, 2, b"", b"invalid choice")
                    else:
                        self.assertIn('service_tier="default"', command)
                        self.assertIn("gpt-6-luna", command)
                    return subprocess.CompletedProcess(command, 0, b"Usage: test fixture", b"")
                with patch.object(run, "container", side_effect=fake):
                    if fault:
                        with self.assertRaises(ValueError):
                            preflight("sha256:test", "gpt-6-luna", "medium")
                    else:
                        receipt = preflight("sha256:test", "gpt-6-luna", "medium")
                        self.assertEqual(receipt["service_tier_requested"], "default")
                        self.assertEqual(receipt["model_requested"], "gpt-6-luna")
                        self.assertEqual(receipt["effort_requested"], "medium")
                        self.assertEqual(receipt["cli_versions"], {"freehand": "0.1.5", "codex": "0.177.4"})
                        self.assertFalse(receipt["provider_verified"])

    def test_offline_container_has_no_key_and_no_network(self):
        import inspect
        self.assertIn("offline", inspect.signature(run.container).parameters)
        captured = []
        def fake(args, **kwargs):
            captured.append((args, kwargs))
            return subprocess.CompletedProcess(args, 0, b"", b"")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "dummy", "CODEX_API_KEY": "dummy"}):
            with patch.object(run.subprocess, "run", side_effect=fake):
                run.container("sha256:test", [], ["codex", "--version"], 5, offline=True)
        args, kwargs = captured[0]
        self.assertIn("--network=none", args)
        self.assertIn("--pull=never", args)
        self.assertNotIn("OPENAI_API_KEY", args)
        self.assertNotIn("CODEX_API_KEY", args)
        self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
        self.assertNotIn("CODEX_API_KEY", kwargs["env"])

    def test_run_stops_before_worker_if_cli_preflight_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "results"
            argv = ["run.py", "run", str(out), "--model", "gpt-6-luna", "--image", "test",
                    "--rates", "0.1", "0.01", "0.125", "0.25", "0.5", "--budget-usd", "1.5",
                    "--attempt-reserve-usd", "0.25", "--repeats", "1"]
            error = subprocess.CompletedProcess(["freehand"], 2, b"", b"invalid choice")
            with patch.object(sys, "argv", argv), patch.dict(os.environ, {"OPENAI_API_KEY": "dummy"}), \
                 patch.object(run.subprocess, "check_output", return_value="sha256:test"), \
                 patch.object(run, "container", return_value=error), \
                 patch.object(run, "attempt", return_value={"usd": None}) as worker, contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    run.main()
                self.assertNotEqual(cm.exception.code, 0)
                worker.assert_not_called()
            self.assertFalse(out.exists())

    def test_worker_timeout_keeps_partial_trace_and_unknown_cost(self):
        cfg = dict(model="test-snapshot", effort="medium", image="test",
                   rates=LUNA_RATES, billing="luna-standard-v1", timeout=10)
        failure = subprocess.TimeoutExpired("worker", 10, output=b'{"type":"started"}\n',
                                            stderr=b"partial stderr")
        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "container", side_effect=failure), patch.object(run, "collect", lambda c, d, h, launch: launch("fixture")):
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
