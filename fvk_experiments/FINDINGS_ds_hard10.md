# Findings — DeepSeek-V4-pro on hard10 (baseline / review-control / fvk-replicate)

First real result of the HumanEval+ FVK experiment. Three arms, one model
(DeepSeek-V4-pro), 10 hard tasks, **n=10 samples/task → pass@1**. Method:
[DESIGN.md](DESIGN.md). Task selection: [hard10_selection.md](hard10_selection.md).
Per-run artifacts under `runs/hard10-ds-*` (summary/report/predictions committed;
raw transcripts kept locally only — 330 MB).

## Results

| task | baseline | review-control | fvk-replicate |
|---|---|---|---|
| HumanEval/47 | 8/10 | 10/10 | 10/10 |
| HumanEval/59 | 10/10 | 10/10 | 10/10 |
| HumanEval/81 | 10/10 | 10/10 | 10/10 |
| HumanEval/86 | 10/10 | 10/10 | 10/10 |
| HumanEval/102 | 10/10 | 10/10 | 10/10 |
| HumanEval/116 | 7/10 | 8/10 | **6/10** |
| HumanEval/124 | 8/10 | 10/10 | 10/10 |
| HumanEval/127 | 10/10 | 10/10 | 10/10 |
| HumanEval/130 | 10/10 | 9/10 | 10/10 |
| HumanEval/163 | 0/10 | 9/10 | 10/10 |
| **pass@1** | **0.830** | **0.960** | **0.960** |

## What the numbers say (honestly)

1. **The phased draft→revise scaffold works: 0.83 → 0.96 (+0.13).** Letting the
   model self-eval and revise lifts ds-pro meaningfully. The biggest single win is
   `HumanEval/163`, which baseline cannot solve at all (0/10) but the phased arms
   rescue to 9–10/10.

2. **FVK adds nothing over plain review: fvk-replicate (0.96) == review-control
   (0.96).** Replacing the formal-verification content (SPEC, proof obligations,
   counterexamples) with a disciplined plain-English review gives the identical
   score. Task-by-task, FVK vs review trade wins and losses that net to zero: FVK
   is marginally better on 163/130 but *worse* on 116 (8→6). The formal methods
   produced no measurable gain over "review your draft carefully."

3. **The improvement is the revise loop, not FVK.** Without the `review-control`
   arm, the 0.83→0.96 jump would be misattributed to FVK. With it, the source is
   clear: it's the act of revising, which plain review delivers just as well.

This **reproduces the SWE-bench result** (`../SWE-bench/fvk_experiments/`), where
FVK also tied plain review with zero net gain.

## Caveats

- **Single run, n=10.** Small-sample flips are possible; the within-arm v1→v2 and
  the cross-arm tie are consistent but not error-barred.
- **Contamination.** review-control and fvk-replicate each had **4 samples** (of
  100) flagged by the audit for reaching the answer key and emptied (graded as
  fail). 0.96 is the conservative, post-invalidation number. baseline: 0.
- **Ceiling reached.** Both phased arms hit 0.96 — near the top. ds-pro is already
  strong on these tasks; opus (stronger) would likely be at or above this, so the
  cross-model "cheap catches flagship" gradient these 10 tasks can show is small.
  **opus was not run** (decision: the ceiling signal made it low-value here).

## Bottom line for the FVK-for-cheaper-models story

The funded hypothesis was "FVK lets a cheaper model write better code." On this
set, the honest result is: **a draft→self-eval→revise *flow* lifts the cheaper
model (+0.13), but the FVK *content* specifically does not — plain review matches
it exactly.** If the product is "give cheaper models a revise loop," that's
supported; if it's "FVK's formal methods are the special sauce," this data does
not support it (and neither did SWE-bench). A harder task source would be needed
to test whether FVK separates from plain review where tasks actually strain the
models.
