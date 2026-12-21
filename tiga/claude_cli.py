"""Use the owner's Claude subscription as Tiga's AI by running the official `claude` CLI headless.

Interface: `complete(system, user) -> str` (raises RuntimeError on any failure) and `available()`.
Billing safety: the API-key variables are removed from the child's environment and `--bare` is never
used, because either would switch the call to paid API billing. All of Claude's own tools are turned
off (`--tools ""`): Tiga executes its own tools, so the model can only answer. The one exception is
`tools="Read"` with `workdir`: Claude may then read files in that one folder (a screenshot Tiga just took).
Three dedicated sessions have their own, fixed tool sets: `code` (the Dev bot: file tools in one worktree),
`research` (the R&D bot: WebSearch and WebFetch only, in an empty folder) and `connector` (exactly one claude.ai
connector tool, such as Gmail's send_message, for gmail_connector.py).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from typing import Callable

_BILLING_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
_WORKDIR = tempfile.mkdtemp(prefix="tiga-claude-")  # an empty folder: no project files or CLAUDE.md to pick up


def available() -> bool:
    return shutil.which("claude") is not None


def complete(system: str, user: str, *, model: str = "sonnet", timeout: int = 120,
             run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> str:
    return _run_cli(system, user, model=model, timeout=timeout, run=run)["text"]


def complete_meta(system: str, user: str, *, model: str = "sonnet", timeout: int = 120,
                  run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                  tools: str = "", workdir: str | None = None) -> dict:
    """Like `complete`, plus what the call used: tokens in/out, the CLI's cost estimate and duration."""
    return _run_cli(system, user, model=model, timeout=timeout, run=run, tools=tools, workdir=workdir)


