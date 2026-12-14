"""Standard GPT-6 Luna text pricing. No credential or network access."""
from decimal import Decimal
from typing import NamedTuple

RATE_KEYS = ("input", "cache_read", "write_30m", "write_12h", "output")
LUNA_RATES = dict(zip(RATE_KEYS, ("0.10", "0.01", "0.125", "0.25", "0.50")))
LONG_CONTEXT = 272_000


def rate_card(cfg):
    if (cfg.get("billing") != "luna-standard-v1" or cfg["model"] != "gpt-6-luna"
            or set(cfg["rates"]) != set(RATE_KEYS)):
        raise ValueError("unsupported billing configuration")
    rates = {k: Decimal(cfg["rates"][k]) for k in RATE_KEYS}
    if any(not v.is_finite() or v != Decimal(LUNA_RATES[k]) for k, v in rates.items()):
        raise ValueError("unsupported Standard Luna rate card")
    return rates


class Counts(NamedTuple):
    input_tokens: int
    cache_read: int
    cache_write: int
    output_tokens: int
    model_calls: int | None = None


def checked(*values, model_calls=None):
    counts = Counts(*values, model_calls=model_calls)
    if any(type(n) is not int or n < 0 for n in values):
        raise ValueError("invalid token count")
    if model_calls is not None and (type(model_calls) is not int or model_calls < 1):
        raise ValueError("invalid model call count")
    if counts.cache_read + counts.cache_write > counts.input_tokens:
        raise ValueError("overlapping input categories")
    return counts


def combined(rows):
    return Counts(*(sum(column) for column in zip(*(r[:4] for r in rows))))


def request_cost(usage, rates):
    details = usage["input_tokens_details"]
    counts = checked(usage["input_tokens"], details["cached_tokens"],
                     details["cache_write_tokens"], usage["output_tokens"])
    total, read, written, output = counts[:4]
    ttl = details["cache_write_tokens_details"]
    if set(ttl) != {"ttl_30m_tokens", "ttl_12h_tokens"}:
        raise ValueError("unrecognized cache lifetime breakdown")
    short, long = ttl["ttl_30m_tokens"], ttl["ttl_12h_tokens"]
    if any(type(n) is not int or n < 0 for n in (short, long)) or short + long != written:
        raise ValueError("cache lifetime mismatch")
    if type(usage["total_tokens"]) is not int or usage["total_tokens"] != total + output:
        raise ValueError("total token mismatch")
    reasoning = usage.get("output_tokens_details", {}).get("reasoning_tokens", 0)
    if type(reasoning) is not int or not 0 <= reasoning <= output:
        raise ValueError("invalid reasoning subset")
    ordinary = total - read - written
    units = (ordinary, read, short, long, output)
    if total > LONG_CONTEXT:
        units = (2 * ordinary, 2 * read, 2 * short, 2 * long, Decimal("1.5") * output)
    usd = sum(rates[k] * n for k, n in zip(RATE_KEYS, units)) / 1_000_000
    return counts, dict(ordinary=ordinary, cache_read=read, write_30m=short,
                        write_12h=long, output=output, usd=str(usd))


def reconcile(cli, evidence, cfg, harness, ident, seen):
    """Match one sealed provider ledger to the CLI before admitting another worker."""
    if (evidence["attempt_id"] != ident or evidence["harness"] != harness
            or evidence["complete"] is not True):
        raise ValueError("missing or mismatched attempt evidence")
    requests = evidence["requests"]
    if not isinstance(requests, list) or not requests:
        raise ValueError("empty provider ledger")
    rates = rate_card(cfg)
    rows, charges, ids = [], [], set()
    for request in requests:
        key = request["request_hash"]
        if not isinstance(key, str) or not key.strip() or key in ids or key in seen:
            raise ValueError("missing or duplicate provider request")
        ids.add(key)
        if (request["state"] != "completed" or request["returned_model"] != cfg["model"]
                or request["returned_tier"] != "default" or request["regional"] is not False
                or request["pricing"] != "standard_text"):
            raise ValueError("unsupported provider billing context")
        counts, charge = request_cost(request["usage"], rates)
        rows.append(counts)
        charges.append(charge)
    if cli.model_calls is not None and cli.model_calls != len(rows):
        raise ValueError("CLI/provider request count mismatch")
    if combined(rows)[:4] != cli[:4]:
        raise ValueError("CLI/provider token mismatch")
    seen.update(ids)
    return sum(Decimal(c["usd"]) for c in charges), charges
