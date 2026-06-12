# FVK Pair-Comparison Experiments on HumanEval+

A/B test of **formal-verification-kit (FVK)** methodology as headless **Claude Code**
agent sessions, run on **HumanEval+** (EvalPlus). The question: does FVK help a model
write better code — and does it help a cheaper/faster model (DeepSeek) close the gap to
a flagship one (Claude Opus)?

**Results: [RESULTS.md](RESULTS.md)** (auto-generated, one line per run). Methodology:
[DESIGN.md](DESIGN.md). Task selection + provenance: [hard10_selection.md](hard10_selection.md).

This mirrors the SWE-bench `fvk_experiments/` harness (same `run.py`/`config`/`report`
structure, same sealed-session driver and three-arm protocol); it swaps the SWE-bench
docker grader for a local HumanEval+ executor and single-sample `solved` for
multi-sample **pass@1**.

## Arms

Each arm differs only in **what happens after the agent's first draft**. Two models are
graded — Claude Opus and DeepSeek-V4-pro — each across all three arms (6 configs).

| arm | protocol |
|---|---|
| `baseline` | one pass: read the signature + docstring, write the function. No review. |
| `review-control` | draft v1 → self-eval (aggregate pass/fail) → **plain-English review** → revise to v2. (control) |
| `fvk-replicate` | draft v1 → self-eval → **FVK formalize/verify** (SPEC, proof obligations, counterexamples) → revise to v2. |

`review-control` vs `fvk-replicate` isolates the FVK *content* from "just one more revise
pass". Both phased arms harvest v1 and v2; both are graded (the v1→v2 transition is the
revise signal). The agent's in-session self-eval (`self_eval.py`) runs the hidden suite
and returns ONLY an aggregate verdict — it never reveals the tests.

## Task set

`hard10` = 10 HumanEval+ tasks in the **discriminating band** of an independent difficulty
ruler (DeepSeek-flash, which is NOT a graded model — avoids circular bias). Full method,
distribution, and the frozen ids are in **[hard10_selection.md](hard10_selection.md)**.
"Solved" signal = **pass@1** over n=10 samples, graded against the EvalPlus (OriginFmt)
plus-test suite by the local executor.

## Setup

```bash
# deps (the upstream human_eval package is imported via sys.path — its pkg_resources-era
# setup.py won't editable-install on modern setuptools, so we don't install it)
python3 -m venv .venv
.venv/bin/pip install tqdm fire numpy pyyaml truststore
```

**Authentication — both providers use a token, neither touches the macOS keychain:**

```bash
# opus arms (provider: anthropic) — a long-lived token from setup-token (uses your
# Claude subscription, no keychain refresh, no "cannot store" prompt):
claude setup-token                       # prints sk-ant-oat01-...
printf '%s\n' '<paste-the-token>' > ~/.claude/oauth-token

# ds arms (provider: deepseek) — DeepSeek's Anthropic-compatible endpoint, read only
# into the ds session subprocess (never exported to your shell or global claude config):
cp fvk_experiments/.env.local.example fvk_experiments/.env.local
# then edit .env.local and fill FVK_DS_AUTH_TOKEN (FVK_DS_MODEL defaults to deepseek-v4-pro)
```

Why a token and not OAuth: copying `~/.claude/.credentials.json` fails on macOS (the real
token lives in the keychain; a sealed-home subprocess can't refresh it → 401 + a keychain
prompt). `setup-token` sidesteps that entirely. See [DESIGN.md](DESIGN.md) §isolation.

## Quickstart (from the human-eval repo root)

```bash
PY=.venv/bin/python
RUN="$PY fvk_experiments/run.py"

# one arm  →  prints "pass@1=… solved X/10", writes runs/<run_id>/report.md
$RUN run --config fvk_experiments/configs/hard10__ds__baseline.yaml
$RUN run --config fvk_experiments/configs/hard10__ds__fvk-replicate.yaml

# regenerate the cross-run summary
$RUN results
```

`run` stages: `--stages infer,report` (subset), `--run-id <existing>` to resume,
`--no-resume` to force fresh sessions.

## Changing the experiment

Everything is config-driven ([configs/](configs/), one per **dataset × model × arm**):

- **Which tasks**: edit `dataset.task_ids` (frozen 10 in every `hard10__*` config; the
  selection ruler is `scripts/select_hard.py`).
- **Which arm / prompt**: `tag` (`baseline`/`review-control`/`fvk-replicate`) +
  `prompt.template` (a file in [prompts/agentic/](prompts/agentic/)). The template sha256
  is recorded in `meta.json`.
- **Which model**: `model.provider` (`anthropic`→opus via setup-token, `deepseek`→ds-pro
  via `.env.local`) + `model.name`. Pair-compare arms **within** one model.
- **Samples**: `inference.n_samples` (10 for the real run).
- Regenerate all 6 configs after editing the task list / sampling:
  `.venv/bin/python fvk_experiments/scripts/build_configs.py`.

## Where results land

```
runs/<run_name>__<utc-ts>/
  config.snapshot.yaml       exact config used
  meta.json                  model, template sha256, timing, contamination counts
  raw/<task>/s<i>.jsonl       full stream-json transcript per (task, sample)
  raw/<task>/s<i>.json        harvested record: solution, status, audit
  answers/<task>.json         the hidden test + canonical solution — OUTSIDE every
                              workspace (answer-key isolation)
  predictions.jsonl           {task_id, sample, solution} (+ predictions_v1.jsonl, phased)
  report.md / summary.json    human + machine readable per-run pass@1 (and v1→v2)
RESULTS.md                    cross-run summary table
```

Agent workspaces live OUTSIDE the repo (`~/.cache/fvk-humaneval-ws/`) so no ancestor
CLAUDE.md is discoverable from a session.

## License & attribution

A fork of [openai/human-eval](https://github.com/openai/human-eval) (MIT). HumanEval+
test data is vendored from [EvalPlus](https://github.com/evalplus/evalplus) (Apache-2.0),
v0.1.10 OriginFmt, under [vendor/evalplus_data/](vendor/evalplus_data/). The FVK
methodology is from [grosu/formal-verification-kit](https://github.com/grosu/formal-verification-kit) (MIT).
