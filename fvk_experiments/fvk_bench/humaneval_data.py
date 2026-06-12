"""Problem loading for the HumanEval(+) arms.

A "problem" keeps the upstream `human_eval` row shape so the local executor can
grade it unchanged:
    task_id            "HumanEval/0"
    prompt             function signature + docstring  (the ONLY part an agent sees)
    entry_point        function name under test
    test               the hidden `check(candidate)` suite  (answer key — never staged)
    canonical_solution reference body                       (answer key — never staged)

`prompt` is public; `test` + `canonical_solution` are the answer key and must be
kept out of the agent workspace (see agentic.build_workspace), exactly as the
SWE-bench harness relocates each row's gold patch + hidden tests.
"""

from __future__ import annotations

import sys
from pathlib import Path

EXP_ROOT = Path(__file__).resolve().parent.parent          # fvk_experiments/
REPO_ROOT = EXP_ROOT.parent                                # human-eval checkout
DATA_DIR = REPO_ROOT / "data"

# The upstream `human_eval` package lives at the repo root; make it importable
# without an editable install (its setup.py is pkg_resources-era and breaks on
# modern setuptools).
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

BASE_JSONL = DATA_DIR / "HumanEval.jsonl.gz"

# Vendored HumanEval+ snapshot (EvalPlus v0.1.10, OriginFmt: the plus tests baked
# into a single OpenAI-style check() function, so the local executor grades it
# unchanged). gold sanity: 163/164 canonical solutions pass (only HumanEval/32,
# the well-known flaky polynomial-root task, fails — excluded from selection).
PLUS_JSONL = EXP_ROOT / "vendor" / "evalplus_data" / "HumanEvalPlus-OriginFmt.jsonl.gz"

DATASETS = {
    "humaneval": BASE_JSONL,
    "humaneval-plus": PLUS_JSONL,
}

# Public row fields an agent may see. `test`/`canonical_solution` are withheld.
PUBLIC_FIELDS = ("task_id", "prompt", "entry_point")


def dataset_path(name: str) -> Path:
    if name not in DATASETS:
        raise ValueError(f"unknown dataset {name!r} (have {sorted(DATASETS)})")
    p = DATASETS[name]
    if not p.is_file():
        raise FileNotFoundError(
            f"dataset {name!r} not found at {p} — "
            + ("vendor the EvalPlus snapshot first" if name == "humaneval-plus"
               else "expected the upstream data file"))
    return p


def read_problems(name: str = "humaneval") -> dict[str, dict]:
    """All problems for a dataset, keyed by task_id (full upstream row shape)."""
    from human_eval.data import stream_jsonl
    return {row["task_id"]: row for row in stream_jsonl(str(dataset_path(name)))}


def load_tasks(task_ids: list[str], name: str = "humaneval") -> dict[str, dict]:
    """The pinned subset, in the given order; raises on any unknown id so a
    frozen config can never silently grade fewer problems than it declares."""
    problems = read_problems(name)
    missing = [t for t in task_ids if t not in problems]
    if missing:
        raise ValueError(f"task_ids not in {name}: {missing}")
    return {t: problems[t] for t in task_ids}


def public_view(problem: dict) -> dict:
    """The answer-key-free projection that may enter an agent workspace."""
    return {k: problem[k] for k in PUBLIC_FIELDS if k in problem}
