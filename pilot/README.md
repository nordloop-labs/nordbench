# Freehand versus Codex one-patch pilot

Three independent Python regressions cover opaque pagination cursors, nested configuration overrides, and overlapping availability intervals. Each worker receives the same broken module, public reproduction, issue and instruction. Every attempt starts with a fresh container and writable directory. Only the resulting subject.py is eligible for submission. Separate fresh, network-disabled grading containers run each original public and withheld test script. A test must return normally and emit a runner-generated completion marker; a premature successful process exit does not pass. This is not a tamper-proof evaluator: candidate code executes in the test interpreter, so independent blind review is still mandatory. Hidden means withheld from the worker mount: these synthetic tasks are public, so they cannot measure resistance to benchmark contamination.

## Prepare

Run inside a disposable NIC-free Linux VM with Docker and Python 3.11+. Keep credentials, raw provider records and the fixed TLS transport on the trusted host. Never export provider keys into the VM. The worker receives dummy values and a fresh home. Its only mount is its workspace. The relay has a private serial device and shares a loopback-only network namespace with that worker. Graders and CLI probes use independent network-disabled containers. Use a dedicated project and agree the actual financial exposure before running. A wall clock timeout limits duration, not dollars. The runner's budget/reservation controls are admission controls, not provider-enforced hard spending caps.

From the pilot directory, build with the currently reviewed CLI versions (Freehand 0.1.5, Codex CLI 0.177.4). The reviewed billing profile supports gpt-6-luna Standard text requests only. If an alias must be used, it is only a requested ID until the resolved backend snapshot is independently established. Record the price source and date alongside the output.

```bash
python3 -B -m unittest -v
docker build --build-arg CODEX_VERSION=0.177.4 \
  --build-arg FREEHAND_VERSION=0.1.5 -t nordbench-pilot .
python3 run.py preflight --image nordbench-pilot \
  --model "gpt-6-luna" --effort medium
```

The preflight inspects the actual local image ID, checks both installed CLI versions, and invokes the worker argument lists with `--help` in fresh network-disabled containers without either API key or image pulls. It also executes the Freehand config bootstrap. A version mismatch, parser failure, timeout or unavailable image stops execution. The same check automatically runs before the first live worker, and its receipt is saved as `preflight.json`. This is a CLI/argument compatibility check, not a request or proof that the service accepts the model, reasoning level or service tier. In particular Codex help does not load or validate typed TOML settings.

### Live readiness — explicit operator approval required

Both workers request the same OpenAI Responses API endpoint, model, effort and explicit Standard processing (API value `default`). Freehand uses `--provider openai-responses` and a non-secret `config.json` in fresh tmpfs HOME with `auth=api_key`; Codex uses the built-in OpenAI provider, API authentication, the explicit base URL and `-c service_tier="default"`. See the exact release sources below. Do not equate requesting these settings with receiving them.

Before starting the smoke matrix, an operator must approve live egress, credentials, cost exposure and two separately budgeted minimal live probes using the same image and worker command construction (one per harness). Inspect the provider request/response evidence for the resolved model/snapshot, reasoning effort and returned service tier, and compare token usage with the CLI telemetry. If the common snapshot/settings cannot be established or either probe fails, stop and investigate; do not silently fall back or raise the budget. Probe spend is separate from the benchmark, but counts against the provider-side key/project limits. The runner does not perform those paid probes or automatically attest their success.

### Controlled matrix transport

The guest command below needs a separate, trusted host controller. The controller must verify the image, the NIC-free launch, the approved matrix and Standard nonregional text pricing. It must open a fresh exclusive private journal, impose a deadline and bind the existing fixed-destination serial transport to `gateway.Gateway`. Pass the exact guest configuration fields listed in `collector.collect` (excluding harness and attempt ID), the ordered harness list, the existing request policy, single-send function, response extractor and durable journal callback. The policy must reject duplicate JSON keys, hosted tools, persistence and unsupported routes. The sender records the verified pricing context and HTTP identity. The extractor must validate final SSE completion and returned settings. Use `serve(channel)` once per authorization. No host secrets, live launcher or journal belong in this repository.

