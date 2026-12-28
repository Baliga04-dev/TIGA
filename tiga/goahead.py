"""Small, reversible improvements that go ahead without asking, and are reported afterwards (the owner, 29 December 2026).

Interface:
  why_ask(proposal) -> "" when a research proposal may go ahead on its own, else the reason it waits for a yes
  take(store, proposal, issue) -> True when it went ahead: the issue is approved in Tiga's name and marked `auto`
  next_up(store) -> the id of the next one to build tonight, or None
  refuse(diff) -> why a finished change may not go ahead unasked, or "" (the Dev bot calls it before any of it is run)
  may_merge(diff) -> why a tested change still waits for the owner to merge it, or "" when Tiga merges it itself
  sandbox(work) -> the command prefix that runs the tests of such a change with no network and no owner files
  report(store) -> lines for the daily and research reports;  went_ahead(store) -> the list for the Settings page
  enabled(store) / set_enabled(store, on)

What may go ahead is a change to Tiga's own code that is small, sourced, and touches nothing about money, prices, contacting
people, sending or approving mail, the public site, sign-ins or deleting things. The words are only the first filter: the
proposal was written after reading web pages, so the real limits are on the change itself. It may touch only MAY_TOUCH,
and its tests run cut off from the network and the owner's files. The owner also wants these merged without being asked
(29 December 2026). Nobody reads such a change first, so `may_merge` is stricter still: only the pages and reports that show
things, no new calls that do things, no address of any kind, no test taken away. What it stops waits as a draft pull request.
"""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta, timezone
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

# ---- merged with nobody reading it. Left out on purpose: how shops are found, judged and chosen (places, sitecheck,
# sitefacts, leads, picks), because the owner's limits on who may be written to, and with what claims, live there.
MAY_MERGE = re.compile(
    r"tiga/(?:reports|briefing|when)\.py|tiga/tests/test_(?:reports|reminders_briefing|when)\.py|frontend/src/index\.css"
    r"|frontend/src/lib/(?:utils|report)(?:\.test)?\.ts|frontend/src/components/(?:ui|DayDial|DeskSummary|Prose|Rich)(?:\.test)?\.tsx"
    r"|frontend/src/pages/(?:Dashboard|Prospects|Reports|Usage|Agents)(?:\.test)?\.tsx|frontend/src/pages/(?:agents|reports)/\w+(?:\.test)?\.tsx")
_PY_IMPORT = re.compile(r"\s*(?:from (?:__future__|collections|dataclasses|datetime|typing|zoneinfo|reports|briefing|when) import [\w, ]+"
                        r"|import (?:re|math|itertools|functools|statistics|textwrap|unicodedata|pytest|reports|briefing|when))\s*")
_PY_DOES = re.compile(
    r"\._\w|__\w|\bopen\s*\(|\.read_\w+|\b(?:exec|eval|getattr|setattr|delattr|globals|locals|vars|compile|breakpoint|services|config|monkeypatch)\b"
    r"|\.(?:approve|confirm|take_back|send|record|set|update|delete|add|transition|settle|reword|erase|mark|close|claim|save|create|upsert"
    r"|draft|suppress|resume|open|change|start|end|tidy|readdress|run|audit)\w*\s*\(")
_TS_FROM = re.compile(r"(?:react|lucide-react|react-router-dom|vitest|@testing-library/[\w-]+|\.{1,2}/(?!.*services)[\w./-]+)")
_TS_DOES = re.compile(
    r"\bapi\b|\bservices/|\bimport\s*\(|\brequire\b|\b(?:post|request)\s*[(<]|\.click\s*\(|\.submit\s*\(|dispatchEvent|\bwindow\b|\bdocument\b"
    r"|globalThis|\bself\b|localStorage|sessionStorage|navigator|\blocation\b|constructor|\bFunction\b|\bImage\b|createElement|\bsrc(?:Set)?\s*="
    r"|\baction\s*=|ping\s*=|url\s*\(|@import|\\[ux0-9]")
_ADDRESS = re.compile(r"https?:|wss?:|data:|javascript:|['\"`(]\s*//|mailto:|\bwww\.", re.I)
_TEST = re.compile(r"\s*(?:async )?def test_|\s*(?:it|test|describe)(?:\.\w+)?\s*\(|.*\b(?:skip|xfail|todo|only)\b")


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


def report(store: Store, now: datetime | None = None) -> list[str]:
    """What is under way, and what was merged in the last week."""
    words = {"approved": "to be built", "in_progress": "being built", "pr_open": "built and tested, waiting for you to merge"}
    lines, since = [], (now or datetime.now(timezone.utc)) - timedelta(days=7)
    for i in went_ahead(store):
        at = datetime.fromisoformat(i["updated_at"])
        if i["status"] == "done" and at >= since:
            words["done"] = f"tested and merged on {at.day} {at:%B}, in use from the next time Tiga starts"
        if i["status"] in words and (i["status"] != "done" or at >= since):
            lines.append(f"#{i['id']} {i['title']}: {words[i['status']]}" + (f" {i['pr_url']}" if i["pr_url"] else ""))
    return lines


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


def _parts(diff: str):
    """(file, new lines, removed lines) for each file. Only what stands inside a hunk is code."""
    for part in re.split(r"^diff --git ", diff, flags=re.M)[1:]:
        lines = part.splitlines()
        start = next((n for n, line in enumerate(lines) if line.startswith("@@")), len(lines))
        yield lines[0].split(" b/", 1)[-1], [x[1:] for x in lines[start:] if x[:1] == "+"], [x[1:] for x in lines[start:] if x[:1] == "-"]


def may_merge(diff: str) -> str:
    """Stricter than `refuse`: nobody reads this change before it is part of Tiga. In doubt, it waits for the owner."""
    if why := refuse(diff):
        return why
    for name, added, removed in _parts(diff):
        if not MAY_MERGE.fullmatch(name):
            return f"it changes {name}, which you should see first"
        if name.endswith(".py"):
            bad = next((x for x in added if re.search(r"\bimport\b", x) and not _PY_IMPORT.fullmatch(x) or _PY_DOES.search(x)), "")
        else:
            froms = [m[2] for x in added for m in re.finditer(r"(\bfrom|\bimport)\s*['\"]([^'\"]*)", x)]
            bad = next((f for f in froms if not _TS_FROM.fullmatch(f)), "") or next((x for x in added if _TS_DOES.search(x)), "")
        bad = bad or next((x for x in added if _ADDRESS.search(x)), "")
        if bad:
            return f"it adds something that could do more than show things ({bad.strip()[:80]})"
        if any(_TEST.match(x) for x in removed) or any(re.search(r"\b(?:skip|xfail|todo|only)\b", x) for x in added if "test" in name):
            return "it takes a test away"
    return ""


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
    if (work / ".git").exists():   # git runs outside the sandbox afterwards, so nothing in it may point git elsewhere
        args += ["--ro-bind", str(work / ".git"), str(work / ".git")]
    for name, value in {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TIGA_TESTER_CHILD": "1"}.items():
        args += ["--setenv", name, value]
    return args
