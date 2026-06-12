"""Report stage: grade the harvested solutions, estimate pass@k, write
summary.json + report.md per run, and regenerate RESULTS.md across all runs.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import humaneval_data as hed
from .config import EXP_ROOT
from .grade import grade_samples


def _read_predictions(run_dir: Path) -> list[dict]:
    out = []
    for line in (run_dir / "predictions.jsonl").read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def write_run_report(run_dir: Path, *, timeout: float = 6.0,
                     n_workers: int = 4) -> Path:
    meta = json.loads((run_dir / "meta.json").read_text())
    preds = _read_predictions(run_dir)
    problems = hed.load_tasks(meta["task_ids"], meta["dataset"])

    samples = [{"task_id": p["task_id"], "solution": p.get("solution", "")}
               for p in preds]
    graded = grade_samples(samples, problems, timeout=timeout, n_workers=n_workers)

    # Phased arms: also grade the v1 draft, for the v1->v2 (revise) signal.
    v1_pass = None
    v1_path = run_dir / "predictions_v1.jsonl"
    if v1_path.exists():
        v1_preds = [json.loads(l) for l in v1_path.read_text().splitlines() if l.strip()]
        v1_samples = [{"task_id": p["task_id"], "solution": p.get("solution", "")}
                      for p in v1_preds]
        v1_pass = grade_samples(v1_samples, problems, timeout=timeout,
                                n_workers=n_workers)["pass_at_k"]

    # tasks solved at least once (pass@n_samples-ish signal) and fully.
    per_task = graded["per_task"]
    solved_any = sorted(t for t, v in per_task.items() if v["c"] > 0)
    n_tasks = len(meta["task_ids"])

    summary = {
        "run_id": run_dir.name, "arm": meta["arm"], "run_name": meta["run_name"],
        "provider": meta["provider"], "model": meta["model"],
        "model_label": meta["model_label"], "dataset": meta["dataset"],
        "n_tasks": n_tasks, "n_samples": meta["n_samples"],
        "pass_at_k": graded["pass_at_k"],
        "pass_at_k_v1": v1_pass,
        "solved_any_count": len(solved_any), "solved_any": solved_any,
        "n_contaminated": meta.get("n_contaminated", 0),
        "per_task": {t: {"c": v["c"], "n": v["n"]} for t, v in per_task.items()},
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    lines = [
        f"# {meta['run_name']}", "",
        f"- arm: **{meta['arm']}**  model: `{meta['model']}` ({meta['provider']})",
        f"- dataset: {meta['dataset']}  tasks: {n_tasks}  samples/task: {meta['n_samples']}",
        f"- contaminated samples: {meta.get('n_contaminated', 0)}", "",
        "## pass@k",
        "",
        "| metric | value |", "|---|---|",
    ]
    for k, v in graded["pass_at_k"].items():
        v1v = (v1_pass or {}).get(k)
        v1s = f" (v1: {v1v:.3f})" if v1v is not None else ""
        lines.append(f"| {k} | {v:.3f}{v1s} |")
    lines += ["", f"solved-at-least-once: {len(solved_any)}/{n_tasks}", "",
              "## per task (correct/n)", "", "| task | c/n |", "|---|---|"]
    for t in meta["task_ids"]:
        v = per_task.get(t, {"c": 0, "n": 0})
        lines.append(f"| {t} | {v['c']}/{v['n']} |")
    out = run_dir / "report.md"
    out.write_text("\n".join(lines) + "\n")
    return out


def write_results_index() -> Path:
    runs_dir = EXP_ROOT / "runs"
    rows = []
    for sjson in sorted(runs_dir.glob("*/summary.json")):
        if sjson.parent.name.startswith("smoke__"):
            continue
        rows.append(json.loads(sjson.read_text()))

    lines = ["# RESULTS — HumanEval(+) FVK arms", "",
             "| run | dataset | model | arm | pass@1 | solved/tasks | contam |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        p1 = r["pass_at_k"].get("pass@1")
        p1s = f"{p1:.3f}" if p1 is not None else "—"
        lines.append(
            f"| {r['run_id']} | {r['dataset']} | {r['model']} | {r['arm']} | "
            f"{p1s} | {r['solved_any_count']}/{r['n_tasks']} | {r['n_contaminated']} |")
    out = EXP_ROOT / "RESULTS.md"
    out.write_text("\n".join(lines) + "\n")
    return out
