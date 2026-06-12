"""FVK pair-comparison experiments on HumanEval(+).

Mirrors the SWE-bench `fvk_experiments/` harness (headless `claude -p` agent
sessions, sealed home, leak audit, phased baseline/review/FVK arms) but grades
self-contained function-completion problems with the local `human_eval`
executor instead of the SWE-bench docker harness.
"""
