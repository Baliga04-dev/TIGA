"""The desks say "working" only while an agent's own code is running, and say what it really did afterwards."""
import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

import config
import crew
import devbot
import floor
import jobs
import mailer as mailer_mod
import rnd
import services
from test_analyst import EVENING, MORNING, World, biz, report
from test_devbot import _approved, _bot, repo  # noqa: F401  (repo is a fixture)
from test_nera import GOOD, answers, draft as nera_draft, editor

NOON = datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc)   # Tuesday, noon in Bengaluru


def now():
    return datetime.now(timezone.utc)


def desk(agent, store=None, at=None):
    return next(d for d in floor.floor(store or services.get_store(), at or now())["desks"] if d["id"] == agent)


def lines(agent, store=None):
    return [e["text"] for e in floor.log(store or services.get_store(), agent)]


# --- the record itself -------------------------------------------------------------------------------------
def test_a_desk_works_only_while_the_work_runs():
    store = services.get_store()
    assert desk("nera")["state"] == "idle" and desk("nera")["last"] is None
    with floor.at_desk(store, "nera", "Reading Acme's website") as shift:
        shift.now("Rewriting the mail to Acme")
        busy = desk("nera")
        assert busy["state"] == "working" and busy["now"]["text"] == "Rewriting the mail to Acme"
        assert [d["id"] for d in floor.floor(store, now())["desks"] if d["state"] == "working"] == ["nera"]
        shift.did("Rewrote the mail to Acme")
    rested = desk("nera")
    assert rested["state"] == "idle" and rested["now"] is None
    assert rested["last"]["text"] == "Rewrote the mail to Acme" and rested["last"]["ok"] and rested["done_today"] == 1


def test_an_error_leaves_the_desk_and_still_reaches_the_caller():
    with pytest.raises(RuntimeError, match="Claude said no"):
        with floor.at_desk(services.get_store(), "rnd", "Searching"):
            raise RuntimeError("Claude said no")
    seen = desk("rnd")
    assert seen["state"] != "working" and seen["last"] == {**seen["last"], "ok": False, "text": "Stopped: Claude said no"}
    assert seen["done_today"] == 0


def test_work_cut_off_by_a_stop_is_never_shown_as_still_going():
    store = services.get_store()
    store.start_shift("dev", "an-earlier-run", "Building #4")
    assert desk("dev")["state"] != "working" and desk("dev")["last"]["text"] == floor.CUT_OFF
    floor.open_up(store, now())
    last = desk("dev")["last"]
    assert last["ended_at"] and not last["ok"] and last["text"] == floor.CUT_OFF


def test_the_hours_show_when_it_worked_and_nothing_else():
    store = services.get_store()
    store.record_past_shift("mailer", "Sent the mail to Acme", (NOON - timedelta(hours=3)).isoformat(timespec="seconds"))
    store.record_past_shift("mailer", "Sent the mail to Bolt", (NOON - timedelta(hours=30)).isoformat(timespec="seconds"))
    hours = desk("mailer", at=NOON)["hours"]
    assert len(hours) == 24 and hours[20] == 1 and sum(hours) == 1


def test_old_entries_are_forgotten():
    store = services.get_store()
    store.record_past_shift("nera", "Ancient", "2026-01-01T00:00:00+00:00")
    store.record_past_shift("nera", "Recent", now().isoformat(timespec="seconds"))
    floor.open_up(store, now())
    assert lines("nera") == ["Recent"]


def test_the_first_start_fills_the_log_from_the_audit_trail_once():
    store = services.get_store()
    did = nera_draft()   # a draft for a shop the Analyst found
    store.add_outreach("typed@by.hand", "s", "b", company="Typed By Hand")
    store.edit_draft(store.get_outreach(did), by="nera", note="n", subject="s", body="b")
    store.update_outreach(did, actor="mailer", status="sent", sent_at=now().isoformat())
    for _ in range(2):
        floor.open_up(store, now())
    assert lines("writer") == ["Wrote the first mail to Burger Place"]   # not the one the owner typed
    assert lines("nera") == ["Rewrote the mail to Burger Place"] and lines("mailer") == ["Sent the mail to Burger Place"]
    assert desk("dev")["last"] is None


def test_erasing_a_shop_clears_it_from_the_log():
    store = services.get_store()
    did = nera_draft()
    asyncio.run(editor(answers(GOOD)).edit(did))
    with floor.at_desk(store, "tester", "Running the tests"):
        pass
    assert "Burger Place" in lines("nera")[0]
    prospect = store.prospects_by_outreach()[did]
    store.erase(keys=["owner1@shop.example"], contact_ids=[], prospect_ids=[prospect["id"]])
    assert lines("nera") == [] and lines("tester") == ["Running the tests"]


