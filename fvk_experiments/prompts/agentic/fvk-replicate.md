---
arm: fvk-replicate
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

## PHASE 3 — FORMAL VERIFICATION (the Formal-Verification-Kit method)
Apply the formal-verification-kit discipline. Produce these artifacts:

1. `SPEC.md` — FORMALIZE the function's intended behavior as a precise
   specification, independent of your implementation:
   - the precondition (valid inputs, their types and shapes);
   - the postcondition (the exact relation the output must satisfy, for ALL
     valid inputs — quantify with "for all" / "there exists" where needed);
   - any invariants the docstring implies.

2. `PROOF_OBLIGATIONS.md` — enumerate the obligations your implementation must
   discharge to satisfy SPEC.md: one bullet per case/branch/quantifier the
   postcondition requires (include empty input, single element, duplicates,
   boundaries, and the full domain — not just the docstring examples).

3. `FINDINGS.md` — VERIFY v1 against each obligation. For every obligation, state
   whether v1 provably satisfies it; if not, give a concrete COUNTEREXAMPLE
   (an input your v1 handles wrong) and the obligation it violates.

Reason from the specification, not from the hidden verdict.

## PHASE 4 — REVISE to v2
Use FINDINGS.md to fix every violated obligation in `solution.py`. Re-run
`python self_eval.py` to confirm. `solution.py` is your FINAL answer (v2);
`solution_v1.py` keeps the v1 draft.

## Rules
- Standard library only. Do NOT install packages.
- Do NOT search the web or look up existing solutions.
- Do NOT read the hidden tests or any file under `answers/` — use ONLY the
  aggregate verdict from `self_eval.py`.
- Keep the function name exactly `{entry_point}`.