def code(prompt: str, workdir: str, *, system: str, model: str = "sonnet", max_turns: int = 60, timeout: int = 1500,
         run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict:
    """An unattended Claude Code session for the Dev bot: file tools only (no shell, no web), edits accepted only
    inside `workdir` (a throwaway worktree), the project's CLAUDE.md as its guide, a turn and time limit."""
    import config

    env = {k: v for k, v in os.environ.items() if k not in _BILLING_VARS}
    args = ["claude", "-p", "--output-format", "json", "--model", model, "--tools", "Read,Edit,Write,Glob,Grep",
            "--permission-mode", "acceptEdits", "--max-turns", str(config.DEV_MAX_TURNS if max_turns == 60 else max_turns),
            "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--append-system-prompt", system]
    try:
        proc = run(args, input=prompt, capture_output=True, text=True, timeout=timeout, env=env, cwd=workdir)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Claude Code ran past {timeout // 60} minutes and was stopped") from exc
    except OSError as exc:
        raise RuntimeError(f"Could not run the claude CLI: {exc}") from exc
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"claude exited with {proc.returncode}: {(proc.stderr or '').strip()[-200:]}") from exc
    return {"text": str(data.get("result", "")), "cost_usd": float(data.get("total_cost_usd") or 0),
            "turns": int(data.get("num_turns") or 0), "error": bool(data.get("is_error"))}


def _run_cli(system: str, user: str, *, model: str = "sonnet", timeout: int = 120,
             run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
             tools: str = "", workdir: str | None = None) -> dict:
    if tools not in ("", "Read") or (tools and not workdir):
        raise ValueError("Claude may only be given Read, and only inside one folder")
    args = ["claude", "-p", "--output-format", "json", "--model", model, "--tools", tools,
            "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt", system]
    return _call(args, user, model=model, timeout=timeout, run=run, cwd=workdir if tools else _WORKDIR)


def research(system: str, prompt: str, *, model: str = "sonnet", max_turns: int = 30, timeout: int = 900,
             run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict:
    """A web-research session for the R&D bot: WebSearch and WebFetch only (no files, no shell, no MCP servers),
    in a fresh empty folder, with a turn and time limit. Returns the same shape as `complete_meta`."""
    folder = tempfile.mkdtemp(prefix="tiga-research-")
    args = ["claude", "-p", "--output-format", "json", "--model", model, "--tools", "WebSearch,WebFetch",
            "--allowedTools", "WebSearch,WebFetch", "--max-turns", str(max_turns),
            "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--append-system-prompt", system]
    try:
        return _call(args, prompt, model=model, timeout=timeout, run=run, cwd=folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _call(args: list[str], stdin: str, *, model: str, timeout: int,
          run: Callable[..., subprocess.CompletedProcess], cwd: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in _BILLING_VARS}
    try:
        proc = run(args, input=stdin, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Claude timed out after {timeout}s") from exc
    except OSError as exc:
        raise RuntimeError(f"Could not run the claude CLI: {exc}") from exc
    if proc.returncode != 0 and not proc.stdout:
        raise RuntimeError(f"claude exited with {proc.returncode}: {(proc.stderr or '').strip()[-200:]}")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("claude returned something that is not JSON") from exc
    if data.get("is_error"):
        raise RuntimeError(f"Claude refused or failed: {str(data.get('result', ''))[:200]}")
    usage = data.get("usage") or {}
    return {
        "text": str(data.get("result", "")),
        "input_tokens": sum(int(usage.get(k) or 0) for k in
                            ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "cost_usd": float(data.get("total_cost_usd") or 0),
        "duration_ms": int(data.get("duration_ms") or 0),
        "model": model,
    }


# Everything a connector session must not touch. Connector tools load only without `--tools` (that flag hides them
# too), so built-ins are denied by name, and `dontAsk` refuses anything not pre-approved.
_CONNECTOR_DENY = ("Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,NotebookEdit,Task,Agent,Skill,"
                   "mcp__claude_ai_vidIQ,mcp__claude_ai_Claude_Docs")


def connector(system: str, prompt: str, tool: str, *, model: str = "sonnet", max_turns: int = 6, timeout: int = 240,
              run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict:
    """A session that may call one claude.ai connector tool and nothing else: no built-in tools, no other connector,
    no settings or plugins loaded, in an empty folder. Returns the stream's events (so the caller can read the
    tool's own input and result, not the model's words), the final text, whether it timed out, and usage."""
    if not tool.startswith("mcp__claude_ai_"):
        raise ValueError("a connector session may only be given one claude.ai connector tool")
    env = {k: v for k, v in os.environ.items() if k not in _BILLING_VARS}
    env["ENABLE_TOOL_SEARCH"] = "false"   # load the connector's tools up front; ToolSearch would be refused
    env["MCP_CONNECTION_NONBLOCKING"] = "false"   # wait for the connectors: a session that starts first has no Gmail tool
    args = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model,
            "--allowedTools", tool, "--disallowedTools", _CONNECTOR_DENY, "--permission-mode", "dontAsk",
            "--max-turns", str(max_turns), "--setting-sources", "", "--no-session-persistence", "--system-prompt", system]
    folder = tempfile.mkdtemp(prefix="tiga-connector-")
    timed_out = False
    try:
        proc = run(args, input=prompt, capture_output=True, text=True, timeout=timeout, env=env, cwd=folder)
        out, err = proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:   # keep what it printed: it may show a tool call that did happen
        timed_out = True
        out = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = ""
    except OSError as exc:
        raise RuntimeError(f"Could not run the claude CLI: {exc}") from exc
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    events = []
    for line in out.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    if not events and not timed_out:
        raise RuntimeError(f"claude printed nothing: {err.strip()[-200:]}")
    usage = final.get("usage") or {}
    return {
        "events": events, "timed_out": timed_out, "text": str(final.get("result", "")),
        "input_tokens": sum(int(usage.get(k) or 0) for k in
                            ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "cost_usd": float(final.get("total_cost_usd") or 0), "duration_ms": int(final.get("duration_ms") or 0),
        "model": model,
    }
