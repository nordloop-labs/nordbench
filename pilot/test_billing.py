"""Sanitized provider counters and reconstructed CLI shapes, with no live identifiers."""
import json
import subprocess
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import billing
import run

MODEL = "gpt-6-luna"
CFG = dict(model=MODEL, rates=billing.LUNA_RATES, billing="luna-standard-v1")


def request(total, read, short, long, output, key="a", reasoning=0):
    ttl = dict(ttl_30m_tokens=short, ttl_12h_tokens=long)
    details = dict(cached_tokens=read, cache_write_tokens=short + long,
                   cache_write_tokens_details=ttl)
    usage = dict(input_tokens=total, input_tokens_details=details, output_tokens=output,
                 total_tokens=total + output, output_tokens_details=dict(reasoning_tokens=reasoning))
    return dict(request_hash=key, state="completed", returned_model=MODEL, returned_tier="default",
                regional=False, pricing="standard_text", usage=usage)


def event(harness, total, read, writes, output):
    counts = dict(input_tokens=total, output_tokens=output)
    if harness == "freehand":
        return json.dumps(dict(type="result", model=MODEL, usage=dict(
            **counts, cached_tokens=read, cache_write_tokens=writes)))
    return json.dumps(dict(type="turn.completed", usage=dict(
        **counts, cached_input_tokens=read, cache_write_input_tokens=writes)))


def estimate(harness, log, requests, **changes):
    evidence = dict(complete=True, attempt_id="test", harness=harness, requests=requests)
    evidence.update(changes)
    return billing.reconcile(run.usage(harness, log, MODEL), evidence, CFG, harness, "test", set())[0]


class BillingTests(unittest.TestCase):
    def test_preflight_002(self):
        free = estimate("freehand", event("freehand", 695, 0, 0, 5), [request(695, 0, 0, 0, 5)])
        codex = estimate("codex", event("codex", 10826, 0, 10823, 5), [request(10826, 0, 10823, 0, 5)])
        self.assertEqual(free, Decimal("0.000072"))
        self.assertEqual(codex, Decimal("0.001355675"))
        self.assertEqual(free + codex, Decimal("0.001427675"))

    def test_mixed_lifetimes_and_reasoning(self):
        for h in run.HARNESSES:
            # 10 ordinary, 20 reads, 30 short, 40 long, 10 output including 6 reasoning
            self.assertEqual(estimate(h, event(h, 100, 20, 70, 10),
                                      [request(100, 20, 30, 40, 10, reasoning=6)]),
                             Decimal("0.00001995"))

    def test_per_request_context_boundary_and_turn_sum(self):
        log = event("codex", 272000, 0, 0, 2) + "\n" + event("codex", 272001, 1, 2000, 2)
        requests = [request(272000, 0, 0, 0, 2), request(272001, 1, 1000, 1000, 2, key="b")]
        self.assertEqual(estimate("codex", log, requests), Decimal("0.08195252"))
        self.assertEqual(estimate("freehand", event("freehand", 544001, 1, 2000, 4), requests),
                         Decimal("0.08195252"))

    def test_card_and_request_count(self):
        for bad in (dict(model="other"), dict(billing="legacy"),
                    dict(rates=dict(billing.LUNA_RATES, write_12h="0.125")),
                    dict(rates=["0.10", "0.01", "0.50"])):
            with self.assertRaises(ValueError):
                billing.rate_card(dict(CFG, **bad))
        obj = json.loads(event("freehand", 10, 0, 0, 1))
        obj["usage"]["model_calls"] = 2
        with self.assertRaises(ValueError):
            estimate("freehand", json.dumps(obj), [request(10, 0, 0, 0, 1)])

    def test_bad_provider_counts(self):
        for change in (
            lambda d: d.pop("cache_write_tokens"),
            lambda d: d.pop("cache_write_tokens_details"),
            lambda d: d.update(cache_write_tokens=4),
            lambda d: d.update(cached_tokens=10),
            lambda d: d["cache_write_tokens_details"].update(ttl_1h_tokens=1),
            lambda d: d["cache_write_tokens_details"].update(ttl_30m_tokens=-1, ttl_12h_tokens=4),
            lambda d: d["cache_write_tokens_details"].pop("ttl_12h_tokens"),
        ):
            r = request(10, 2, 3, 0, 1)
            change(r["usage"]["input_tokens_details"])
            with self.assertRaises((ValueError, KeyError)):
                estimate("freehand", event("freehand", 10, 2, 3, 1), [r])
        for bad in (dict(total_tokens=10), dict(output_tokens_details=dict(reasoning_tokens=2))):
            r = request(10, 2, 3, 0, 1)
            r["usage"].update(bad)
            with self.assertRaises(ValueError):
                estimate("codex", event("codex", 10, 2, 3, 1), [r])

    def test_bad_cli_counts_and_mismatches(self):
        for h in run.HARNESSES:
            for n in (-1, True, 9, 2, None, 3.0):
                with self.assertRaises(ValueError):
                    estimate(h, event(h, 10, 2, n, 1), [request(10, 2, 3, 0, 1)])
            obj = json.loads(event(h, 10, 2, 0, 1))
            del obj["usage"]["cache_write_tokens" if h == "freehand" else "cache_write_input_tokens"]
            with self.assertRaises(KeyError):
                run.usage(h, json.dumps(obj), MODEL)

    def test_unsupported_or_replayed_evidence(self):
        log = event("codex", 10, 0, 0, 1)
        r = request(10, 0, 0, 0, 1)
        for bad in (dict(returned_model="other"), dict(returned_tier="priority"),
                    dict(regional=True), dict(pricing="batch"), dict(state="reserved")):
            with self.assertRaises(ValueError):
                estimate("codex", log, [dict(r, **bad)])
        for bad in (dict(complete=False), dict(attempt_id="other")):
            with self.assertRaises(ValueError):
                estimate("codex", log, [r], **bad)
        with self.assertRaises(ValueError):
            estimate("codex", event("codex", 20, 0, 0, 2), [r, r])

    def test_matrix_stops_with_real_meter(self):
        for fault, status in (("absent", "unknown_cost"), ("mismatch", "unknown_cost"),
                              ("overrun", "attempt_reserve_exceeded"), ("replay", "unknown_cost")):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "review").mkdir()
                cfg = dict(CFG, effort="medium", image="test", timeout=5, repeats=2,
                           budget_usd="1", attempt_reserve_usd="0.000001" if fault == "overrun" else "0.1")

                def worker(image, mounts, command, timeout, relay=None):
                    h = command[0]
                    if fault != "absent":
                        dest = next(p for p in (root / "runs").iterdir()
                                    if not (p / "provider-usage.json").exists())
                        run.save(dest / "provider-usage.json", dict(
                            attempt_id=dest.name, harness=h, complete=True,
                            requests=[request(10, 0, 5, 0, 1)]))
                    log = event(h, 10, 0, 4 if fault == "mismatch" else 5, 1)
                    return subprocess.CompletedProcess(command, 0, log.encode(), b"")

                with patch.object(run, "container", side_effect=worker) as calls, patch.object(run, "collect", lambda c, d, h, launch: launch("fixture")):
                    result = run.run_matrix(cfg, root, [run.TASKS / "overrides"])
                self.assertEqual(result["status"], status)
                self.assertEqual(calls.call_count, 2 if fault == "replay" else 1)
