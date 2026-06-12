#!/usr/bin/env python
"""Generate the 6 frozen experiment configs (hard10 x {opus, ds} x 3 arms).

    .venv/bin/python fvk_experiments/scripts/build_configs.py

The 10 tasks are frozen from the flash difficulty ruler (scripts/select_hard.py;
provenance in hard10_selection.md). Edit HARD10 / N_SAMPLES here and regenerate.
"""

from __future__ import annotations

from pathlib import Path

EXP_ROOT = Path(__file__).resolve().parent.parent
CONFIGS = EXP_ROOT / "configs"

# Frozen 2026-06-12 from the DeepSeek-flash difficulty ruler (n=3, OriginFmt):
# the discriminating band — flash pass-rate 0.33, struggles but not at the floor.
HARD10 = [
    "HumanEval/47", "HumanEval/59", "HumanEval/81", "HumanEval/86",
    "HumanEval/102", "HumanEval/116", "HumanEval/124", "HumanEval/127",
    "HumanEval/130", "HumanEval/163",
]

N_SAMPLES = 10
DATASET = "humaneval-plus"

# arm -> (template, max_turns, session_timeout_s). Phased arms get more turns/time.
ARMS = {
    "baseline": ("prompts/agentic/baseline.md", 40, 600),
    "review-control": ("prompts/agentic/review-control.md", 60, 900),
    "fvk-replicate": ("prompts/agentic/fvk-replicate.md", 60, 900),
}
# model-key -> (provider, name, max_workers)
MODELS = {
    "opus": ("anthropic", "claude-opus-4-6", 3),
    "ds": ("deepseek", "deepseek-v4-pro", 4),
}


def render(mkey, prov, mname, workers, arm, tmpl, turns, timeout) -> str:
    ids = "\n".join(f"    - {t}" for t in HARD10)
    return f"""run_name: hard10-{mkey}-{arm}
tag: {arm}

dataset:
  name: {DATASET}
  task_ids:
{ids}

model:
  provider: {prov}
  name: {mname}
  max_turns: {turns}
  session_timeout_s: {timeout}

inference:
  n_samples: {N_SAMPLES}
  max_workers: {workers}

prompt:
  template: {tmpl}
"""


def main() -> int:
    CONFIGS.mkdir(parents=True, exist_ok=True)
    written = []
    for mkey, (prov, mname, workers) in MODELS.items():
        for arm, (tmpl, turns, timeout) in ARMS.items():
            text = render(mkey, prov, mname, workers, arm, tmpl, turns, timeout)
            path = CONFIGS / f"hard10__{mkey}__{arm}.yaml"
            path.write_text(text)
            written.append(path.name)
    print(f"wrote {len(written)} configs:")
    for n in written:
        print(f"  {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