# --- every agent sits at its own desk ----------------------------------------------------------------------
async def test_the_analyst_the_writer_and_the_editor_take_turns():
    w, seen = World(), []

    async def inspect(url, **kw):
        seen.append(desk("analyst", w.store)["now"]["text"])
        return report(url, mobile_ready=False, emails=[("hi@oven.example", url)])

    def write(lead):
        seen.append(desk("writer", w.store)["now"]["text"])
        return {"subject": "s", "body": "hello " * 50}

    async def polish(outreach_id):
        seen.append(desk("writer", w.store)["now"])
        return ""

    w.businesses = {"bakery": [biz("n1", "Oven Fresh", website="https://oven.example")]}
    a = w.analyst(polish=polish)
    a.inspect, a.write_draft = inspect, write
    await a.tick(EVENING)
    await a.tick(MORNING)
    await a.tick(MORNING.replace(hour=12))   # nothing to do: looking at the clock is not work
    assert seen == ["Checking Oven Fresh's website", "Writing to Oven Fresh", None]
    assert lines("analyst", w.store) == ["Looked for bakery shops: 1 new, 1 website checked"]
    assert lines("writer", w.store) == ["Wrote the first mail to Oven Fresh"]
    w.store.close()


def test_nera_reads_the_site_then_rewrites():
    seen = []
    did = nera_draft()

    def complete(system, user):
        seen.append(desk("nera")["now"]["text"])
        return answers(GOOD)(system, user)

    asyncio.run(editor(complete, seen=lambda: seen.append(desk("nera")["now"]["text"])).edit(did))
    assert seen == ["Reading Burger Place's website", "Rewriting the mail to Burger Place"]
    assert lines("nera") == ["Rewrote the mail to Burger Place"]


def test_the_mailer_sends_and_reads_replies(monkeypatch):
    store, seen, outcome = services.get_store(), [], {"ok": True, "message_id": "m", "thread_id": "t"}
    at = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)

    def sender(to, subject, body):
        seen.append(desk("mailer")["now"]["text"])
        return outcome

    mail = mailer_mod.Mailer(store, sender, postal_address="PO Box 1", gap_seconds=lambda: 0)
    assert mail.send_next(now=at) is None and mail.check_replies(lambda t: []) == 0
    assert lines("mailer") == []   # nothing approved and nobody to hear from: no work, so nothing is claimed
    for n, shop in enumerate(("Acme", "Bolt")):
        mail.approve(mail.draft(email=f"a{n}@shop.example", subject="s", body="b", company=shop)["id"])
    mail.send_next(now=at)
    outcome = {"ok": False, "error": "no network"}
    mail.send_next(now=at)
    assert seen == ["Sending the mail to Acme", "Sending the mail to Bolt"]
    assert not desk("mailer")["last"]["ok"]
    mail.check_replies(lambda t: [{"from": "a0@shop.example", "body": "yes please"}])
    assert lines("mailer") == ["Looked for replies to 1 mail: 1 came back", "Couldn't send the mail to Bolt: no network",
                               "Sent the mail to Acme"]


def test_the_research_bot_searches():
    seen = []

    def research(system, prompt):
        seen.append(desk("rnd")["now"]["text"])
        return '{"proposals": [{"title": "Try walk-ins", "kind": "idea", "why": "w", "benefit": "b", "effort": "S", ' \
               '"first_step": "f", "sources": ["https://s.example/a"]}]}'

    card = {"sent_week": 1, "replies": 0, "interested": 0, "bounced": 0, "unsubscribed": 0, "awaiting_approval": 0}
    rnd.run(services.get_store(), context={"card": card}, guide="", research=research, send=lambda *a: {"ok": True}, to="",
            today=date(2026, 12, 29), manual=True)
    assert seen == ["Searching the web for what would help most"]
    assert lines("rnd") == ["Filed 1 suggestion, 1 from the web"]


def test_the_dev_bot_builds_tests_and_opens(repo):  # noqa: F811
    seen, published = [], []

    async def tests(workdir, frontend):
        seen.append(desk("dev")["now"]["text"])
        return {"ok": len(seen) > 1, "detail": "2 failed"}

    issue_id = _approved()
    for _ in range(2):
        asyncio.run(_bot(tests=tests, published=published).run(issue_id))
    assert seen == [f"Running the tests for #{issue_id}"] * 2
    assert lines("dev") == [f"Opened a draft pull request for #{issue_id} Say namaskara instead of hello",
                            f"Handed back #{issue_id} Say namaskara instead of hello: 2 failed"]


