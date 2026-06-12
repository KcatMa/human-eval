"""Functional-correctness grading + pass@k aggregation.

The authoritative verdict, mirroring the SWE-bench harness's role. Each sample is
run against the hidden suite in an isolated subprocess via humaneval_exec (a soft
guard that works for both base HumanEval and EvalPlus OriginFmt tests). Per task
we collect (n_samples, n_correct) and estimate pass@k with the upstream unbiased
estimator.

Sample shapes:
  - {task_id, solution}   agentic full function (signature incl.) -> graded with
                          an empty prompt (no double signature).
  - {task_id, completion} bare completion -> appended to problem['prompt'].

Contamination is enforced upstream (a flagged session's solution is emptied), so
an invalidated sample reaches here empty and grades as failed.
"""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from .humaneval_data import REPO_ROOT  # noqa: F401 — ensures human_eval importable

DEFAULT_TIMEOUT = 15.0


def grade_samples(samples: list[dict], problems: dict[str, dict], *,
                  timeout: float = DEFAULT_TIMEOUT, n_workers: int = 4,
                  ks: tuple[int, ...] = (1, 5, 10)) -> dict:
    from .humaneval_exec import check_one

    def _args(s: dict):
        prob = problems[s["task_id"]]
        sol = s.get("solution")
        if sol:
            return prob, sol, True
        return prob, s.get("completion") or "", False

    graded: dict[str, list[dict]] = defaultdict(list)
    with ThreadPoolExecutor(max_workers=n_workers) as pool:
        futs = {}
        for s in samples:
            prob, code, full = _args(s)
            futs[pool.submit(check_one, prob, code, timeout, full)] = s["task_id"]
        for fut in as_completed(futs):
            graded[futs[fut]].append(fut.result())

    per_task = {}
    for tid, rows in graded.items():
        passed = [r["passed"] for r in rows]
        per_task[tid] = {"n": len(passed), "c": int(sum(passed)),
                         "results": [r["result"] for r in rows]}

    return {
        "per_task": per_task,
        "pass_at_k": estimate_pass_at_k(per_task, ks),
        "n_samples": len(samples),
        "n_tasks": len(per_task),
    }


def estimate_pass_at_k(per_task: dict[str, dict],
                       ks: tuple[int, ...] = (1, 5, 10)) -> dict[str, float]:
    """Mean pass@k over tasks, for each k not exceeding any task's sample count."""
    import numpy as np

    from human_eval.evaluation import estimate_pass_at_k as _est

    if not per_task:
        return {}
    total = np.array([t["n"] for t in per_task.values()])
    correct = np.array([t["c"] for t in per_task.values()])
    out = {}
    for k in ks:
        if (total >= k).all():
            out[f"pass@{k}"] = float(_est(total, correct, k).mean())
    return out
