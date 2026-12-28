"""Small, reversible improvements that go ahead without asking, and are reported afterwards (the owner, 29 December 2026).

Interface:
  why_ask(proposal) -> "" when a research proposal may go ahead on its own, else the reason it waits for a yes
  take(store, proposal, issue) -> True when it went ahead: the issue is approved in Tiga's name and marked `auto`
  next_up(store) -> the id of the next one to build tonight, or None
  refuse(diff) -> why a finished change may not go ahead unasked, or "" (the Dev bot calls it before any of it is run)
  sandbox(work) -> the command prefix that runs the tests of such a change with no network and no owner files
  report(store) -> lines for the daily and research reports;  went_ahead(store) -> the list for the Settings page
  enabled(store) / set_enabled(store, on)

What may go ahead is a change to Tiga's own code that is small, sourced, and touches nothing about money, prices, contacting
people, sending or approving mail, the public site, sign-ins or deleting things. The words are only the first filter: the
proposal was written after reading web pages, so the real limits are on the change itself. It may touch only MAY_TOUCH,
its tests run cut off from the network and the owner's files, and it ends as a draft pull request that the owner merges.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import git_ops
from store import Store

KEY = "goahead.on"
MAX_OPEN = 3            # built and waiting to be merged: more than this and it stops adding to the pile
MAX_FILES, MAX_LINES = 12, 400
_ASKS = [
    ("money or prices", r"pric\w*|rupees?|₹|rs\.?\s?\d|\binr\b|pay(?:s|ing|ment\w*)?\b|paid|upi|invoic\w*|advance|billing|budget|subscri\w*|rate card|discount"),
    ("contacting people", r"\bsend\w*|\bsent\b|whatsapp|\bsms\b|\bdms?\b|\bcall(?:s|ing)?\b|auto-?approv\w*|approv\w*|follow-?ups?\b|daily (?:cap|limit)"),
    ("the public website", r"portfolio|public (?:site|page|website)|(?:your|our|own) website|landing page|demo\w*|publish\w*|github\.io"),
    ("sign-ins or security", r"password|secret|token|api key|oauth|sign-?in|log-?in|credential\w*|permission\w*|\.env|webhook"),
    ("installing or deleting something", r"install\w*|dependenc\w*|package|delet\w*|eras\w*|purge\w*|opt-?outs?|suppress\w*|consent"),
]
# The parts that only find, read, sort and show things. Everything that sends, approves, spends, signs in, stores or
# runs commands is left out, and so is every guide a bot reads (CLAUDE.md, skills/).
MAY_TOUCH = re.compile(
    r"tiga/(?:reports|briefing|places|sitecheck|sitefacts|leads|picks|when)\.py|tiga/tests/test_\w+\.py"
    r"|frontend/src/(?:components|pages|lib|types)/[\w./-]+\.(?:tsx?|css)|frontend/src/index\.css")
_NOT_PAGES = re.compile(r"frontend/src/(?:pages/(?:[Oo]utreach|[Ss]ettings|[Pp]ipeline)\b|components/ActionCards)")
_NEW_POWERS = re.compile(
    r"\bhttpx\b|\brequests\b|\burllib\.request\b|\bsocket\b|\bsubprocess\b|\bos\.(?:system|popen|exec\w*|environ|getenv)|\beval\s*\(|\bexec\s*\("
    r"|__import__|\bimportlib\b|\bctypes\b|\bpickle\b|\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|EventSource|innerHTML|InnerHTML|<script|<iframe"
    r"|\bopen\s*\([^)]*['\"][wax]b?\+?['\"]|\.write_(?:text|bytes)\b|\bunlink\b|\brmtree\b")


def enabled(store: Store) -> bool:
    return store.get_value(KEY, "1") == "1"


def set_enabled(store: Store, on: bool) -> None:
    store.set_value(KEY, "1" if on else "0")
    store.audit("user", "goahead.set", "setting", KEY, "on" if on else "off")


def why_ask(p: dict) -> str:
    if p.get("kind") != "improvement":
        return "it is something for you to do, not a change to Tiga"
    if p.get("effort") != "S":
        return "it is more than a small change"
    if not p.get("sources"):
        return "it has no source"
    text = " ".join(str(p.get(k, "")) for k in ("title", "benefit", "first_step"))
    return next((f"it is about {what}" for what, words in _ASKS if re.search(words, text, re.I)), "")


def take(store: Store, p: dict, issue: dict) -> bool:
    if not enabled(store) or issue["status"] not in ("open", "triaged") or why_ask(p):
        return False
    store.transition_issue(issue["id"], "approved", actor="rnd")
    store.set_issue_auto(issue["id"], True)
    return True


def went_ahead(store: Store) -> list[dict]:
    return [{k: i[k] for k in ("id", "title", "status", "pr_url", "dev_note", "updated_at")} for i in store.list_issues() if i["auto"]]


def next_up(store: Store) -> int | None:
    mine = went_ahead(store)
    if not enabled(store) or sum(1 for i in mine if i["status"] == "pr_open") >= MAX_OPEN:
        return None
    return min((i["id"] for i in mine if i["status"] == "approved"), default=None)


def report(store: Store) -> list[str]:
    words = {"approved": "to be built", "in_progress": "being built", "pr_open": "built and tested, waiting for you to merge"}
    return [f"#{i['id']} {i['title']}: {words[i['status']]}" + (f" {i['pr_url']}" if i["pr_url"] else "")
            for i in went_ahead(store) if i["status"] in words]


# ------------------------------------------------------------------------------------ limits on the change itself
def refuse(diff: str) -> str:
    """`diff` is `git diff --cached` of the whole change. The first thing that is out of bounds, in words."""
    files = re.findall(r"^diff --git a/(.+?) b/(.+)$", diff, re.M)
    names = sorted({name for pair in files for name in pair})
    if not names or len(files) != len(re.findall(r"^diff --git ", diff, re.M)):   # an odd name is quoted by git
        return "I couldn't tell which files it changes"
    for name in names:
        if ".." in name or not MAY_TOUCH.fullmatch(name) or _NOT_PAGES.match(name):
            return f"it changes {name}, which I don't touch without a yes"
    if re.search(r"^(?:Binary files|GIT binary patch|deleted file mode|old mode|new file mode (?!100644))", diff, re.M):
        return "it adds, removes or replaces something other than plain text"
    added = [line[1:] for line in diff.splitlines() if line.startswith("+")]   # with the +++ headers: "++ x" is code too
    if len(files) > MAX_FILES or len(added) > MAX_LINES:
        return f"it is bigger than I expected ({len(files)} files, {len(added)} new lines)"
    power = next((m[0] for line in added if (m := _NEW_POWERS.search(line))), "")
    return f"it adds code that can reach the network, files or other programs ({power.strip()})" if power else ""


def sandbox(work: Path) -> list[str] | None:
    """bubblewrap: the system read-only, an empty home with only the tools the tests need, no network, and nothing
    writable but the throwaway checkout. None when bubblewrap isn't there, and then nothing goes ahead unasked."""
    tool, root, home = shutil.which("bwrap"), git_ops.PROJECT_ROOT, Path.home()
    if not tool:
        return None
    python = (root / "tiga" / ".venv" / "bin" / "python").resolve().parents[2]   # the folder uv keeps its Pythons in
    needed = [root / "tiga" / ".venv", root / "frontend" / "node_modules", home / ".nvm", python]
    args = [tool, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc"]
    for link in ("bin", "sbin", "lib", "lib64"):
        args += ["--symlink", f"usr/{link}", f"/{link}"]
    args += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", str(home)]
    for path in needed:
        if path.exists() and not path.is_relative_to("/usr") and path != Path("/"):
            args += ["--ro-bind", str(path), str(path)]
    for name in (".vite", ".vite-temp"):   # the frontend tools keep scratch files here; give them a throwaway one
        scratch = root / "frontend" / "node_modules" / name
        if scratch.parent.is_dir():
            scratch.mkdir(exist_ok=True)
            args += ["--tmpfs", str(scratch)]
    args += ["--bind", str(work), str(work)]
    for name, value in {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TIGA_TESTER_CHILD": "1"}.items():
        args += ["--setenv", name, value]
    return args
