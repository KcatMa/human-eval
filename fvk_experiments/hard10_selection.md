# hard10 — frozen task selection (provenance)

The 10 tasks the experiment grades, and exactly how they were chosen. Frozen
2026-06-12. Used by `configs/hard10__*.yaml` (regenerate via
`scripts/build_configs.py`).

## Why these 10 — an independent difficulty ruler

To avoid circular bias (picking tasks the graded models — opus, ds-pro — happen
to fail), difficulty is measured by an **independent** model that is NOT a graded
arm: **DeepSeek-flash**, single-shot generation (not agentic), on HumanEval+
(EvalPlus OriginFmt). Per task we sampled n=3 completions and graded them; the
flash pass-rate is the difficulty signal.

Ruler command:

    .venv/bin/python fvk_experiments/scripts/select_hard.py --n 3

## flash pass-rate distribution (163 tasks; HumanEval/32 excluded, see below)

| flash pass-rate | tasks |
|---|---|
| 1.0 (all pass) | 125 |
| 0.67 | 18 |
| 0.33 | 11 |
| 0.0 (all fail) | 9 |

HumanEval+ is fairly easy for flash (76% of tasks fully solved), so the
discriminating band is narrow. We pick from the **0.33 band** — flash struggles
(solves 1 of 3) but is not at the 0.0 floor (which may be too hard for opus too,
i.e. no gradient). 10 of the 11 tasks in that band:

## The frozen 10

flash pass-rate 0.33 (1/3) for every one:

- HumanEval/47, HumanEval/59, HumanEval/81, HumanEval/86, HumanEval/102,
  HumanEval/116, HumanEval/124, HumanEval/127, HumanEval/130, HumanEval/163

## Exclusions

- **HumanEval/32** (polynomial-root, `find_zero`): the well-known flaky task —
  its canonical solution depends on random coefficients and fails even gold
  sanity (163/164 canonical solutions pass the plus suite; only /32 doesn't). Not
  a valid grading target, so excluded from the ruler and from selection.

## Caveats (honest)

- **n=3 is coarse**: only 4 possible rates (0, .33, .67, 1.0); the 11 band tasks
  are indistinguishable at 0.33, so the 10 picked vs the 1 dropped is near-
  arbitrary within the band. The user accepted this rather than re-running at
  larger n.
- **Gradient is not yet proven**: flash finding these hard does not guarantee opus
  and ds-pro will spread out on them. If the real run shows opus near-ceiling on
  these 10, a harder task source is needed — this will be reported with results.
