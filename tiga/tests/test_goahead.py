import subprocess
from datetime import date
from pathlib import Path

import pytest

import devbot
import goahead
import rnd
import services

SMALL = {"title": "Show the neighbourhood on each prospect card", "kind": "improvement", "why": "Seen in three CRMs",
         "benefit": "You see at a glance where a shop is", "effort": "S", "first_step": "Add the area under the name",
         "sources": ["https://a.example/x"]}


@pytest.fixture
def store():
    return services.get_store()


@pytest.mark.parametrize("change, reason", [
    ({}, ""),
    ({"kind": "idea"}, "for you to do"),
    ({"effort": "M"}, "more than a small change"),
    ({"sources": []}, "no source"),
    ({"title": "Raise the price of the basic site"}, "money or prices"),
    ({"first_step": "Send a second reminder to quiet shops"}, "contacting people"),
    ({"benefit": "Mails would approve themselves"}, "contacting people"),
    ({"title": "Add a review section to your public site"}, "public website"),
    ({"first_step": "Store the login token in the browser"}, "sign-ins or security"),
    ({"first_step": "Install a charting package"}, "installing or deleting"),
])
def test_only_small_changes_to_tiga_itself_go_ahead(change, reason):
    got = goahead.why_ask({**SMALL, **change})
    assert (reason in got) if reason else got == ""


def diff(name="tiga/reports.py", added="x = 1", header="index 1..2 100644"):
    return f"diff --git a/{name} b/{name}\n{header}\n--- a/{name}\n+++ b/{name}\n@@ -1 +1,2 @@\n y = 2\n+{added}\n"


@pytest.mark.parametrize("name", ["tiga/reports.py", "tiga/tests/test_reports.py", "frontend/src/pages/Prospects.tsx",
                                  "frontend/src/components/DayDial.tsx"])
def test_the_parts_it_may_touch(name):
    assert goahead.refuse(diff(name)) == ""


@pytest.mark.parametrize("name", [
    "tiga/mailer.py", "tiga/gmail_connector.py", "tiga/goahead.py", "tiga/devbot.py", "tiga/store.py", "tiga/marketing.py", "tiga/billing.py",
    "tiga/.env.example", "tiga/tests/conftest.py", "tiga/skills/rnd/SKILL.md", "CLAUDE.md", "portfolio/index.html", "start_dev.sh",
    "frontend/package.json", "frontend/src/services/api.ts", "frontend/src/pages/Outreach.tsx", "frontend/src/pages/outreach/DraftRow.tsx",
    "frontend/src/pages/settings/RateCard.tsx", "frontend/src/components/ActionCards.tsx", "tiga/tests/test_x.py/../../mailer.py", "tiga/new_module.py"])
def test_the_parts_it_may_not(name):
    assert "without a yes" in goahead.refuse(diff(name))


@pytest.mark.parametrize("line", [
    "import httpx", "    subprocess.run(['x'])", "os.system('x')", "os.environ['GMAIL']", "eval(text)", "__import__('os')",
    "await fetch('https://x.example')", "new WebSocket(u)", "el.innerHTML = text", "open('a.txt', 'w').write(x)", "Path('x').write_text(y)",
    "++ x; fetch(u)"])
def test_new_reach_is_refused(line):
    assert "can reach the network" in goahead.refuse(diff(added=line))


def test_odd_diffs_are_refused():
    assert goahead.refuse("") and goahead.refuse('diff --git "a/tiga/m\\303\\251.py" "b/tiga/m\\303\\251.py"\n' + diff())
    assert "plain text" in goahead.refuse(diff(header="old mode 100644\nnew mode 100755"))
    assert "plain text" in goahead.refuse(diff(header="new file mode 120000"))
    assert goahead.refuse(diff("tiga/tests/test_new.py", header="new file mode 100644")) == ""
    assert "bigger" in goahead.refuse(diff(added="\n+".join(["x = 1"] * 500)))


