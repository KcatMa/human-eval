#!/usr/bin/env python
"""CLI for FVK HumanEval(+) experiments.

    .venv/bin/python fvk_experiments/run.py run --config fvk_experiments/configs/<cfg>.yaml
    .venv/bin/python fvk_experiments/run.py results
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fvk_bench.config import EXP_ROOT, load_config  # noqa: E402

STAGES = ("infer", "report")


def _ts() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")


def cmd_run(args) -> int:
    from fvk_bench.inference import run_inference
    from fvk_bench.report import write_results_index, write_run_report

    cfg = load_config(args.config)
    stages = args.stages.split(",")
    bad = set(stages) - set(STAGES)
    if bad:
        raise SystemExit(f"unknown stages: {sorted(bad)} (valid: {','.join(STAGES)})")

    run_id = args.run_id or f"{cfg.run_name}__{_ts()}"
    run_dir = EXP_ROOT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    print(f"run_id: {run_id}\nrun_dir: {run_dir}", flush=True)

    if "infer" in stages:
        run_inference(cfg, run_dir, resume=not args.no_resume)
    if "report" in stages:
        write_run_report(run_dir)
        write_results_index()
        s = json.loads((run_dir / "summary.json").read_text())
        p1 = s["pass_at_k"].get("pass@1")
        print(f"\n=== {s['arm']} / {s['model']}: pass@1="
              f"{p1:.3f} solved {s['solved_any_count']}/{s['n_tasks']} ===" if p1 is not None
              else f"\n=== {s['arm']} / {s['model']}: solved "
              f"{s['solved_any_count']}/{s['n_tasks']} ===", flush=True)
    return 0


def cmd_results(args) -> int:
    from fvk_bench.report import write_results_index
    out = write_results_index()
    print(f"results index regenerated: {out}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="run one arm from a config")
    pr.add_argument("--config", required=True)
    pr.add_argument("--stages", default="infer,report")
    pr.add_argument("--run-id", default=None)
    pr.add_argument("--no-resume", action="store_true")
    pr.set_defaults(fn=cmd_run)

    ps = sub.add_parser("results", help="regenerate RESULTS.md")
    ps.set_defaults(fn=cmd_results)

    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
