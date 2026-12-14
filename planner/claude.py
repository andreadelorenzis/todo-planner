"""Claude Code in headless mode with the user's subscription: `claude -p` + CLAUDE_CODE_OAUTH_TOKEN, no API key.

No built-in tools and no MCP servers: the context is built by the app and passed in the prompt; the answer is
structured JSON (--json-schema). Raises ClaudeError if Claude does not answer (token, limits, timeout).
"""
import json
import os
import shutil
import subprocess

from . import config


class ClaudeError(Exception):
    pass


def available() -> str | None:
    """None if Claude can be called, otherwise why not."""
    if not config.CLAUDE_ENABLED:
        return "Claude is disabled (CLAUDE_ENABLED=0)"
    if not shutil.which(config.CLAUDE_BIN):
        return "Claude Code is not installed"
    return None


def ask(system: str, prompt: str, schema: dict, timeout: int | None = None) -> dict:
    """The structured answer, or ClaudeError."""
    why = available()
    if why:
        raise ClaudeError(why)
    cmd = [shutil.which(config.CLAUDE_BIN), "-p", "--output-format", "json", "--tools", "",
           "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "", "--system-prompt", system,
           "--json-schema", json.dumps(schema)]
    if config.CLAUDE_MODEL:
        cmd += ["--model", config.CLAUDE_MODEL]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    env.update(DISABLE_AUTOUPDATER="1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    work = config.DATA_DIR / "claude-work"
    work.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", env=env,
                           timeout=timeout or config.CLAUDE_TIMEOUT, cwd=str(work))
    except FileNotFoundError:
        raise ClaudeError("claude command not found")
    except subprocess.TimeoutExpired:
        raise ClaudeError("Claude did not answer in time")
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise ClaudeError(f"invalid answer (exit {r.returncode}): {(r.stderr or r.stdout)[:300]}")
    if out.get("is_error") or out.get("subtype") != "success":
        raise ClaudeError(f"Claude error: {str(out.get('result') or out.get('subtype'))[:300]}")
    data = out.get("structured_output")
    if not isinstance(data, dict):
        try:
            data = json.loads(out.get("result") or "")
        except ValueError:
            raise ClaudeError("Claude did not return the requested JSON")
    return data