def test_a_research_run_lets_the_small_one_go_ahead_and_asks_about_the_rest(store):
    import json

    card = {"sent_week": 1, "replies": 0, "interested": 0, "awaiting_approval": 0, "bounced": 0, "unsubscribed": 0, "followups_sent": 0,
            "sent_today": 0, "daily_cap": 5, "declined": 0, "pipeline": {"sent": 1}}
    asks = {**SMALL, "title": "Offer a discount on care plans", "kind": "idea"}
    go = lambda day: rnd.run(store, context={"card": card}, guide="", research=lambda s, p: json.dumps({"proposals": [SMALL, asks]}),   # noqa: E731
                             send=lambda *a: {"ok": True}, to="", today=date(2026, 12, day), manual=True)
    assert go(29)["ok"]
    rows = {i["title"]: i for i in store.list_issues()}
    assert rows[SMALL["title"]]["status"] == "approved" and rows[SMALL["title"]]["auto"]
    assert rows[asks["title"]]["status"] == "open" and not rows[asks["title"]]["auto"]
    assert goahead.next_up(store) == rows[SMALL["title"]]["id"]
    assert goahead.report(store) == [f"#{rows[SMALL['title']]['id']} {SMALL['title']}: to be built"]
    assert "going ahead without asking" in store.list_reports("research")[0]["body"]


def test_switched_off_everything_asks_and_nothing_is_built(client, store):
    assert client.get("/api/goahead").json()["on"] is True
    issue = store.open_issue("improvement", "A", dedupe_key="a", source="rnd")
    assert goahead.take(store, SMALL, issue)
    assert client.post("/api/goahead", json={"on": False}).json()["on"] is False
    assert goahead.next_up(store) is None
    assert not goahead.take(store, SMALL, store.open_issue("improvement", "B", dedupe_key="b", source="rnd"))
    assert store.get_issue(2)["status"] == "open"


def test_a_rejected_suggestion_stays_rejected(store):
    issue = store.open_issue("improvement", "A", dedupe_key="a", source="rnd")
    store.transition_issue(issue["id"], "rejected", actor="user")
    assert not goahead.take(store, SMALL, store.open_issue("improvement", "A", dedupe_key="a", source="rnd"))


def test_it_stops_adding_when_three_wait_to_be_merged(store):
    for n in range(4):
        issue = store.open_issue("improvement", f"T{n}", dedupe_key=str(n), source="rnd")
        goahead.take(store, SMALL, issue)
        if n < 3:
            store.transition_issue(issue["id"], "in_progress", actor="dev")
            store.transition_issue(issue["id"], "pr_open", actor="dev")
    assert goahead.next_up(store) is None


@pytest.mark.skipif(goahead.sandbox(Path("/tmp")) is None, reason="bubblewrap is not installed here")
def test_the_sandbox_has_no_network_no_owner_files_and_one_writable_place(tmp_path):
    work = Path.home() / ".cache" / f"tiga-sandbox-test-{tmp_path.name}"
    work.mkdir(parents=True)
    try:
        probe = ("import os, pathlib, socket\nhome = pathlib.Path.home()\n"
                 "print(sorted(p.name for p in home.iterdir() if p.name in ('.ssh', '.claude', '.config', '.gitconfig')))\n"
                 "print('GITHUB_TOKEN' in os.environ, os.path.exists('/mnt/c'))\n"
                 "try:\n    socket.create_connection(('1.1.1.1', 53), 2); print('net')\nexcept OSError: print('no net')\n"
                 "pathlib.Path('here').write_text('ok')\n")
        out = subprocess.run([*goahead.sandbox(work), "--chdir", str(work), "/usr/bin/python3", "-c", probe], capture_output=True, text=True,
                             env={"GITHUB_TOKEN": "x"})
        if out.returncode and "ermi" in out.stderr:
            pytest.skip("this machine doesn't allow sandboxes inside sandboxes")
        assert out.stdout.split("\n")[:3] == ["[]", "False False", "no net"], out.stderr
        assert (work / "here").read_text() == "ok"
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)


async def test_without_bubblewrap_the_tests_of_an_unasked_change_do_not_run(monkeypatch, tmp_path):
    monkeypatch.setattr(goahead.shutil, "which", lambda name: None)
    out = await devbot.project_tests(str(tmp_path), False, True)
    assert out["ok"] is False and "bubblewrap" in out["detail"]