The relay binds loopback and checks the host acknowledgement before worker launch. Both clients target `http://127.0.0.1:8901/v1`. The relay handles WebSocket negotiation locally. Only bounded Responses POST bodies cross the serial channel. The host checks the active attempt, harness and sequence for every frame, reserves each request durably before sending, and rejects duplicate bodies within an attempt and repeated provider identities across attempts. No upstream retries are performed. The host limits an attempt to 256 requests and blocks another POST after reaching its reservation. An individual request can overrun it.

After the CLI exits, the trusted wrapper requests a seal over its private control pipe. The host journals the complete ledger before returning it. The guest checks bindings and publishes it by atomic rename before the wrapper returns to the meter. Failure to open or seal stops admission. A failed handshake can leave an unknown-cost attempt checkpoint even if no worker started. Check the trusted journal before drawing any spending conclusions.

Only run after explicit live approval and successful offline rehearsal.

```bash
python3 run.py run ../pilot-results --image nordbench-pilot \
  --model "gpt-6-luna" --effort medium \
  --rates 0.10 0.01 0.125 0.25 0.50 \
  --budget-usd "${BUDGET_USD:?}" --attempt-reserve-usd "${ATTEMPT_RESERVE_USD:?}"
```

The runner pins both harnesses to the same locally built image ID and alternates their order across tasks and repetitions. Default: 3 tasks × 3 repetitions × 2 harnesses = 18 attempts. Use --repeats 1 for a six-attempt smoke run in a separate output directory. Output directories are never overwritten. Preserve the image, exact CLI versions, model snapshot and dated price source for reproduction. Events and stderr are local research data; keep them private.

## F07 accounting and private evidence

The five positional `--rates` values are USD per million tokens in this order. The runner records them by name in `config.json` with `billing: luna-standard-v1`. Legacy three-rate runs require fresh reconciliation.

| Key | USD/M |
|---|---:|
| input | 0.10 |
| cache_read | 0.01 |
| write_30m | 0.125 |
| write_12h | 0.25 |
| output | 0.50 |

