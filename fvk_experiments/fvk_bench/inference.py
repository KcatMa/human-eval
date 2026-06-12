"""Infer stage: run every (task, sample) through a sealed Claude Code session.

Writes raw/<task>/s<i>.json per sample, predictions.jsonl (one line per sample:
task_id + harvested full-function solution), and meta.json. Grading happens in
the report stage. Auth is sealed + token-based per provider (no keychain).
"""

from __future__ import annotations

import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import humaneval_data as hed
from . import humaneval_runner as runner
from .agents import claude_code as cc
from .agents.profile import (ensure_sealed_home, load_ds_env, load_oauth_token,
                             sealed_env)
from .config import EXP_ROOT, Config


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    tmp.replace(path)


def _session_setup(cfg: Config):
    """Sealed home + per-provider env + the model id to pass to `claude --model`."""
    home = ensure_sealed_home()
    if cfg.model.provider == "deepseek":
        ds = load_ds_env(EXP_ROOT / ".env.local")
        env = sealed_env(home, provider="deepseek", ds=ds)
        model = ds.get("FVK_DS_MODEL") or cfg.model.name
    else:
        oauth = load_oauth_token()
        env = sealed_env(home, provider="anthropic", oauth_token=oauth)
        model = cfg.model.name
    return home, env, model


def run_inference(cfg: Config, run_dir: Path, resume: bool = True) -> Path:
    claude_bin = cc.resolve_claude_bin()
    cc_version = cc.claude_version(claude_bin)
    tasks = hed.load_tasks(cfg.dataset.task_ids, cfg.dataset.name)
    home, env, model = _session_setup(cfg)
    template = cfg.template_path()

    for sub in ("raw", "answers"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)
    if cfg.source_path:
        _atomic_write(run_dir / "config.snapshot.yaml", cfg.source_path.read_text())

    # Stash each task's answer key OUTSIDE every workspace, once.
    answer_paths = {tid: runner.write_answer_key(run_dir, task)
                    for tid, task in tasks.items()}

    meta = {
        "run_id": run_dir.name, "arm": cfg.tag, "run_name": cfg.run_name,
        "provider": cfg.model.provider, "model": model,
        "model_label": cfg.model_label(), "dataset": cfg.dataset.name,
        "task_ids": cfg.dataset.task_ids, "n_samples": cfg.inference.n_samples,
        "max_turns": cfg.model.max_turns, "session_timeout_s": cfg.model.session_timeout_s,
        "template": cfg.prompt.template, "template_sha256": cfg.template_sha(),
        "disallowed_tools": cc.DISALLOWED_TOOLS, "cc_version": cc_version,
        "sealed_home": str(home), "started_at": _now(),
    }
    _atomic_write(run_dir / "meta.json", json.dumps(meta, indent=2))

    jobs = [(tid, s) for tid in cfg.dataset.task_ids
            for s in range(cfg.inference.n_samples)]

    def _one(tid: str, s: int) -> dict:
        raw_path = run_dir / "raw" / runner._safe(tid) / f"s{s}.json"
        if resume and raw_path.exists():
            rec = json.loads(raw_path.read_text())
            if rec.get("status") in cc.TERMINAL_STATUSES:
                return {**rec, "resumed": True}
        rec = runner.run_sample(
            task=tasks[tid], sample=s, run_dir=run_dir, template_path=template,
            arm_tag=cfg.tag, argv_model=model, max_turns=cfg.model.max_turns,
            timeout_s=cfg.model.session_timeout_s, claude_bin=claude_bin,
            session_env=env, answer_path=answer_paths[tid])
        _atomic_write(raw_path, json.dumps(rec, indent=2))
        return rec

    print(f"[{_now()}] {cfg.model_label()}: {len(jobs)} sessions "
          f"({len(cfg.dataset.task_ids)} tasks x {cfg.inference.n_samples}), "
          f"{cfg.inference.max_workers} workers", flush=True)

    records: list[dict] = []
    done = 0
    with ThreadPoolExecutor(max_workers=cfg.inference.max_workers) as pool:
        futs = {pool.submit(_one, tid, s): (tid, s) for tid, s in jobs}
        for fut in as_completed(futs):
            tid, s = futs[fut]
            rec = fut.result()
            records.append(rec)
            done += 1
            print(f"[{done}/{len(jobs)}] {tid} s{s}: {rec.get('status')} "
                  f"solution={'yes' if rec.get('solution') else 'NO'}"
                  f"{' contaminated' if rec.get('contaminated') else ''}"
                  f"{' (resumed)' if rec.get('resumed') else ''}", flush=True)

    srecords = sorted(records, key=lambda r: (r["task_id"], r["sample"]))
    pred_lines = [json.dumps({"task_id": r["task_id"], "sample": r["sample"],
                              "solution": r.get("solution", "")}) for r in srecords]
    pred_path = run_dir / "predictions.jsonl"
    _atomic_write(pred_path, "\n".join(pred_lines) + "\n")
    # Phased arms also grade the v1 draft (the v1->v2 transition signal).
    if runner.is_phased(cfg.tag):
        v1_lines = [json.dumps({"task_id": r["task_id"], "sample": r["sample"],
                                "solution": r.get("solution_v1", "")}) for r in srecords]
        _atomic_write(run_dir / "predictions_v1.jsonl", "\n".join(v1_lines) + "\n")

    meta["finished_at"] = _now()
    meta["n_contaminated"] = sum(1 for r in records if r.get("contaminated"))
    meta["n_with_solution"] = sum(1 for r in records if r.get("solution"))
    _atomic_write(run_dir / "meta.json", json.dumps(meta, indent=2))
    print(f"[{_now()}] inference done: {meta['n_with_solution']}/{len(jobs)} with "
          f"solution -> {pred_path}", flush=True)
    return pred_path
