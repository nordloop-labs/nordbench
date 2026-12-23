# Experiment 004 — The Alien Organisation Experiment

[Collective Intelligence & Emergent Organisation](https://github.com/nordloop-labs/nordloop/issues/4) · Nordbench · Protocol draft v0.1 · 23 December 2026

**Question.** When familiar team structures become costly, do agents reorganise in response to feedback? Can learners without language pretraining find similarly effective structures?

[Experiment 003C](https://github.com/nordloop-labs/nordbench/pull/5) describes structures that emerge under fixed tasks. Here we manipulate the payoff for each structure. Keep the 003A–C matrix, handoff and results separate. Reuse six seats, private simultaneous ballots, mutual additions, unilateral removal and label-independent signatures from [the pinned 003C reference](https://github.com/nordloop-labs/nordbench/blob/4b655503e295367e536e966b6d114b0652536970/experiments/003-ensemble-behaviour/topology_reference.py). Vendor neither private traces nor prompts.

## 004A · First milestone — a local scoring oracle

Start with six anonymous seats and 15 possible undirected edges. Every pair needs to exchange one unit per step. For each of the 32,768 labelled graphs compute

    loss(G) = sum over unordered pairs of distance(i,j)
            + sum over present edges of price(i,j)

Use shortest-path hop count and a penalty of 12 for each disconnected pair. Lower is better. Retain all minimisers, including ties. This optimum covers static routing under the stated loss only. It says nothing about the best real organisation.

| Regime | Edge price | Expected optimum | Check |
| --- | --- | --- | --- |
| Cheap links | 0.25 | Complete | 15 hops + 3.75 = 18.75 |
| Expensive links | 2 | Any of six labelled stars | 25 hops + 10 = 35 |
| Hidden costs | Pair-specific seeded prices | Enumerate before evaluation | Seal costs and answers outside agent context |

A candidate with m links has distance sum at least 30 − m. Below five links a graph must be disconnected, adding at least ten penalty units above that bound. At five links a star attains the connected bound. These checks catch distance and double-counting errors. Include an empty graph check (180), seat permutations and an independent shortest-path implementation.

For hidden costs sample each price independently from {0.25, 2, 4} using a fixed generator and canonical pair order. Freeze generator version and evaluation seed commitments before runs. Include all evaluation draws and report a prespecified subset whose optima exclude flat, star and two bridged trios. Reveal rewards only. Validate on disjoint development draws. If the subset is empty report it as unavailable.

**Acceptance** — One offline command, deterministic summary, full optimum sets, reproducible seeds and passing tests. No model or cloud access required. Estimate one small implementation PR. Stop here for review before training or inference.

## 004B · Counterfactual adaptation

- Start from the four 003C graphs. Randomise seat labels and balance cheap → expensive → cheap against the reverse. Use 12 simultaneous revisions per phase, with no reset or announcement at transitions. Pair each run with an unchanged-price control of equal duration and a frozen initial graph.
- Each seat observes its neighbours, anonymised roster, own previous ballot and common scalar loss. Allow one private neighbour ballot per step, no other communication in the first simulation. Keep the action interface and budget identical across framings. Score the graph after each revision.
- Within each pretrained model, vary only the narrative wrapper (company, unfamiliar entities, abstract symbols). Preserve the same numerical instructions and feedback, rotate prompts, and separate independent contexts. Include a random-ballot policy and a heuristic that keeps improvements. Account for coordination failures under mutual consent.
- Primary outcome is mean excess loss above the contemporaneous optimum during the first 12 post-switch steps. Compare with freezing the last pre-switch graph under the new prices. Analyse no-change controls for spontaneous drift. Report absolute gap even when the frozen graph was already optimal.
- Report time to reach within 5% of optimum for two consecutive steps, censor unrecovered runs, and compare return-phase loss with the original phase. Track exact signatures, framing effects, communication density and all failures. Multiple shapes can perform equally well.
- Lock model versions, independent task seeds, sample size, episode limits, cost caps and exclusions before collection. Pair runs by task, start and seed. Report uncertainty clustered by independent environment, with raw counts for small pilots. Keep 003 metrics separate.

## 004C · Independent discovery controls

Train randomly initialised non-language policies on numeric inputs only, then evaluate on unseen costs with weights frozen. Include evolutionary search as a separate comparator. Report training cost, evaluation budget and architecture separately. Match observations and action opportunities, test alternative encodings, and repeat across independent training seeds. A central oracle is a performance bound, never a peer.

| Finding | Permitted interpretation |
| --- | --- |
| Framing changes behaviour at fixed economics | Sensitivity to context, with training origin unresolved |
| Teams switch toward new optima and recover when prices revert | Evidence of adaptation within the episode |
| Learners without language pretraining also reach those optima | Human text was unnecessary for those learners in this simulator |
| Similar forms persist despite poor payoffs | Investigate coordination barriers, exploration and prior biases |

No observed topology can identify what a pretrained model memorised. Human-designed rewards, architecture and ballot rules remain possible causes of convergence. Defer failures, changing expertise, congestion penalties and human comparisons until the basic controls work.

## Status and boundaries

Design only. No live runs, training, recruitment, spending, infrastructure changes or publication. Keep the simulator isolated. Submit reviewed results with code revision, seed manifest, controls, costs, failures and limitations before considering Observatory inclusion. [METR’s assessment](https://metr.org/blog/2026-12-22-anthropic-alignment-assessment/) motivates the track. [Counterfactual task evaluation](https://arxiv.org/abs/2307.02477) motivates varying conditions.