def test_the_dev_bots_desk_says_when_it_takes_the_next_small_one(store, monkeypatch):
    import config
    import floor

    monkeypatch.setattr(config, "GITHUB_REPOSITORY", "owner/project")
    monkeypatch.setattr(config, "GITHUB_TOKEN", "token-for-tests")
    assert "small one that needs no yes" in floor._dev(store)["next"]
    goahead.take(store, SMALL, store.open_issue("improvement", "A", dedupe_key="a", source="rnd"))
    assert floor._dev(store)["next"] == "Takes the next one with the daily run"
    goahead.set_enabled(store, False)
    assert floor._dev(store)["next"] == "Starts when you press build on the Crew page"


@pytest.mark.parametrize("name, line", [
    ("tiga/reports.py", "    lines.append(f'Quiet shops: {n}')"), ("tiga/reports.py", "from datetime import date, timedelta"),
    ("tiga/tests/test_reports.py", "    assert 'Quiet shops: 3' in build()['body']"), ("frontend/src/index.css", ".quiet { color: var(--ink-3); }"),
    ("frontend/src/pages/Prospects.tsx", "import { useState } from 'react';"), ("frontend/src/pages/Prospects.tsx", "import { cn } from '../lib/utils';"),
    ("frontend/src/pages/Reports.tsx", "<p className=\"text-sm\">{report.report_date}</p>")])
def test_what_tiga_may_merge_itself(name, line):
    assert goahead.may_merge(diff(name, line)) == ""


@pytest.mark.parametrize("name, line", [
    ("tiga/picks.py", "x = 1"), ("tiga/places.py", "x = 1"), ("tiga/sitefacts.py", "x = 1"), ("tiga/leads.py", "x = 1"),
    ("tiga/tests/test_mailer.py", "x = 1"), ("frontend/src/pages/Crew.tsx", "x"), ("frontend/src/pages/marketing/Instagram.tsx", "x"),
    ("frontend/src/components/Layout.tsx", "x"), ("frontend/src/lib/wake.ts", "x")])
def test_what_the_owner_sees_first(name, line):
    assert goahead.refuse(diff(name, line)) == "" and "see first" in goahead.may_merge(diff(name, line))


@pytest.mark.parametrize("line", [
    "mailer.approve(3)", "    mailer.approve_seen(rows)", "store.update_outreach(1, status='approved')", "store._db.execute(q)", "import os",
    "import services", "x = 1; import mailer", "from mailer import Mailer", "getattr(store, name)(1)", "card['link'] = 'https://x.example'",
    "open('.env')", "config.GITHUB_TOKEN", "().__class__", "mailer.send_next()"])
def test_python_that_does_things_waits(line):
    assert "more than show things" in goahead.may_merge(diff("tiga/briefing.py", line))


@pytest.mark.parametrize("line", [
    "useEffect(() => { api.approveSeen(rows) }, []);", "import { api } from '../services/api';", "const m = await import('x');",
    "<img src={x} />", "<a href=\"https://x.example\">x</a>", "<a href=\"//x.example\">x</a>", "ref.current.click()", "window.name = x",
    "import x from 'left-pad';", "import x from '../../services/api';", "<form action={x}>"])
def test_pages_that_do_things_wait(line):
    assert "more than show things" in goahead.may_merge(diff("frontend/src/pages/Prospects.tsx", line))


def test_a_stylesheet_may_not_fetch_and_a_test_may_not_go():
    assert "more than show things" in goahead.may_merge(diff("frontend/src/index.css", "a { background: url(x.png) }"))
    gone = diff("tiga/tests/test_reports.py").replace(" y = 2\n", "-def test_status_line():\n")
    assert goahead.may_merge(gone) == "it takes a test away"
    assert goahead.may_merge(diff("tiga/tests/test_reports.py", "@pytest.mark.skip")) == "it takes a test away"
    assert goahead.may_merge(diff("tiga/mailer.py")) == goahead.refuse(diff("tiga/mailer.py")) != ""


BASE, TESTED, PR = "b" * 40, "c" * 40, "https://github.com/owner/project/pull/7"


