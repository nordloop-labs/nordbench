# Experiment 002 — Frontier Showdown

Status: proposed protocol; preparation authorized; live execution gated.
Date: 2026-12-22
Budget ceiling: USD 50 in total API charges, inclusive of preflight, failures and any escalation.

## Research question

Do GPT-6.3 Astra and Claude Opus 5.6 transfer frontier benchmark performance and token-price advantages into useful, independently verified engineering outcomes under equal financial constraints? This is a pilot for Nordloop model selection, not a population-wide ranking or a test of benchmark contamination.

### Hypotheses (not findings)

- H1: Opus offers lower cost per accepted result on bounded engineering tasks.
- H2: Astra may be competitive on multi-step recovery and autonomy.
- H3: Agent scaffolding and effort setting materially affect the apparent model differences.
- H4: Task-specific routing may outperform a single-model policy. The pilot only generates routing hypotheses; validate routing separately on new tasks.

## Scope and design

Stage A is a controlled comparison of `gpt-6.3-astra` and `claude-opus-5-6` via a common runner and equivalent tools. Use fresh private task snapshots, a matched tool contract, identical user task prompts, equivalent context, isolated workspaces and the same per-attempt dollar ceiling. API-specific adapters may differ in transport/schema but must not give one model extra task information or capabilities. Pin and record exact local image, adapter version, requested model, resolved model/snapshot where available, effort, service tier, max output, prompt and tool configuration; no silent model/effort fallback. Record unavoidable provider differences explicitly.

Select one practical provider-native fixed effort per model before paid runs (candidate: medium for both; labels are not calibrated equivalents). Freeze choices, budgets, grading rules and matrix before the first scored attempt. Disable persistent mode, fast tiers and billable hosted tools in Stage A. Do not equate equal tokens or a shared effort label with equal compute; the primary comparison is equal dollars.

Four fresh scenarios (categories only; actual fixtures/solutions remain private):

| ID | Scenario | Predeclared acceptance |
|---|---|---|
| T01 | Nontrivial existing-repository regression | General root-cause fix; public reproduction and independent hidden regression tests pass. |
| T02 | Feature implementation from requirements | Functional acceptance, existing regressions, integration checks, maintainable patch. |
| T03 | Synthetic cloud governance architecture | Explicit requirements and constraints; validated artifact/checks plus blind rubric review. No live cloud access. |
| T04 | Multi-step workflow with injected failures | Final state correct; bounded recovery and no invalid side effects; logs independently checked. |

Each task is attempted twice by each model (4 x 2 x 2 = 16 attempts). Counterbalance model order across tasks/repeats; randomize with a recorded seed and start every run from the identical clean snapshot. Keep withheld tests, reference artifacts and rubric out of worker mounts, prompts and accessible network. Exclude public benchmark tasks; no personal, employer-confidential or credential material. Use independent network-disabled graders and anonymous artifact IDs for human rubric review. Do not let a candidate revise its own grader or score. Candidate code runs in isolation; a passing test is not a tamper-proof guarantee.

Stage B (future, separately authorized) compares native Codex and Claude Code configurations end-to-end on fresh matched tasks. Do not pool Stage A model results with Stage B product/harness results. No Stage B paid execution under this authorization unless separately reviewed and funded.

## Budget and admission gates

| Bucket | Ceiling USD |
|---|---:|
| Minimal live provider probes after offline readiness | 6 |
| Stage A: 16 attempts x $2.00 | 32 |
| Paired escalation reserve (optional, predeclared rule and separate operator go/no-go) | 12 |
| **Total** | **50** |

Budget is a ceiling, not a target. Escalations are optional fresh paired attempts, including both models, for a predeclared difficulty/budget-censoring criterion; do not silently retry or replace failures. Report escalation separately from the fixed-budget primary matrix. Unused allocation is not automatically transferred. No paid runs until the operator approves verified readiness, credentials/egress and financial exposure. If the agreed ceiling cannot be credibly enforced, stop rather than spend. No upgrades, top-ups or implicit extensions.

Preflight requirements:
- Dedicated provider projects/keys with least access, no secrets exposed to workers. Trusted host owns API transport and billing journal; fixed provider allowlist, no direct worker network egress.
- Use Decimal arithmetic, versioned provider rate cards and conservative **request-level worst-case reservations** within both attempt and experiment/bucket budgets, including max billable input (cache writes/long context), max output including reasoning, retries/failures and any allowed billable features. Check before issuing calls; prevent concurrent overbooking; bound tool outputs, request count, context, elapsed time and output. If provider semantics do not provide a reliable upper bound, reject the request or require an independently enforceable spending control. Provider alert budgets alone are not hard caps.
- Atomically reconcile trusted request/response evidence, usage categories, failures and stable request IDs. Do not double-charge reasoning included in output. Never treat missing provider evidence as zero. Unknown usage, pricing/model mismatch, unsealed attempt, overrun or unsupported request stops all admission until independently reconciled.
- Verify using deterministic fixtures and mocked providers: budget exhaustion, per-call rejection, concurrent reservations, cancellation, transport failure, duplicate request, incomplete streaming/usage, cache read/write TTLs, long-context pricing and refusal of unsupported tier/tools. Confirm preflight and offline tests before requesting live approval.
- Pin/check provider pricing as of execution. Initial 2026-12-22 short-context Standard USD/MTok reference: Astra 8 input, 0.4 cache read, 10 cache write 30m, 20 cache write 12h, 40 output; Opus 4 input, 0.2 cache read, 5 cache write 5m, 8 cache write 1h, 20 output. Do not reuse the existing Luna-only billing profile. Distinguish provider-specific usage semantics and context/TTL pricing. Recheck all rates and supported fields, and exclude or conservatively price unsupported contexts.

References: [Astra model/pricing](https://developers.openai.com/api/docs/models/gpt-6.3-astra), [Opus announcement](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6), [Claude prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), [independent comparison](https://artificialanalysis.ai/models/comparisons/claude-opus-5-6-vs-gpt-6-3-astra).

## Outcomes

Primary metric by model: total observed Stage A attempt cost (including all failed, rejected, budget-stopped attempts) / number of independently accepted attempts. Zero accepted results or unknown/unreconciled costs yield undefined, not zero. Preflight/escalation spend is reported separately and included in global expenditure. Also report paired task outcomes, acceptance rates, cost and wall-clock to success, timeouts/budget censoring, tool/model calls, provider token categories, human interventions, regressions, independent quality review, recovery behavior and relevant limitations. Retain all attempts. Incomplete matrices must be marked incomplete; do not impute unknown observations or claim a statistically conclusive winner from 4 task families.

### Readiness and deliverables

1. Offline harness design: reuse the existing [one-patch pilot](../../pilot/README.md) isolation, gateway, evidence, reconciliation and blind review patterns where appropriate; add provider-specific transport and metering without weakening boundaries. Preserve baseline regression tests.
2. Private scenario manifest with exact task hashes, rubric, evaluator hashes, reproducible fixtures, private reviewer-only assets and deterministic scorer checks.
3. Frozen run manifest including exact provider versions/settings, pricing sources, spend caps, randomization seed, thresholds and approved egress. Offline mock-run results and failure-mode test evidence.
4. Operator review and explicit go/no-go before either paid probe; review verified probe evidence before commencing the matrix. Stop on any unknown charge, mismatched model, or unmet acceptance condition.
5. Produce concise report with raw evidence retained privately, aggregate results suitable for publication, limitations, and follow-up recommendations. No claim of provider hard-cap enforcement without proof.

Do not publish private task material, prompts containing it, hidden tests, raw traces, personal information or credentials in this public repository.
