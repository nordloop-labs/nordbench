"""Offline serial protocol and admission regressions. No Docker or provider required."""
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import billing
import collector
import gateway
import run
from test_billing import request

CFG = dict(model="gpt-6-luna", billing="luna-standard-v1", rates=billing.LUNA_RATES,
           service_tier_requested="default", image="fixture", effort="medium", timeout=60,
           budget_usd="1", attempt_reserve_usd="0.1")
ORDER = ["freehand", "codex", "codex", "freehand", "freehand", "codex"]


def frames(ident=1, harness="freehand", **overrides):
    context = dict(CFG, attempt_id=f"{ident:032x}", harness=harness)
    rows = [dict(context, seq=0, action="open")]
    for seq in (1, 2):
        obj = dict(model=CFG["model"], reasoning=dict(effort="medium"), input=str(seq))
        obj.update(overrides)
        body = base64.b64encode(json.dumps(obj).encode()).decode()
        rows.append(dict(context, seq=seq, action="post", body=body))
    return rows + [dict(context, seq=3, action="seal")]


def stream(rows):
    return io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in rows))


class GatewayTests(unittest.TestCase):
    def make(self, fault=None, cfg=CFG):
        self.sent, self.records = [], []

        def dispatch(body, row):
            self.sent.append(body)
            i = len(self.sent)
            row.update(request_id=str(1 if fault == "duplicate" else i), response_id=str(i),
                       http_status=200, pricing="standard_text", regional=fault == "regional")
            return b"fixture"

        def extract(data, row):
            usage = request(100, 20, 30, 40, 10)["usage"]
            if fault == "missing":
                del usage["input_tokens_details"]["cache_write_tokens_details"]
            row.update(returned_effort="low" if fault == "effort" else "medium",
                       returned_model="other" if fault == "model" else CFG["model"],
                       returned_tier="priority" if fault == "tier" else "default", usage=usage)

        return gateway.Gateway(cfg, ORDER, lambda *args: None, dispatch, extract, self.records.append)

    def test_six_sealed_attempts(self):
        host = self.make()
        seen = set()
        for i, harness in enumerate(ORDER):
            channel = Mock()
            host.attempt(stream(frames(i, harness)), channel, harness)
            ledger = json.loads(channel.sendall.call_args.args[0])["ledger"]
            cost, charges = billing.reconcile(billing.Counts(200, 40, 140, 20), ledger,
                                              CFG, harness, f"{i:032x}", seen)
            self.assertEqual(len(charges), 2)
            self.assertEqual(cost, gateway.Decimal("0.0000399"))
        self.assertEqual(len(seen), 12)

    def test_invalid_request_never_dispatched(self):
        for bad in (dict(reasoning=dict(effort="low")), dict(model="wrong"),
                    dict(service_tier="priority"), dict(input=[dict(type="input_image")])):
            host = self.make()
            with self.assertRaises(ValueError):
                host.attempt(stream(frames(**bad)), Mock(), "freehand")
            self.assertFalse(self.sent)

    def test_invalid_response_never_seals(self):
        for fault in ("duplicate", "missing", "regional", "effort", "tier", "model"):
            host = self.make(fault)
            with self.assertRaises((ValueError, KeyError)):
                host.attempt(stream(frames()), Mock(), "freehand")
            self.assertFalse(any(row.get("complete") for row in self.records))

    def test_replay_wrong_binding_or_truncated(self):
        for field, value in (("harness", "codex"), ("attempt_id", "a"*32), ("seq", 1),
                             ("body", frames()[1]["body"])):
            rows = frames()
            rows[2][field] = value
            host = self.make()
            with self.assertRaises(ValueError):
                host.attempt(stream(rows), Mock(), "freehand")
            self.assertEqual(len(self.sent), 1)
        host = self.make()
        with self.assertRaises(EOFError):
            host.attempt(stream(frames()[:-1]), Mock(), "freehand")
        with self.assertRaises(ValueError):
            host.attempt(stream(frames()), Mock(), "freehand")

    def test_overrun_blocks_next_post(self):
        cfg = dict(CFG, attempt_reserve_usd="0.00001")
        host = self.make(cfg=cfg)
        with self.assertRaises(ValueError):
            host.attempt(stream([dict(row, **cfg) for row in frames()]), Mock(), "freehand")
        self.assertEqual(len(self.sent), 1)

    def test_no_device_no_worker(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(collector, "DEVICE", tmp), \
                patch.object(run, "container") as launch:
            result = run.run_matrix(dict(CFG, repeats=1), Path(tmp), sorted(run.TASKS.iterdir()))
            self.assertEqual(result["status"], "unknown_cost")
            launch.assert_not_called()

    def test_no_uncontrolled_launch(self):
        with patch.object(run.subprocess, "run") as docker:
            with self.assertRaises(ValueError):
                run.container("image", [], ["codex"], 1)
            docker.assert_not_called()
            run.container("image", [], ["codex"], 1, relay="isolated")
            args = docker.call_args_list[0].args[0]
            self.assertIn("--network=container:isolated", args)
            self.assertIn("OPENAI_API_KEY=DUMMY_ONLY", args)
            self.assertNotIn("--device", " ".join(args))

    def test_collector_handshake_and_atomic_publication(self):
        for fault in ("no_ack", "incomplete", "swapped", "effort", None):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(Path, "is_char_device", return_value=True), \
                    patch.object(collector.subprocess, "Popen") as start, \
                    patch.object(collector.select, "select", return_value=([1], [], [])):
                dest = Path(tmp)
                final = dest / "provider-usage.json"
                relay = start.return_value.__enter__.return_value
                relay.stdout.readline.return_value = b"" if fault == "no_ack" else b"READY\n"
                relay.poll.side_effect = [None, 0] if fault != "no_ack" else [1]
                relay.returncode = 0
                row = dict(request(10, 0, 0, 0, 2), seq=1, attempt_id=dest.name,
                           harness="codex" if fault == "swapped" else "freehand",
                           returned_effort="low" if fault == "effort" else "medium")
                ledger = dict(attempt_id=dest.name, harness="freehand",
                              complete=fault != "incomplete", requests=[row])
                relay.communicate.return_value = (json.dumps(ledger).encode(), None)
                launch = Mock(side_effect=lambda name: self.assertFalse(final.exists()))
                if fault:
                    with self.assertRaises(ValueError):
                        collector.collect(CFG, dest, "freehand", launch)
                    self.assertFalse(final.exists())
                    if fault == "no_ack":
                        launch.assert_not_called()
                else:
                    collector.collect(CFG, dest, "freehand", launch)
                    self.assertEqual(json.loads(final.read_text()), ledger)
                    self.assertFalse((dest / "provider-usage.tmp").exists())
                    self.assertIn("--network=none", start.call_args.args[0])

    def test_codex_local_tool_namespaces_only(self):
        tool = dict(type="function", name="sleep")
        group = dict(type="namespace", name="clock", tools=[tool])
        body = dict(input=[dict(type="additional_tools", tools=[group])])
        gateway.check_text(body)
        tool["type"] = "web_search"
        with self.assertRaises(ValueError):
            gateway.check_text(body)

    def test_overrun_after_seal_blocks_next_attempt(self):
        cfg = dict(CFG, attempt_reserve_usd="0.00003")
        host = self.make(cfg=cfg)
        host.attempt(stream([dict(row, **cfg) for row in frames()]), Mock(), "freehand")
        with self.assertRaisesRegex(ValueError, "budget reserve"):
            host.attempt(stream([dict(row, **cfg) for row in frames(2)]), Mock(), "freehand")
        self.assertEqual(len(self.sent), 2)
