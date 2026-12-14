# Freehand versus Codex one-patch pilot

Three independent Python regressions cover opaque pagination cursors, nested configuration overrides, and overlapping availability intervals. Each worker receives the same broken module, public reproduction, issue and instruction. Every attempt starts with a fresh container and writable directory. Only the resulting subject.py is eligible for submission. Separate fresh, network-disabled grading containers run each original public and withheld test script. A test must return normally and emit a runner-generated completion marker; a premature successful process exit does not pass. This is not a tamper-proof evaluator: candidate code executes in the test interpreter, so independent blind review is still mandatory. Hidden means withheld from the worker mount: these synthetic tasks are public, so they cannot measure resistance to benchmark contamination.

## Prepare

Use a disposable Linux host with local Docker, Python 3.11+, and a dedicated OpenAI project API key exported as OPENAI_API_KEY. Both CLIs run with the same container-level permissions and a fresh home. The worker has network and inference-key access. Keep the host Docker socket, real repositories, user credentials and organizational data outside its mount. A network allowlist at the host is appropriate for controlled measurements. Use a dedicated project and agree the actual financial exposure before running. A wall clock timeout limits duration, not dollars. The runner's budget/reservation controls are admission controls, not provider-enforced hard spending caps.

From the pilot directory, select exact published CLI package versions, a dated OpenAI model ID supported by both clients, and that endpoint's standard uncached-input, cached-input and output prices in USD per million tokens. Use the same values for the whole experiment. Record your price source and date alongside the output. Both harnesses receive the same requested model ID and effort. Freehand echoes the model in its final event. The Codex usage trace does not independently attest to the backend snapshot; verify request logs for the dedicated project before interpreting small differences.

```bash
python3 -B -m unittest -v
docker build --build-arg CODEX_VERSION="${CODEX_VERSION:?}" \
  --build-arg FREEHAND_VERSION="${FREEHAND_VERSION:?}" -t nordbench-pilot .
python3 run.py run ../pilot-results --image nordbench-pilot \
  --model "${MODEL_SNAPSHOT:?}" --effort medium \
  --rates "${INPUT_USD_PER_M:?}" "${CACHED_USD_PER_M:?}" "${OUTPUT_USD_PER_M:?}" \
  --budget-usd "${BUDGET_USD:?}" --attempt-reserve-usd "${ATTEMPT_RESERVE_USD:?}"
```

The runner pins both harnesses to the same locally built image ID and alternates their order across tasks and repetitions. Default: 3 tasks × 3 repetitions × 2 harnesses = 18 attempts. Use --repeats 1 for a six-attempt smoke run in a separate output directory. Output directories are never overwritten. Preserve the image, exact CLI versions, model snapshot and dated price source for reproduction. Events and stderr are local research data; keep them private.

## Budget and incomplete attempts

Set a positive total budget and a conservative positive per-attempt reserve (no greater than the budget). Before each worker the runner requires at least the reserve to remain. It stops admitting work on unknown cost, insufficient remaining reserve, or actual observed cost above the reservation. It includes all metered attempts, regardless of acceptance. The configuration and `execution.json` checkpoint capture the budget, reservation, observed spend, attempts and stop reason. An interrupted attempt is recorded as in flight/unknown until reconciled.

Neither client is constrained by this reservation inside a running attempt: an individual attempt can exceed it and provider usage may differ from trace-based estimates. Before live use, explicitly approve that residual exposure or arrange independent provider-side enforcement; do not treat these flags or a notification budget as a hard cap. The runner will not automatically retry or start another run after stopping. On worker timeout, partial stdout/stderr are preserved, cost remains unknown, and no new worker is admitted until the billing/trace discrepancy has been reconciled. A grader timeout fails that individual test and preserves its partial diagnostics.

## Review and report

Give a reviewer the review/ directory with its anonymous patch IDs plus the issue descriptions. Keep runs/ private until review is complete. Accept a patch if it implements the general contract, preserves other behavior and is suitable to merge. Reject special-casing of fixtures, unrelated behavior changes and test evasion. Write decisions in decisions.json as a JSON object mapping patch IDs (without .diff) to "accept" or "reject". Every accepted patch also needs passing original and withheld tests.

```bash
python3 run.py report ../pilot-results
```

For each harness the numerator includes all observed token cost, including failed grades and rejected patches. The denominator counts accepted attempts across repetitions. Costs are estimated at the supplied common rate card, not invoice totals. Cached input is subtracted before pricing uncached input; reasoning tokens already included in output are not charged twice. The runner stops if final usage is missing. An incomplete matrix, unknown cost, outstanding review, or zero acceptances yields a null ratio. Retain incomplete attempts and reconcile against provider billing before making a cost claim. Never pool a replacement run with the original as if the failed attempt cost nothing.

Sources: [Freehand usage and JSON events](https://github.com/microsoft/FreeHand/blob/main/docs/usage.md) · [Codex noninteractive mode](https://developers.openai.com/codex/noninteractive/).
