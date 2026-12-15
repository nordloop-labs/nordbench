"""Host-side serial protocol. The controller supplies the existing trusted transport."""
import base64
from decimal import Decimal
import hashlib
import json
import re
import uuid

from billing import rate_card, request_cost


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Gateway:
    def __init__(self, cfg, order, policy, dispatch, extract, journal):
        self.rates = rate_card(cfg)
        self.reserve = Decimal(cfg["attempt_reserve_usd"])
        self.remaining = Decimal(cfg["budget_usd"])
        if (cfg["effort"] != "medium" or cfg["service_tier_requested"] != "default"
                or not self.reserve.is_finite() or not self.remaining.is_finite()
                or not 0 < self.reserve <= self.remaining):
            raise ValueError("invalid host policy")
        self.cfg = cfg
        self.order = list(order)
        self.policy, self.dispatch = policy, dispatch
        self.extract, self.journal = extract, journal
        self.attempts, self.requests, self.responses = set(), set(), set()
        self.stopped = False
        self.overrun = False

    def serve(self, channel):
        if self.stopped:
            raise ValueError("session consumed")
        self.stopped = True
        with channel, channel.makefile("rb") as stream:
            for harness in self.order:
                try:
                    self.attempt(stream, channel, harness)
                except Exception:
                    try:
                        channel.sendall(b"{}\n")
                    except OSError:
                        pass
                    raise

    def attempt(self, stream, channel, harness):
        if self.overrun or self.remaining < self.reserve:
            raise ValueError("budget reserve")
        expected = dict(self.cfg, harness=harness)
        rows, bodies = [], set()
        spent = Decimal(0)
        for seq in range(258):
            line = stream.readline(360000)
            if not line.endswith(b"\n"):
                raise EOFError("missing frame")
            frame = json.loads(line)
            if seq == 0:
                ident = frame["attempt_id"]
                if ident in self.attempts or not re.fullmatch("[a-f0-9]{32}", ident):
                    raise ValueError("invalid or reused attempt")
                self.attempts.add(ident)
                expected["attempt_id"] = ident
            if (type(frame["seq"]) is not int or frame["seq"] != seq
                    or any(frame[k] != v for k, v in expected.items())):
                raise ValueError("wrong slot or sequence")
            action = frame["action"]
            reply = dict(expected, seq=seq, action=action)
            if seq == 0 and action == "open":
                self.journal(dict(reply, state="opened"))
            elif seq and action == "seal" and rows:
                ledger = dict(attempt_id=ident, harness=harness, complete=True, requests=rows)
                self.journal(ledger)
                reply["ledger"] = ledger
            elif 0 < seq <= 256 and action == "post" and spent < self.reserve:
                body = base64.b64decode(frame["body"], validate=True)
                self.policy("POST", "/v1/responses", body)
                obj = json.loads(body)
                if (obj["model"] != self.cfg["model"] or obj["reasoning"]["effort"] != "medium"
                        or obj.get("service_tier", "default") != "default"):
                    raise ValueError("request policy")
                check_text(obj)
                fingerprint = digest(json.dumps(obj, sort_keys=True, separators=(",", ":")))
                if fingerprint in bodies:
                    raise ValueError("repeated request")
                bodies.add(fingerprint)
                record = dict(attempt_id=ident, harness=harness, seq=seq, state="reserved",
                              request_sha256=hashlib.sha256(body).hexdigest(),
                              client_request_id=str(uuid.uuid4()))
                self.journal(record.copy())
                try:
                    data = self.dispatch(body, record)
                    self.extract(data, record)
                except Exception:
                    record.update(state="stopped")
                    self.journal(record.copy())
                    raise
                if (record["http_status"] != 200 or record["returned_model"] != self.cfg["model"]
                        or record["returned_effort"] != "medium" or record["returned_tier"] != "default"
                        or record["regional"] is not False or record["pricing"] != "standard_text"):
                    raise ValueError("unsupported provider result")
                if not all(isinstance(record[k], str) and record[k].strip()
                           for k in ("request_id", "response_id")):
                    raise ValueError("missing provider identity")
                request = digest(record["request_id"])
                response = digest(record["response_id"])
                if request in self.requests or response in self.responses:
                    raise ValueError("duplicate provider identity")
                self.requests.add(request)
                self.responses.add(response)
                _, charge = request_cost(record["usage"], self.rates)
                cost = Decimal(charge["usd"])
                spent += cost
                self.remaining -= cost
                self.overrun = spent > self.reserve
                record.update(state="completed", request_hash=request, usd=str(cost))
                self.journal(record.copy())
                rows.append({k: record[k] for k in (
                    "attempt_id", "harness", "seq", "request_hash", "state", "returned_model",
                    "returned_effort", "returned_tier", "regional", "pricing", "usage")})
                reply["data"] = base64.b64encode(data).decode()
            else:
                raise ValueError("invalid action or exhausted reservation")
            channel.sendall(json.dumps(reply).encode() + b"\n")
            if action == "seal":
                return
        raise ValueError("request limit")


def check_text(obj):
    """Hosted tools are blocked by the Preflight policy. Reject non-text inputs."""
    allowed = {"model", "input", "reasoning", "service_tier", "stream", "tools", "store",
               "text", "instructions", "include", "parallel_tool_calls", "prompt_cache_key",
               "client_metadata", "tool_choice", "prompt_cache_options", "max_output_tokens"}
    if set(obj) - allowed:
        raise ValueError("unsupported billing context")

    def check_tools(tools):
        if not isinstance(tools, list):
            raise ValueError("invalid tools")
        for tool in tools:
            if tool["type"] == "namespace":
                check_tools(tool["tools"])
            elif tool["type"] not in ("function", "custom"):
                raise ValueError("unsupported nested tool")

    check_tools(obj.get("tools", []))

    def check(value):
        if isinstance(value, list):
            for item in value:
                check(item)
        elif isinstance(value, dict):
            if value.get("type") == "additional_tools":
                check_tools(value["tools"])
                return
            if value.get("type") not in (None, "message", "input_text", "output_text", "reasoning",
                                         "function_call", "function_call_output", "custom_tool_call",
                                         "custom_tool_call_output", "summary_text", "reasoning_text"):
                raise ValueError("unsupported input item")
            for key in ("content", "output", "summary"):
                if key in value:
                    check(value[key])
    check(obj["input"])
