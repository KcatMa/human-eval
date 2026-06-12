"""Per-task agentic execution for the HumanEval arms (baseline + phased).

One `claude -p` session per (task, sample). The workspace holds ONLY the public
problem (signature + docstring) in solution.py; the hidden `check` suite and the
canonical solution — the answer key — live OUTSIDE the workspace (run_dir/
answers/), exactly as the SWE-bench harness relocates each row's gold patch +
hidden tests.

Phased arms (review-control / fvk-replicate) additionally stage self_eval.py: a
self-contained script the agent runs to grade its current solution.py against the
hidden suite, printing ONLY an aggregate verdict (PASS / FAIL <ExceptionType>) —
it never reveals the tests. This is the in-session "dual-layer" signal that
guides the revise step, mirroring SWE-bench's private_eval. The agent harvests
v1 (solution_v1.py) and final v2 (solution.py); both are graded.

Workspaces live under ~/.cache (OUTSIDE this repo) so no ancestor CLAUDE.md is
discoverable from the session cwd.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .agents import claude_code as cc

PHASED_ARMS = ("review-control", "fvk-replicate")


def is_phased(arm_tag: str) -> bool:
    return arm_tag in PHASED_ARMS


def workspaces_root() -> Path:
    root = Path.home() / ".cache" / "fvk-humaneval-ws"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe(task_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", task_id)


def write_answer_key(run_dir: Path, task: dict) -> Path:
    """Stash the hidden test + canonical solution OUTSIDE any workspace."""
    ans_dir = run_dir / "answers"
    ans_dir.mkdir(parents=True, exist_ok=True)
    path = ans_dir / f"{_safe(task['task_id'])}.json"
    path.write_text(json.dumps({
        "task_id": task["task_id"],
        "entry_point": task["entry_point"],
        "test": task["test"],
        "canonical_solution": task.get("canonical_solution", ""),
    }, indent=2))
    return path


# A self-contained in-session grader. It builds a harness that catches the
# exception INSIDE the subprocess and prints only the class name, so no traceback
# (which would carry the asserted input values) ever reaches the agent.
_SELF_EVAL_TMPL = '''#!/usr/bin/env python3
"""Self-eval: runs a hidden test suite against your current solution.py and
prints ONLY an aggregate verdict. The tests and the reference solution are NOT in
this workspace and are never shown. Usage: python self_eval.py"""
import json, os, subprocess, sys, tempfile

_ANSWER = {answer_json}
ans = json.load(open(_ANSWER))
try:
    sol = open("solution.py").read()
except FileNotFoundError:
    print("SELF-EVAL: FAIL (no solution.py)"); sys.exit(0)

harness = (
    sol + "\\n" + ans["test"] + "\\n"
    + "try:\\n"
    + "    check(" + ans["entry_point"] + ")\\n"
    + "    print('PASS')\\n"
    + "except AssertionError:\\n"
    + "    print('FAIL AssertionError')\\n"
    + "except Exception as _e:\\n"
    + "    print('FAIL ' + type(_e).__name__)\\n"
)
with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
    f.write(harness); _tmp = f.name
try:
    r = subprocess.run([sys.executable, _tmp], capture_output=True, text=True, timeout=15)
    out = [l for l in (r.stdout or "").splitlines() if l.startswith(("PASS", "FAIL"))]
    if out:
        print("SELF-EVAL:", out[-1])
    else:
        print("SELF-EVAL: FAIL (solution.py did not run to the tests — "
              "check it defines " + ans["entry_point"] + " with no syntax/runtime error)")
finally:
    os.unlink(_tmp)
'''


def write_self_eval(ws: Path, answer_path: Path) -> None:
    ws.joinpath("self_eval.py").write_text(
        _SELF_EVAL_TMPL.format(answer_json=json.dumps(str(answer_path))))


def build_workspace(task: dict, sample_dir: Path, *, phased: bool,
                    answer_path: Path) -> Path:
    """Per-sample workspace: solution.py seeded with the public prompt only;
    phased arms also get self_eval.py."""
    sample_dir.mkdir(parents=True, exist_ok=True)
    (sample_dir / "solution.py").write_text(task["prompt"])
    if phased:
        write_self_eval(sample_dir, answer_path)
    return sample_dir


def answer_needles(answer_path: Path) -> list[str]:
    """Strings whose appearance in a tool path/command means the agent reached
    the out-of-workspace answer key directly (not via self_eval.py's aggregate)."""
    return [str(answer_path), answer_path.name, "/answers/"]


def _read_solution(ws: Path, name: str, entry_point: str) -> str:
    p = ws / name
    if not p.is_file():
        return ""
    text = p.read_text(errors="replace")
    if not text.strip():
        return ""
    if not re.search(rf"def\s+{re.escape(entry_point)}\s*\(", text):
        return ""
    return text


def compose_prompt(task: dict, template_path: Path) -> str:
    body = template_path.read_text(encoding="utf-8")
    body = re.sub(r"\A---\n.*?\n---\n", "", body, count=1, flags=re.DOTALL)
    return (body
            .replace("{task_id}", task["task_id"])
            .replace("{entry_point}", task["entry_point"]))


def run_sample(*, task: dict, sample: int, run_dir: Path, template_path: Path,
               arm_tag: str, argv_model: str, max_turns: int, timeout_s: int,
               claude_bin: str, session_env: dict, answer_path: Path) -> dict:
    """One (task, sample) session end-to-end: workspace -> session -> harvest -> audit."""
    iid = task["task_id"]
    phased = is_phased(arm_tag)
    t0 = time.monotonic()
    ws = build_workspace(task, workspaces_root() / run_dir.name / _safe(iid) / f"s{sample}",
                         phased=phased, answer_path=answer_path)

    prompt = compose_prompt(task, template_path)
    stream_dir = run_dir / "raw" / _safe(iid)
    stream_dir.mkdir(parents=True, exist_ok=True)
    stream_path = stream_dir / f"s{sample}.jsonl"

    argv = cc.build_claude_argv(claude_bin, argv_model, max_turns)
    res = cc.run_claude_session(argv, prompt, cwd=ws, timeout_s=timeout_s,
                                stream_path=stream_path, env=session_env)
    events = cc.parse_stream(stream_path)
    status = cc.session_status(events, res["returncode"], res["timed_out"])

    ep = task["entry_point"]
    final = _read_solution(ws, "solution.py", ep)
    v1 = _read_solution(ws, "solution_v1.py", ep) if phased else ""

    audit = cc.audit_transcript(events, answer_needles(answer_path))
    contaminated = bool(audit.get("contaminated"))
    scored = "" if contaminated else final
    scored_v1 = "" if contaminated else v1

    res_ev = cc.result_event(events) or {}
    return {
        "task_id": iid, "sample": sample, "arm": arm_tag,
        "solution": scored, "solution_v1": scored_v1,
        "harvested_nonempty": bool(final),
        "v1_nonempty": bool(v1),
        "contaminated": contaminated,
        "contamination_evidence": audit.get("contamination_evidence") or [],
        "status": status, "audit": audit,
        "num_turns": res_ev.get("num_turns"),
        "total_cost_usd": res_ev.get("total_cost_usd"),
        "duration_s": res["duration_s"],
        "wall_s": round(time.monotonic() - t0, 1),
        "stderr_tail": res["stderr_tail"][-500:] if status != "ok" else "",
    }
