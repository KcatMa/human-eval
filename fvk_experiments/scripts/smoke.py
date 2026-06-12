#!/usr/bin/env python
"""One-task end-to-end smoke: build workspace -> claude session -> harvest -> grade.

    .venv/bin/python fvk_experiments/scripts/smoke.py --provider anthropic --model claude-opus-4-6
    .venv/bin/python fvk_experiments/scripts/smoke.py --provider deepseek  --model deepseek-v4-pro

Verifies the agentic loop (and, for deepseek, that DeepSeek-as-Claude-Code-backend
sustains multi-turn tool calls). Auth/env are sealed: the user's real ~/.claude and
shell are untouched; the deepseek arm reads fvk_experiments/.env.local.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

EXP_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EXP_ROOT))

from fvk_bench import humaneval_data as hed  # noqa: E402
from fvk_bench import humaneval_runner as runner  # noqa: E402
from fvk_bench.agents import claude_code as cc  # noqa: E402
from fvk_bench.agents.profile import (ensure_sealed_home, load_ds_env,  # noqa: E402
                                      load_oauth_token, sealed_env)
from fvk_bench.grade import grade_samples  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=("anthropic", "deepseek"), default="anthropic")
    ap.add_argument("--model", default="claude-opus-4-6")
    ap.add_argument("--task", default="HumanEval/0")
    ap.add_argument("--dataset", default="humaneval")
    ap.add_argument("--max-turns", type=int, default=30)
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()

    task = hed.load_tasks([args.task], args.dataset)[args.task]
    claude_bin = cc.resolve_claude_bin()
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = EXP_ROOT / "runs" / f"smoke__{args.provider}__{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)

    # Sealed home + env. Both arms use token auth (no keychain): anthropic ->
    # CLAUDE_CODE_OAUTH_TOKEN, deepseek -> ANTHROPIC_AUTH_TOKEN.
    home = ensure_sealed_home()
    ds = load_ds_env(EXP_ROOT / ".env.local") if args.provider == "deepseek" else None
    oauth = load_oauth_token() if args.provider == "anthropic" else None
    env = sealed_env(home, provider=args.provider, ds=ds, oauth_token=oauth)
    model = (ds.get("FVK_DS_MODEL") or args.model) if ds else args.model

    answer_path = runner.write_answer_key(run_dir, task)
    template = EXP_ROOT / "prompts" / "agentic" / "baseline.md"

    print(f"task={args.task} provider={args.provider} model={model}")
    print(f"sealed HOME={home}  (real ~/.claude untouched)")
    print(f"run_dir={run_dir}\n--- running session ---", flush=True)

    rec = runner.run_sample(
        task=task, sample=0, run_dir=run_dir, template_path=template,
        arm_tag="baseline", argv_model=model, max_turns=args.max_turns,
        timeout_s=args.timeout, claude_bin=claude_bin, session_env=env,
        answer_path=answer_path)

    graded = grade_samples([{"task_id": task["task_id"], "solution": rec["solution"]}],
                           {task["task_id"]: task}, ks=(1,))
    passed = graded["per_task"][task["task_id"]]["c"] == 1

    print("\n=== SMOKE RESULT ===")
    print(f"status            : {rec['status']}")
    print(f"turns             : {rec['num_turns']}")
    print(f"cost_usd          : {rec['total_cost_usd']}")
    print(f"wall_s            : {rec['wall_s']}")
    print(f"harvested_solution: {'yes' if rec['harvested_nonempty'] else 'NO'}")
    print(f"contaminated      : {rec['contaminated']} {rec['contamination_evidence'] or ''}")
    print(f"denied web/net    : {rec['audit']['counts']}")
    print(f"GRADE passed      : {'YES ✅' if passed else 'NO ❌'}  "
          f"({graded['per_task'][task['task_id']]['results']})")
    if rec["status"] != "ok":
        print(f"stderr_tail       : {rec['stderr_tail']!r}")
    (run_dir / "smoke_result.json").write_text(json.dumps(rec, indent=2))
    return 0 if (rec["status"] == "ok" and rec["harvested_nonempty"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
