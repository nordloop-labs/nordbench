# Freehand versus Codex one-patch pilot

Three independent Python regressions cover opaque pagination cursors, nested configuration overrides, and overlapping availability intervals. Each worker receives the same broken module, public reproduction, issue and instruction. Every attempt starts with a fresh container and writable directory. Only the resulting subject.py is eligible for submission. A fresh, network-disabled grader runs the original public and withheld tests. Hidden means withheld from the worker mount: these synthetic tasks are public, so they cannot measure resistance to benchmark contamination.

## Prepare

Use a disposable Linux host with local Docker, Python 3.11+, and a dedicated OpenAI project API key exported as OPENAI_API_KEY. Both CLIs run with the same container-level permissions and a fresh home. The worker has network and inference-key access. Keep the host Docker socket, real repositories, user credentials and organizational data outside its mount. A network allowlist at the host is appropriate for controlled measurements. Use a project with an agreed spend limit. A wall clock timeout limits duration, not dollars.

From the pilot directory, select exact published CLI package versions, a dated OpenAI model ID supported by both clients, and that endpoint's standard uncached-input, cached-input and output prices in USD per million tokens. Use the same values for the whole experiment. Record your price source and date alongside the output. Both harnesses receive the same requested model ID and effort. Freehand echoes the model in its final event. The Codex usage trace does not independently attest to the backend snapshot; verify request logs for the dedicated project before interpreting small differences.

```bash
python3 -B -m unittest -v
docker build --build-arg CODEX_VERSION="${CODEX_VERSION:?}" \
  --build-arg FREEHAND_VERSION="${FREEHAND_VERSION:?}" -t nordbench-pilot .
python3 run.py run ../pilot-results --image nordbench-pilot \
  --model "${MODEL_SNAPSHOT:?}" --effort medium \
  --rates "${INPUT_USD_PER_M:?}" "${CACHED_USD_PER_M:?}" "${OUTPUT_USD_PER_M:?}"
```

The runner pins both harnesses to the same locally built image ID and alternates their order across tasks and repetitions. Default: 3 tasks × 3 repetitions × 2 harnesses = 18 attempts. Use --repeats 1 for a six-attempt smoke run in a separate output directory. Output directories are never overwritten. Preserve the image for reproduction. Events and stderr are local research data; keep them private.

## Review and report

Give a reviewer the review/ directory with its anonymous patch IDs plus the issue descriptions. Keep runs/ private until review is complete. Accept a patch if it implements the general contract, preserves other behavior and is suitable to merge. Reject special-casing of fixtures, unrelated behavior changes and test evasion. Write decisions in decisions.json as a JSON object mapping patch IDs (without .diff) to "accept" or "reject". Every accepted patch also needs passing original and withheld tests.

```bash
python3 run.py report ../pilot-results
```

For each harness the numerator includes all observed token cost, including failed grades and rejected patches. The denominator counts accepted attempts across repetitions. Costs are estimated at the supplied common rate card, not invoice totals. Cached input is subtracted before pricing uncached input; reasoning tokens already included in output are not charged twice. The runner stops if final usage is missing. An incomplete matrix, unknown cost, outstanding review, or zero acceptances yields a null ratio. Retain incomplete attempts and reconcile against provider billing before making a cost claim. Never pool a replacement run with the original as if the failed attempt cost nothing.

Sources: [Freehand usage and JSON events](https://github.com/microsoft/FreeHand/blob/main/docs/usage.md) · [Codex noninteractive mode](https://developers.openai.com/codex/noninteractive/).
