"""A sealed HOME + sealed process env for headless Claude Code sessions.

Two isolation goals, neither of which touches the user's real machine state:

  1. CONFIG ISOLATION. `claude -p` auto-discovers ancestor CLAUDE.md, user-global
     memory, and installed plugins/MCP (incl. a real browser) — all confounds. We
     run under a HOME that contains ONLY minimal settings, so none of that is
     visible. The user's real ~/.claude is never modified.

  2. ENV ISOLATION. The session's process env is scrubbed of inherited CLAUDE_*/
     ANTHROPIC_*/DEEPSEEK_* vars (so a nesting parent session or a stray global
     export can't leak in or pin a model), then exactly what THIS arm needs is
     injected:
       - anthropic arm: CLAUDE_CODE_OAUTH_TOKEN — a long-lived token from
                        `claude setup-token` (the user writes it to ~/.claude/
                        oauth-token). Token auth, so claude NEVER reads/writes the
                        macOS keychain (the 'cannot store' prompt that bit the
                        earlier .credentials.json file-copy approach).
       - deepseek arm:  ANTHROPIC_BASE_URL + ANTHROPIC_AUTH_TOKEN pointing at the
                        DeepSeek Anthropic-compatible endpoint, read from the
                        experiment-local .env.local (NEVER a global shell export).

The sealed home holds NO OAuth credential file by design — no credential means no
keychain path. It is reusable (built once, refreshed per run) and lives OUTSIDE
the repo so it is never itself a discoverable ancestor.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

REAL_CLAUDE_DIR = Path.home() / ".claude"
# Long-lived OAuth token from `claude setup-token` (user writes it here). The
# anthropic arm injects it as CLAUDE_CODE_OAUTH_TOKEN — no keychain, no refresh.
OAUTH_TOKEN_FILE = REAL_CLAUDE_DIR / "oauth-token"

SEALED_SETTINGS: dict = {"includeCoAuthoredBy": False}

# Inherited env vars that must NOT leak into a session: a parent Claude Code
# process (we may be launched from inside one) exports CLAUDE_CODE_*, and any
# global ANTHROPIC_*/DEEPSEEK_* would pin auth/model/base-url out from under the
# per-arm injection. Scrubbed by prefix; the arm re-adds only what it needs.
_SCRUB_PREFIXES = ("CLAUDE_", "ANTHROPIC_", "DEEPSEEK_")


def sealed_home_root() -> Path:
    env = os.environ.get("FVK_AGENT_HOME")
    return Path(env) if env else Path.home() / ".cache" / "fvk-agent-home"


def ensure_sealed_home() -> Path:
    """Build/refresh a sealed HOME and return its path.

    BOTH arms authenticate via an env-injected token, so the sealed home holds NO
    OAuth credential file — deliberate: with no credential, claude never touches
    the macOS keychain.

    Layout (and NOTHING else under .claude):
        <home>/.claude/settings.json   minimal settings
    """
    home = sealed_home_root()
    claude = home / ".claude"
    claude.mkdir(parents=True, exist_ok=True)
    (claude / "settings.json").write_text(json.dumps(SEALED_SETTINGS, indent=2) + "\n")

    # Never accumulate leak surfaces, stale session state, or an OAuth credential
    # (which would re-open the keychain path).
    for leak in ("CLAUDE.md", "projects", "memory", "plugins", "commands",
                 "agents", "mcp.json", ".mcp.json", ".claude.json", "sessions",
                 "backups", "mcp-needs-auth-cache.json", ".last-cleanup", "todos",
                 "statsig", "shell-snapshots", ".oauth_refresh.lock",
                 ".storage-write.lock", "session-env", ".credentials.json"):
        p = claude / leak
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            p.unlink()
    top_state = home / ".claude.json"
    if top_state.exists():
        top_state.unlink()
    return home


def load_oauth_token(path: Path = OAUTH_TOKEN_FILE) -> str:
    """The long-lived token from `claude setup-token` (anthropic arm auth)."""
    if not path.is_file():
        raise FileNotFoundError(
            f"anthropic arm needs a setup-token at {path} — run `claude setup-token` "
            "and write the printed token there")
    tok = path.read_text().strip()
    if not tok:
        raise ValueError(f"{path} is empty")
    return tok


def load_ds_env(env_file: Path) -> dict[str, str]:
    """Parse the experiment-local .env.local (KEY=VALUE lines, # comments).

    Returns the FVK_DS_* values the deepseek arm needs. Raises a clear error if
    the file or the required keys are missing — a silent fallback would quietly
    run the 'deepseek' arm on the wrong backend.
    """
    if not env_file.is_file():
        raise FileNotFoundError(
            f"deepseek arm needs {env_file} — copy .env.local.example and fill "
            "FVK_DS_BASE_URL / FVK_DS_AUTH_TOKEN / FVK_DS_MODEL")
    vals: dict[str, str] = {}
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    missing = [k for k in ("FVK_DS_BASE_URL", "FVK_DS_AUTH_TOKEN")
               if not vals.get(k)]
    if missing:
        raise ValueError(f"{env_file} missing required keys: {missing}")
    return vals


def sealed_env(home: Path, *, provider: str = "anthropic",
               ds: dict[str, str] | None = None,
               oauth_token: str | None = None,
               base_env: dict | None = None) -> dict:
    """Process env for a sealed session.

    HOME/CLAUDE_CONFIG_DIR -> sealed home; CLAUDE_*/ANTHROPIC_*/DEEPSEEK_* scrubbed
    from the inherited env; PATH and the rest preserved. Then the arm's token is
    injected (process-local, ephemeral): anthropic -> CLAUDE_CODE_OAUTH_TOKEN;
    deepseek -> ANTHROPIC_BASE_URL + ANTHROPIC_AUTH_TOKEN.
    """
    src = base_env if base_env is not None else os.environ
    env = {k: v for k, v in src.items()
           if not any(k.startswith(p) for p in _SCRUB_PREFIXES)}
    env["HOME"] = str(home)
    env["CLAUDE_CONFIG_DIR"] = str(home / ".claude")

    if provider == "deepseek":
        if not ds:
            raise ValueError("deepseek provider requires ds env (load_ds_env)")
        env["ANTHROPIC_BASE_URL"] = ds["FVK_DS_BASE_URL"]
        env["ANTHROPIC_AUTH_TOKEN"] = ds["FVK_DS_AUTH_TOKEN"]
    elif provider == "anthropic":
        if not oauth_token:
            raise ValueError("anthropic provider requires oauth_token (load_oauth_token)")
        env["CLAUDE_CODE_OAUTH_TOKEN"] = oauth_token
    else:
        raise ValueError(f"unknown provider {provider!r}")
    return env