See [Luna pricing](https://developers.openai.com/api/docs/models/gpt-6-luna) and [cache accounting](https://developers.openai.com/api/docs/guides/prompt-caching), reviewed 2026-12-15. Each request above 272,000 input tokens doubles all four input rates and multiplies output by 1.5 for the entire request. Add costs only after pricing each request. Regional processing, other tiers, additional billable tools and other pricing profiles are unsupported.

The initial `runs/<id>/result.json` identifies the harness before worker launch. A trusted collector outside the worker mount must atomically publish `runs/<id>/provider-usage.json` by worker return. Bind every upstream request to the active attempt independently. Use a stable hash of each provider request ID across the entire matrix. Mark complete only after accounting for every request, including failures. Confirm the pricing profile and regional status independently. Never infer a lifetime from CLI totals. Keep all records private.

```json
{
  "attempt_id": "<id>",
  "harness": "codex",
  "complete": true,
  "requests": [{
    "attempt_id": "<id>", "harness": "codex", "seq": 1, "returned_effort": "medium",
    "request_hash": "<stable digest>",
    "state": "completed",
    "returned_model": "gpt-6-luna",
    "returned_tier": "default",
    "regional": false,
    "pricing": "standard_text",
    "usage": {
      "input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
      "output_tokens_details": {"reasoning_tokens": 6},
      "input_tokens_details": {
        "cached_tokens": 20, "cache_write_tokens": 70,
        "cache_write_tokens_details": {"ttl_30m_tokens": 30, "ttl_12h_tokens": 40}
      }
    }
  }]
}
```

The example costs $0.00001995. The meter compares input, reads, writes and output against the Freehand final result (`cache_write_tokens`) or summed Codex turns (`cache_write_input_tokens`). It also checks Freehand model calls when supplied. Each result records CLI totals and request-level charges in ledger order. Missing evidence, incomplete usage, duplicate requests or conflicting counts leave USD unknown and halt admission. The collector is trusted for completeness and authenticity. Independent post-review attestation remains required.

## Budget and incomplete attempts

Set a positive total budget and a conservative positive per-attempt reserve (no greater than the budget). Before each worker the runner requires at least the reserve to remain. It stops admitting work on unknown cost, insufficient remaining reserve, or actual observed cost above the reservation. It includes all metered attempts, regardless of acceptance. The configuration and `execution.json` checkpoint capture the budget, reservation, observed spend, attempts and stop reason. An interrupted attempt is recorded as in flight/unknown until reconciled.

Neither client is constrained by this reservation inside a running attempt: an individual attempt can exceed it and provider usage may differ from trace-based estimates. Before live use, explicitly approve that residual exposure or arrange independent provider-side enforcement; do not treat these flags or a notification budget as a hard cap. The runner will not automatically retry or start another run after stopping. On worker timeout, partial stdout/stderr are preserved, cost remains unknown, and no new worker is admitted until the billing/trace discrepancy has been reconciled. A grader timeout fails that individual test and preserves its partial diagnostics.

## Review and report

Give a reviewer the review/ directory with its anonymous patch IDs plus the issue descriptions. Keep runs/ private until review is complete. Accept a patch if it implements the general contract, preserves other behavior and is suitable to merge. Reject special-casing of fixtures, unrelated behavior changes and test evasion. Write decisions in decisions.json as a JSON object mapping patch IDs (without .diff) to "accept" or "reject". Every accepted patch also needs passing original and withheld tests.

```bash
python3 run.py report ../pilot-results
```

For each harness the numerator includes all observed token cost, including failed grades and rejected patches. The denominator counts accepted attempts across repetitions. Costs are estimated at the supplied common rate card, not invoice totals. Reads and both write categories are subtracted before pricing ordinary input, and reasoning tokens already included in output are not charged twice. The runner stops if final usage is missing. An incomplete matrix, unknown cost, outstanding review, zero acceptances, or missing/mismatched provider reconciliation yields a null ratio. Retain incomplete attempts and reconcile against provider billing before making a cost claim. Never pool a replacement run with the original as if the failed attempt cost nothing.

### Provider reconciliation (after blind review)

CLI logs alone do not prove the actual backend model or processing tier. Review independent provider request/response records for **all** requests made by every attempt, including failed attempts. Reconcile usage and cost with provider billing. Then save a local `provider-verification.json` in the output directory using the following structure (illustrative values only):

```json
{
  "image": "sha256:<exact image ID from config.json>",
  "requested_model": "<model from config.json>",
  "harnesses": {
    "freehand": {
      "attempt_ids": ["<every Freehand run directory ID>"],
      "resolved_model": "<provider-verified snapshot>",
      "reasoning_effort": "medium",
      "service_tier": "default",
      "evidence": "<private reference to reviewed request/response and usage evidence>"
    },
    "codex": {
      "attempt_ids": ["<every Codex run directory ID>"],
      "resolved_model": "<same provider-verified snapshot>",
      "reasoning_effort": "medium",
      "service_tier": "default",
      "evidence": "<private reference to reviewed request/response and usage evidence>"
    }
  }
}
```

Use the actual requested effort, the exact same resolved snapshot for both harnesses, and the complete set of attempt IDs for each; do not create an attestation from guessed settings or merely the offline receipt. If the provider evidence does not expose a required field, leave the attestation absent and treat results as descriptive/provisional. The runner checks receipt consistency only; it cannot authenticate manual evidence. Never store API keys or publish private request records. Once the attestation and reviews are in place, run `report` again; both ratios remain null on a metadata mismatch or missing attestation.

Sources: [Freehand 0.1.5 configuration and processing tier](https://github.com/microsoft/FreeHand/blob/v0.1.5/docs/config.md) · [Freehand 0.1.5 CLI argument parser](https://github.com/microsoft/FreeHand/blob/v0.1.5/src/freehand/cli.py) · [Codex CLI 0.177.4 configuration schema](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/config.schema.json) · [Responses API service tier](https://developers.openai.com/api/reference/resources/responses/methods/create).
