# DESIGN — methodology & decisions

A controlled, multi-arm test of whether the Formal-Verification-Kit (FVK) helps a coding
agent, run as headless **Claude Code** sessions on **HumanEval+**, across two models
(Claude Opus, DeepSeek-V4-pro). This is the HumanEval analogue of the SWE-bench
`fvk_experiments/` study (`../SWE-bench/fvk_experiments/`); read that for the original
design. Companion machine-readable numbers: [RESULTS.md](RESULTS.md).

## 1. What this measures

Three arms, **one variable** — what happens after the agent's first draft:

| arm | protocol |
|---|---|
| **baseline** | one genuine pass: read signature + docstring, write the function. No review. |
| **review-control** | draft → self-eval (aggregate) → **disciplined plain-English review** → revise → re-eval. No FVK. |
| **fvk-replicate** | draft → self-eval → **FVK formalize/verify** (SPEC, proof obligations, counterexamples) → revise → re-eval. |

`review-control` and `fvk-replicate` are identical except the middle phase (plain review
vs. FVK). The two questions:

1. Does FVK's formal content help **beyond disciplined plain review**? (fvk vs review)
2. Does a draft→revise scaffold help **beyond one genuine pass**? (phased vs baseline)

This is the controlled form of the FVK claim. On SWE-bench the same design found **FVK ≡
plain review** (no measurable gain from the formal content, and the phased v1 was a
"sandbagged" draft that revise merely recovered). We carry the same controls here so the
HumanEval result is comparable rather than a single-arm anecdote.

## 2. Cross-model angle

The headline question the experiment is funded to answer: can FVK let a **cheaper/faster**
model (DeepSeek-V4-pro) reach the code quality of a **flagship** one (Claude Opus) at lower
cost? So both models run all three arms, and the comparison that matters for the story is
`ds-pro + fvk` vs `opus + baseline`. The same Claude Code agent harness drives both — the
only difference is the model behind the Anthropic-protocol endpoint.

## 3. How it is run (controls)

- **Driver.** Headless `claude -p` (stream-json, `--max-turns`, web tools + the Skill tool
  denied), one workspace per (task, sample). Code: `fvk_bench/agents/claude_code.py`.
- **Sealed sessions.** A bare `claude -p` would inherit ancestor CLAUDE.md (the
  AllSetWorkspace one two levels up), user memory, and installed plugins/MCP (including a
  browser) — all confounds. Every session runs under a sealed HOME (only minimal settings)
  with `CLAUDE_*/ANTHROPIC_*/DEEPSEEK_*` scrubbed from the env, then the arm's token
  injected. The user's real `~/.claude` and shell are never modified. Code:
  `fvk_bench/agents/profile.py`.
- **Token auth, no keychain.** opus → `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`,
  read from `~/.claude/oauth-token`); ds → `ANTHROPIC_BASE_URL`+`ANTHROPIC_AUTH_TOKEN`
  (DeepSeek's Anthropic-compatible endpoint, from `.env.local`). The earlier approach of
  copying `~/.claude/.credentials.json` failed on macOS: the real token is in the keychain,
  a sealed subprocess can't refresh it, and it triggered a "cannot store" keychain prompt +
  401. Token auth sidesteps the keychain entirely.
- **Answer-key isolation.** The hidden test suite + canonical solution are written OUTSIDE
  every workspace (`runs/<id>/answers/`), exactly as the SWE-bench harness relocates each
  row's gold patch. The in-session `self_eval.py` reads them from there and prints ONLY an
  aggregate verdict (`PASS` / `FAIL <ExceptionType>`) — the harness catches the exception
  inside the subprocess and emits just the class name, so no traceback (which would carry
  the asserted input values) ever reaches the agent.
- **Contamination audit.** Each transcript is scanned for denied web-tool attempts,
  network-reaching Bash, and any direct read of the `answers/` key. A flagged session has
  its solution emptied (graded as failed). Code: `claude_code.audit_transcript`.
- **Dual-layer grading.** (1) the in-session aggregate the agent uses to guide its revise =
  treatment fidelity; (2) the authoritative local executor = the reported pass@1.

## 4. Grading

Self-contained function tasks, so no docker: each solution runs against the hidden suite in
an isolated subprocess (`fvk_bench/humaneval_exec.py`). The test data is **EvalPlus
OriginFmt** (the plus tests — ~80× the base — baked into a single OpenAI-style `check()`
function). We use a **soft guard** rather than human_eval's `reliability_guard`, which
nulls os/shutil names that EvalPlus's numpy-based tests need (it grades them 0/164); the
soft guard nulls only genuinely destructive calls and restores rmtree/rmdir for tempdir
cleanup. The agent harvests a COMPLETE function (signature included), graded with an empty
prompt so the signature isn't double-prepended.

**Gold sanity:** 163/164 canonical solutions pass the plus suite under this executor. The
one failure, `HumanEval/32` (flaky polynomial-root task, random coefficients), is excluded
from selection and grading.

**pass@1 over n samples** (HumanEval's native metric), with the upstream unbiased estimator
(`human_eval.evaluation.estimate_pass_at_k`).

## 5. Task selection

To avoid circular bias (picking tasks the graded models happen to fail), difficulty is set
by an **independent** model — DeepSeek-flash, which is not a graded arm — via single-shot
generation on all 164 tasks, n=3, pass-rate as the difficulty signal. The 10 frozen tasks
sit in the discriminating band (flash pass-rate 0.33: struggles but not at the floor). Full
method, distribution, and ids: [hard10_selection.md](hard10_selection.md). The ruler reaches
DeepSeek over a corporate MITM network via `truststore` (system trust store — proper
certificate verification, not disabled).

## 6. Caveats (honest)

- **n=10 per arm, single run.** Like the SWE-bench pilot, small-n instance flips between
  identical runs are possible; the within-arm v1→v2 figures (paired) are more robust than
  cross-arm counts.
- **Gradient is not guaranteed.** HumanEval+ is fairly easy for these models (flash solved
  76% of tasks outright; in pre-flight, ds-pro solved the sampled hard tasks). If the real
  run shows opus and ds-pro both near-ceiling on hard10, the task source is too easy to show
  the cross-model story, and a harder benchmark is needed. This will be reported plainly
  with the numbers, not papered over.
- **Selection is coarse.** n=3 gives only 4 rate levels; the 10 picked within the 0.33 band
  are near-interchangeable. Accepted deliberately over a larger-n re-run.
- **The local executor is not a security sandbox.** Subprocess + timeout + soft guard bound
  the untrusted solution; the trusted EvalPlus suite runs unguarded. Adequate for
  pure-function tasks, not a container.