@pytest.fixture
def github(monkeypatch):
    """GitHub as the merge step sees it. `answers` are the replies to the merge itself, in order."""
    import httpx

    import config

    state = {"main": BASE, "answers": [200], "calls": []}

    def answer(request):
        state["calls"].append((request.method, request.url.path, request.content.decode()))
        if request.method == "GET":
            return httpx.Response(200, json={"object": {"sha": state["main"]}})
        return httpx.Response(state["answers"].pop(0) if request.method == "PUT" else 204, json={})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw))
    monkeypatch.setattr(config, "GITHUB_REPOSITORY", "owner/project")
    monkeypatch.setattr(config, "GITHUB_TOKEN", "token-for-tests")
    monkeypatch.setattr(config, "GITHUB_BRANCH", "main")

    async def no_wait(seconds):
        pass

    monkeypatch.setattr(devbot.asyncio, "sleep", no_wait)
    return state


async def test_it_merges_exactly_the_tested_commit_and_waits_for_github(github):
    github["answers"] = [405, 200]
    assert (await devbot.github_merge(PR, "tiga/dev-7-x", TESTED, BASE))["ok"]
    puts = [c for c in github["calls"] if c[0] == "PUT"]
    assert len(puts) == 2 and all(TESTED in c[2] and c[1].endswith("/pulls/7/merge") for c in puts)
    assert github["calls"][-1][:2] == ("DELETE", "/repos/owner/project/git/refs/heads/tiga/dev-7-x")


async def test_it_does_not_merge_onto_code_it_was_not_tested_on(github):
    github["main"] = "d" * 40
    assert "changed while" in (await devbot.github_merge(PR, "tiga/dev-7-x", TESTED, BASE))["error"]
    assert [c[0] for c in github["calls"]] == ["GET"]


async def test_it_merges_only_its_own_pull_requests(github):
    for url, branch in ((PR, "feat/x"), ("https://github.com/other/project/pull/7", "tiga/dev-7-x"),
                        ("https://github.com/owner/project/compare/main...tiga/dev-7-x?expand=1", "tiga/dev-7-x")):
        assert not (await devbot.github_merge(url, branch, TESTED, BASE))["ok"]
    github["answers"] = [409]
    assert "409" in (await devbot.github_merge(PR, "tiga/dev-7-x", TESTED, BASE))["error"]
    assert [c[0] for c in github["calls"]] == ["GET", "PUT"]


@pytest.mark.parametrize("merges, dirty, arrives", [
    (["Merge pull request #9 from Baliga04-dev/tiga/dev-7-x"], False, True),
    (["Merge pull request #9 from Baliga04-dev/tiga/dev-7-x", "Merge pull request #10 from Baliga04-dev/feat/big"], False, False),
    (["Merge pull request #9 from Baliga04-dev/tiga/dev-7-x"], True, False),
    ([], False, False)])
def test_small_improvements_come_into_use_at_the_next_start(tmp_path, merges, dirty, arrives):
    script = Path(__file__).parents[2] / "start_if_off.sh"

    def git(where, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(where), *args],
                              capture_output=True, text=True, check=True).stdout.strip()

    hub, here = tmp_path / "hub", tmp_path / "here"
    hub.mkdir()
    git(hub, "init", "-q", "-b", "main")
    (hub / "start_if_off.sh").write_bytes(script.read_bytes())
    (hub / "page").write_text("old")
    git(hub, "add", "-A")
    git(hub, "commit", "-q", "-m", "start")
    subprocess.run(["git", "clone", "-q", str(hub), str(here)], check=True, capture_output=True)
    for title in merges:
        (hub / "page").write_text("new " + title)
        git(hub, "commit", "-q", "-am", title)
    if dirty:
        (here / "page").write_text("mine")
    out = subprocess.run(["bash", str(here / "start_if_off.sh")], capture_output=True, text=True, timeout=60, env={
        "PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_STATE_HOME": str(tmp_path / "state"), "TIGA_CHECK_PORT": "1", "TIGA_START": "/bin/true"})
    assert out.returncode == 0, out.stderr
    assert (git(here, "rev-parse", "HEAD") == git(hub, "rev-parse", "HEAD")) is (arrives or not merges)
    assert (here / "page").read_text() == ("mine" if dirty else "new " + merges[-1] if arrives else "old")