async def test_the_manager_runs_the_day_while_the_tester_tests(monkeypatch):
    seen, store = [], services.get_store()

    def suite():
        seen.append((desk("manager")["now"]["text"], desk("tester")["now"]["text"]))
        return {"name": "backend_tests", "ok": True, "detail": "10 passed"}

    monkeypatch.setattr(crew, "_run_test_suite", suite)
    await jobs.run_daily(store=store, mailer=services.get_mailer(), fetch_thread=lambda t: [], send=lambda *a: {"ok": True},
                         to="me@work.io", cycle_fn=crew.run_agent_cycle, sync_fn=None, today=date(2026, 12, 29))
    assert seen == [("Waiting for Satya's tests", "Running all of Tiga's backend tests")]
    assert lines("manager") == ["Mailed you the daily report"]
    assert lines("tester")[0].startswith("Ran the tests: 10 passed")


# --- what's next, by the rules the agents follow --------------------------------------------------------------
@pytest.mark.parametrize("hour, analyst, writer", [
    (3, "Back on the map at 4 PM", "Writes today's mails within 20 minutes"),
    (18, "Next round within 20 minutes, until 2 AM", "Writes the next mails after 2 AM"),
    (1, "Next round within 20 minutes, until 2 AM", "Writes the next mails after 2 AM"),
])
def test_when_the_night_shift_works_next(monkeypatch, hour, analyst, writer):
    monkeypatch.setattr(config, "ANALYST_TICK_MINUTES", 20)
    at = datetime(2026, 12, 29, hour, 5, tzinfo=EVENING.tzinfo)
    assert desk("analyst", at=at)["next"] == analyst and desk("writer", at=at)["next"] == writer
    services.get_store().claim_job("analyst_write", "2026-12-29")
    assert desk("writer", at=at)["next"] == "Writes the next mails after 2 AM"


def test_the_mailer_says_when_it_may_send_and_why_it_cannot(monkeypatch):
    assert desk("mailer")["state"] == "off"
    monkeypatch.setattr(services, "gmail_mode", lambda: "own")
    monkeypatch.setattr(config, "GITHUB_SYNC_INTERVAL_MINUTES", 1440)
    assert desk("mailer")["next"].startswith("Nothing approved to send")
    mail = services.get_mailer()
    mail.approve(mail.draft(email="a@shop.example", subject="s", body="b", company="Acme")["id"])
    assert desk("mailer", at=NOON)["next"] == "Sends from Tuesday 2:30 PM"
    assert desk("mailer", at=NOON.replace(hour=10))["next"] == "Sends the next one within a few minutes"
    friday_night = datetime(2027, 1, 1, 18, 0, tzinfo=timezone.utc)
    assert desk("mailer", at=friday_night)["next"] == "Sends from Monday 2:30 PM"
    assert desk("mailer")["pile"]["count"] == 1
    services.get_store().set_value(mailer_mod.PAUSE_KEY, "2 mails bounced")
    paused = desk("mailer")
    assert paused["state"] == "paused" and "2 mails bounced" in paused["next"]


def test_the_dev_bot_and_the_daily_pair(monkeypatch):
    assert desk("dev")["state"] == "off" and desk("tester")["state"] == "off"
    monkeypatch.setattr(config, "GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(config, "GITHUB_TOKEN", "t")
    monkeypatch.setattr(config, "GITHUB_SYNC_INTERVAL_MINUTES", 1440)
    assert desk("dev")["next"] == "Waits for a change you approve, or a small one that needs no yes"
    _approved()
    assert desk("dev")["next"] == "Starts when you press build on the Crew page" and desk("dev")["pile"]["count"] == 1
    services.get_store().set_value(f"dev.runs.{date.today().isoformat()}", str(devbot.DAILY_RUNS))
    assert "tomorrow" in desk("dev")["next"]
    early = datetime(2026, 12, 29, 5, 0, tzinfo=EVENING.tzinfo)
    assert desk("tester", at=early)["next"] == "Runs the tests today after 7 AM"
    services.get_store().claim_job("daily_run", "2026-12-29")
    assert desk("manager", at=NOON)["next"] == "Starts the daily run again tomorrow after 7 AM"


# --- the routes -----------------------------------------------------------------------------------------------
def test_the_routes(client):
    with floor.at_desk(services.get_store(), "nera", "Reading Acme's website"):
        body = client.get("/api/floor").json()
    assert [d["name"] for d in body["desks"]] == ["Disha", "Akshara", "Nera", "Anche", "Shodha", "Shilpi", "Satya", "Varadi"]
    assert body["log"][0]["name"] == "Nera" and body["log"][0]["working"]
    assert client.get("/api/floor/nera/log").json()["items"][0]["text"] == "Reading Acme's website"
    assert "no agent called" in client.get("/api/floor/bob/log").json()["error"]
