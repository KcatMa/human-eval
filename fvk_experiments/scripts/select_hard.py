#!/usr/bin/env python
"""Pick the 10 hard tasks using an INDEPENDENT difficulty ruler: DeepSeek-flash
(NOT a graded arm — graded arms are opus and ds-pro), single-shot generation on
HumanEval+ (OriginFmt). Per task we sample n completions, grade them, and use the
flash pass-rate as the difficulty signal. We then freeze the 10 tasks in the
discriminating band (flash struggles but isn't at the floor), so opus can still
solve some and ds-pro fewer — the gradient the experiment needs.

    .venv/bin/python fvk_experiments/scripts/select_hard.py --n 5 [--limit 3]

Writes difficulty.json (every task's flash pass-rate) and hard10_selection.md
(the frozen pick + provenance) under fvk_experiments/.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import ssl
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

EXP_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EXP_ROOT))

from fvk_bench.agents.profile import load_ds_env  # noqa: E402
from fvk_bench.grade import grade_samples  # noqa: E402

DATA = EXP_ROOT / "vendor" / "evalplus_data" / "HumanEvalPlus-OriginFmt.jsonl.gz"
# Flaky polynomial-root task — excluded (gold sanity fails on it).
EXCLUDE = {"HumanEval/32"}
URL = "https://api.deepseek.com/chat/completions"
# This machine's network presents a corporate MITM cert chain that Python's
# default CA bundle doesn't trust (curl/claude reach DeepSeek fine via the system
# keychain, which DOES trust it). truststore makes urllib verify against the
# system trust store too — proper certificate verification, NOT disabled.
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass
SYSTEM = ("Complete the Python function. Output ONLY the complete function "
          "definition — all necessary imports, the original signature, the "
          "docstring, and your implementation — inside a single ```python code "
          "block. No explanation.")


def extract_code(text: str) -> str:
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    return (m.group(1) if m else text).strip()


def generate(prompt: str, key: str, model: str, timeout: int = 120) -> str:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "temperature": 0.6, "max_tokens": 1536,
    }).encode()
    req = urllib.request.Request(
        URL, data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return extract_code(d["choices"][0]["message"]["content"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5, help="samples per task")
    ap.add_argument("--model", default="deepseek-v4-flash")
    ap.add_argument("--limit", type=int, default=0, help="only first N tasks (smoke)")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--band", default="0.0,0.6",
                    help="flash pass-rate band (lo,hi] to pick the 10 hardest from")
    args = ap.parse_args()

    key = load_ds_env(EXP_ROOT / ".env.local")["FVK_DS_AUTH_TOKEN"]
    rows = {json.loads(l)["task_id"]: json.loads(l)
            for l in gzip.open(DATA, "rt")}
    tasks = [t for t in rows if t not in EXCLUDE]
    if args.limit:
        tasks = tasks[:args.limit]

    jobs = [(t, i) for t in tasks for i in range(args.n)]
    print(f"flash difficulty ruler: {len(tasks)} tasks x {args.n} = {len(jobs)} "
          f"generations, model={args.model}", flush=True)

    def one(tid: str):
        try:
            return tid, generate(rows[tid]["prompt"], key, args.model)
        except Exception as e:  # noqa: BLE001
            return tid, f"# generation error: {type(e).__name__}: {e}"

    samples, done = [], 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(one, t) for t, _ in jobs]
        for f in as_completed(futs):
            tid, code = f.result()
            samples.append({"task_id": tid, "solution": code})
            done += 1
            if done % 50 == 0:
                print(f"  {done}/{len(jobs)} generated", flush=True)

    print("grading…", flush=True)
    graded = grade_samples(samples, rows, timeout=20, n_workers=8, ks=(1,))
    pt = graded["per_task"]
    rate = {t: pt[t]["c"] / pt[t]["n"] for t in pt}

    (EXP_ROOT / "difficulty.json").write_text(json.dumps(
        {"model": args.model, "n": args.n,
         "pass_rate": {t: rate[t] for t in sorted(rate)},
         "raw": {t: {"c": pt[t]["c"], "n": pt[t]["n"]} for t in pt}}, indent=2))

    # distribution
    buckets = {"0.0": 0, "(0,0.2]": 0, "(0.2,0.4]": 0, "(0.4,0.6]": 0,
               "(0.6,0.8]": 0, "(0.8,1.0)": 0, "1.0": 0}
    for r in rate.values():
        if r == 0: buckets["0.0"] += 1
        elif r <= 0.2: buckets["(0,0.2]"] += 1
        elif r <= 0.4: buckets["(0.2,0.4]"] += 1
        elif r <= 0.6: buckets["(0.4,0.6]"] += 1
        elif r <= 0.8: buckets["(0.6,0.8]"] += 1
        elif r < 1.0: buckets["(0.8,1.0)"] += 1
        else: buckets["1.0"] += 1
    print("\nflash pass-rate distribution:")
    for k, v in buckets.items():
        print(f"  {k:>10}: {v}")

    lo, hi = (float(x) for x in args.band.split(","))
    band = [t for t in rate if lo <= rate[t] <= hi and rate[t] > 0]  # exclude floor
    band.sort(key=lambda t: (rate[t], t))  # hardest first
    pick = band[:10]
    print(f"\nband ({lo}, {hi}] excl. 0.0 floor: {len(band)} tasks; picking 10 hardest:")
    for t in pick:
        print(f"  {t}: flash pass-rate {rate[t]:.2f} ({pt[t]['c']}/{pt[t]['n']})")
    if len(pick) < 10:
        print(f"\n⚠️ only {len(pick)} in band — widen --band before freezing.")

    print("\n(if the distribution looks reasonable: freeze the pick into "
          "hard10_selection.md + the 6 configs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
