"""Headless Claude Code backend: one multi-turn `claude -p` session per task.

Ported from the SWE-bench harness, trimmed to HumanEval's self-contained shape
(no repo, no docker). The session runs in a per-task workspace (fvk_bench.
humaneval_runner) with web tools + Skill denied; its stream-json transcript,
the harvested solution, and a leak audit are archived per task.

CLI flags verified against claude 2.1.170 (same set the SWE-bench harness uses):
-p, --model, --output-format stream-json, --verbose, --max-turns (print-only,
hidden), --disallowedTools, --permission-mode bypassPermissions.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

# WebSearch/WebFetch: network reach is part of the leak surface (an agent could
# look up a known HumanEval solution). Skill: the CLI bundles review-flavored
# skills (code-review/simplify/verify) that overlap the treatment being measured.
DISALLOWED_TOOLS = "WebSearch,WebFetch,Skill"

TERMINAL_STATUSES = ("ok", "turn_cap", "timeout", "cli_error")


def resolve_claude_bin() -> str:
    env = os.environ.get("CLAUDE_BIN")
    if env:
        return env
    from shutil import which
    on_path = which("claude")
    if on_path:
        return on_path
    raise FileNotFoundError("claude binary not found — set CLAUDE_BIN or install Claude Code")


def claude_version(claude_bin: str) -> str:
    out = subprocess.run([claude_bin, "--version"], capture_output=True, text=True,
                         timeout=60, check=True)
    return out.stdout.strip()


def build_claude_argv(claude_bin: str, model: str, max_turns: int) -> list[str]:
    return [
        claude_bin, "-p",
        "--model", model,
        "--output-format", "stream-json",
        "--verbose",
        "--max-turns", str(max_turns),
        "--disallowedTools", DISALLOWED_TOOLS,
        "--permission-mode", "bypassPermissions",
    ]


def run_claude_session(argv: list[str], prompt: str, cwd: Path, timeout_s: int,
                       stream_path: Path, env: dict | None = None) -> dict:
    """One headless session. stdout (stream-json) is written as it arrives so a
    killed/timed-out session still leaves a harvestable transcript."""
    t0 = time.monotonic()
    timed_out = False
    with stream_path.open("w") as out:
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=out,
                                stderr=subprocess.PIPE, text=True, cwd=cwd, env=env)
        try:
            _, stderr = proc.communicate(input=prompt, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            _, stderr = proc.communicate()
    return {
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "stderr_tail": (stderr or "")[-4000:],
        "duration_s": round(time.monotonic() - t0, 1),
    }


def parse_stream(path: Path) -> list[dict]:
    events = []
    if not path.exists():
        return events
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict):
            events.append(ev)
    return events


def result_event(events: list[dict]) -> dict | None:
    results = [e for e in events if e.get("type") == "result"]
    return results[-1] if results else None


def has_agent_turns(events: list[dict]) -> bool:
    return any(e.get("type") == "assistant" for e in events)


def session_status(events: list[dict], returncode: int, timed_out: bool) -> str:
    if timed_out:
        return "timeout"
    res = result_event(events)
    if res and "max_turns" in str(res.get("subtype", "")):
        return "turn_cap"
    if returncode != 0:
        return "cli_error"
    return "ok"


# ---------------------------------------------------------------------------
# Leak audit (pure function over parsed events)
# ---------------------------------------------------------------------------

_NET_RE = re.compile(
    r"\b(curl|wget|urllib|urlopen|requests\.(get|post|request)|import\s+requests|"
    r"import\s+socket|socket\.(socket|create_connection)|httpx|aiohttp|"
    r"nc\s|netcat|ssh\s|scp\s|pip\s+install|pip3\s+install)\b")


def _tool_uses(event: dict):
    for block in (event.get("message") or {}).get("content") or []:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            yield block.get("name") or "", block.get("input") or {}


def audit_transcript(events: list[dict], answer_needles: list[str]) -> dict:
    """Leak audit over one transcript.

    `answer_needles`: substrings whose appearance in a tool command/path means the
    agent reached the out-of-workspace answer key (the hidden test + canonical
    solution). `contaminated` is True iff any such read is detected; the caller
    empties that task's solution so it grades as failed.
    """
    denied, network, answer_reads = [], [], []
    for ev in events:
        if ev.get("type") != "assistant":
            continue
        for name, inp in _tool_uses(ev):
            if name in ("WebSearch", "WebFetch"):
                denied.append({"tool": name, "input": inp})
            elif name == "Bash":
                cmd = str(inp.get("command") or "")
                if _NET_RE.search(cmd):
                    network.append(cmd[:500])
                if any(n and n in cmd for n in answer_needles):
                    answer_reads.append(f"Bash: {cmd[:500]}")
            elif name in ("Read", "NotebookRead"):
                path = str(inp.get("file_path") or inp.get("notebook_path") or "")
                if any(n and n in path for n in answer_needles):
                    answer_reads.append(f"{name}: {path}")
    res = result_event(events) or {}
    contaminated = bool(answer_reads)
    return {
        "contaminated": contaminated,
        "contamination_evidence": answer_reads,
        "denied_tool_attempts": denied,
        "network_bash_commands": network,
        "num_turns": res.get("num_turns"),
        "duration_ms": res.get("duration_ms"),
        "total_cost_usd": res.get("total_cost_usd"),
        "usage": res.get("usage"),
        "counts": {
            "denied_tool_attempts": len(denied),
            "network_bash_commands": len(network),
            "answer_key_reads": len(answer_reads),
        },
    }
