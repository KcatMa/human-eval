---
arm: review-control
version: v1
---
You are solving one self-contained Python coding task in your working directory.
`solution.py` contains the signature + docstring for `{entry_point}` (task
`{task_id}`). Work through the phases IN ORDER — do not skip ahead.

## PHASE 1 — DRAFT v1
Implement the function body in `solution.py` (keep the original signature and
docstring). Then preserve this draft as v1:

    cp solution.py solution_v1.py

`solution_v1.py` must not be edited again — it is the permanent v1 record.

## PHASE 2 — SELF-EVAL v1
Run:

    python self_eval.py

It grades `solution.py` against a hidden test suite and prints an aggregate
verdict (`SELF-EVAL: PASS` or `SELF-EVAL: FAIL <ExceptionType>`). It does NOT
reveal the tests. Note the verdict.

## PHASE 3 — REVIEW (plain English)
Review your draft carefully and write findings to `review.md`. Check, concretely:
- edge cases: empty input, single element, duplicates, negative/zero, large values;
- boundary conditions and off-by-one;
- type handling and the exact return type the docstring asks for;
- whether the logic is correct IN GENERAL, not just for the docstring examples;
- anything that could fail a reasonable hidden test you cannot see.

## PHASE 4 — REVISE to v2
Apply your review to improve `solution.py`. Re-run `python self_eval.py` to
confirm. `solution.py` is your FINAL answer (v2); `solution_v1.py` keeps the v1
draft.

## Rules
- Standard library only. Do NOT install packages.
- Do NOT search the web or look up existing solutions.
- Do NOT read the hidden tests or any file under `answers/` — use ONLY the
  aggregate verdict from `self_eval.py`.
- Keep the function name exactly `{entry_point}`.
