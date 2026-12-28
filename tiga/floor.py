"""The floor: the eight agents, their desks, and what each one is really doing.

Interface:
  with at_desk(store, "nera", "Reading Shokudo's website") as shift:   an agent sits down to one piece of work
      shift.now("Rewriting the mail to Shokudo")                        the line on the desk while it works
      shift.did("Rewrote the mail to Shokudo")                          what the log says afterwards
      shift.failed("...")                                               the same, for work that didn't come off
  floor(store, now) -> every desk: its state, line, pile of waiting work, the hours it worked, and what's next
  log(store, agent, limit) -> the latest work, newest first
  open_up(store, now) -> when Tiga starts: end what the last run left open, forget old entries, fill an empty log

A desk is "working" only while code in this very process is inside `at_desk`. Nothing is guessed: an agent that
isn't running says idle, and says when it will work next. An error inside `at_desk` ends the shift as failed and
goes on up, so wrapping work never changes how it behaves.
"""
from __future__ import annotations

import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterator
from zoneinfo import ZoneInfo

import config
from store import Store

RUN = uuid.uuid4().hex   # this run of Tiga: an open shift from any other run was cut off, not still going
KEEP_DAYS = 14
CUT_OFF = "Cut off: Tiga was stopped"
_LINE = 160


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    kannada: str
    meaning: str
    role: str
    job: str
    team: str   # "clients" finds and writes to shops; "tiga" keeps Tiga itself going


# Kannada words for what each one does, after Nera ("straight"), who had a name first.
AGENTS = (
    Agent("analyst", "Disha", "ದಿಶಾ", "direction", "Analyst", "Finds shops on the map and checks their websites", "clients"),
    Agent("writer", "Akshara", "ಅಕ್ಷರ", "letters", "Email writer", "Writes the first mail to each shop", "clients"),
    Agent("nera", "Nera", "ನೇರ", "straight", "Mail editor", "Checks every mail against the shop's website and rewrites it", "clients"),
    Agent("mailer", "Anche", "ಅಂಚೆ", "post", "Mailer", "Sends approved mails and reads the replies", "clients"),
    Agent("rnd", "Shodha", "ಶೋಧ", "search", "Research bot", "Looks for what would win clients or improve Tiga", "tiga"),
    Agent("dev", "Shilpi", "ಶಿಲ್ಪಿ", "sculptor", "Dev bot", "Builds approved changes, and small ones by itself", "tiga"),
    Agent("tester", "Satya", "ಸತ್ಯ", "truth", "Tester", "Runs Tiga's tests and says what is broken", "tiga"),
    Agent("manager", "Varadi", "ವರದಿ", "report", "Manager", "Runs the day and writes your daily report", "tiga"),
)
NAMES = {a.id: a.name for a in AGENTS}


def short(name: str, limit: int = 48) -> str:
    """A shop's name as the log writes it (a news lead's name is a whole headline)."""
    name = " ".join(name.split()) or "a shop"
    return name if len(name) <= limit else name[:limit - 1].rstrip() + "…"


def count(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


# ----------------------------------------------------------------------------------------------- recording
class Shift:
    def __init__(self, store: Store, shift_id: int, doing: str):
        self._store, self._id, self.outcome, self.ok = store, shift_id, doing, True

    def now(self, doing: str) -> None:
        self.outcome = doing
        self._store.change_shift(self._id, doing[:_LINE])

    def did(self, outcome: str) -> None:
        self.outcome, self.ok = outcome, True

    def failed(self, why: str) -> None:
        self.outcome, self.ok = why, False


@contextmanager
def at_desk(store: Store, agent: str, doing: str) -> Iterator[Shift]:
    if agent not in NAMES:
        raise KeyError(f"no desk for {agent}")
    shift_id = store.start_shift(agent, RUN, doing[:_LINE])
    shift = Shift(store, shift_id, doing)
    try:
        yield shift
    except Exception as exc:
        shift.failed(f"Stopped: {str(exc) or type(exc).__name__}")
        raise
    except BaseException:   # Tiga is shutting down in the middle of it
        shift.failed(CUT_OFF)
        raise
    finally:
        store.end_shift(shift_id, shift.outcome[:_LINE], ok=shift.ok)


# ------------------------------------------------------------------------------------------------- reading
def _working(row: dict) -> bool:
    return not row["ended_at"] and row["run"] == RUN


def _entry(row: dict) -> dict:
    cut = not row["ended_at"] and not _working(row)
    return {"id": row["id"], "agent": row["agent"], "name": NAMES.get(row["agent"], row["agent"]),
            "working": _working(row), "text": row["doing"] if _working(row) else CUT_OFF if cut else row["did"],
            "ok": bool(row["ok"]) and not cut, "started_at": row["started_at"], "ended_at": row["ended_at"]}


def log(store: Store, agent: str = "", limit: int = 40) -> list[dict]:
    return [_entry(r) for r in store.list_shifts(agent=agent, limit=limit)]


def floor(store: Store, now: datetime) -> dict:
    local = now.astimezone(ZoneInfo(config.TIMEZONE))
    first_hour = local.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    recent: dict[str, list[dict]] = {a.id: [] for a in AGENTS}
    for row in store.list_shifts(since=_utc(first_hour), limit=5000):
        recent.setdefault(row["agent"], []).append(row)
    ahead = _ahead(store, now, local)
    desks = []
    for a in AGENTS:
        rows, plan = recent[a.id], ahead[a.id]
        current = next((r for r in rows if _working(r)), None)
        last = next((r for r in rows if not _working(r)), None) or next(
            (r for r in store.list_shifts(agent=a.id, limit=2) if not _working(r)), None)
        desks.append({
            "id": a.id, "name": a.name, "kannada": a.kannada, "meaning": a.meaning, "role": a.role, "job": a.job,
            "team": a.team, "state": "working" if current else plan.get("stopped", "idle"),
            "now": _entry(current) if current else None, "last": _entry(last) if last else None,
            "next": plan["next"], "pile": plan.get("pile"), "hours": _hours(rows, first_hour),
            "done_today": sum(1 for r in rows if r["ended_at"] and _at(r["ended_at"]) >= midnight and r["ok"]),
        })
    return {"desks": desks, "at": now.isoformat(timespec="seconds")}


def _at(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _hours(rows: list[dict], first: datetime) -> list[int]:
    """For each of the last 24 clock hours, how many pieces of work were in hand."""
    out = [0] * 24
    for r in rows:
        start = _at(r["started_at"])
        end = _at(r["ended_at"]) if r["ended_at"] else datetime.now(timezone.utc) if _working(r) else start
        from_hour, to_hour = (int((t - first).total_seconds() // 3600) for t in (start, end))
        for h in range(max(from_hour, 0), min(to_hour, 23) + 1):
            out[h] += 1
    return out


# ------------------------------------------------------------------------------- what waits, and what's next
def _ahead(store: Store, now: datetime, local: datetime) -> dict[str, dict]:
    """For each desk: `next` (a sentence), `pile` ({count, label, link}) and `stopped` ("paused" or "off") if it can't
    work. Each line repeats the rule the agent itself follows; when a schedule changes there, change it here."""
    return {"analyst": _analyst(store, local), "writer": _writer(store, local), "nera": _nera(),
            "mailer": _mailer(store, now), "rnd": _rnd(store, local), "dev": _dev(store),
            "tester": _daily(store, local, "Runs the tests"), "manager": _daily(store, local, "Starts the daily run")}


def _pile(n: int, label: str, link: str) -> dict:
    return {"count": n, "label": label, "link": link}


_SWITCHED_OFF = {"stopped": "off", "next": "Switched off in tiga/.env"}


def _round() -> str:
    return f"within {config.ANALYST_TICK_MINUTES} minutes"


def _analyst(store: Store, local: datetime) -> dict:
    pile = _pile(store.prospect_counts().get("new", 0), "websites to check", "/prospects")
    if config.ANALYST_TICK_MINUTES <= 0:
        return {**_SWITCHED_OFF, "pile": pile}
    collecting = local.hour >= 16 or local.hour < 2
    return {"pile": pile, "next": f"Next round {_round()}, until 2 AM" if collecting else "Back on the map at 4 PM"}


def _writer(store: Store, local: datetime) -> dict:
    ready = sum(1 for p in store.list_prospects("ready", limit=5000) if p["category"] not in config.ANALYST_SKIP)
    pile = _pile(ready, "shops to write to", "/prospects")
    if config.ANALYST_TICK_MINUTES <= 0:
        return {**_SWITCHED_OFF, "pile": pile}
    due = 2 <= local.hour < 16 and not store.job_claimed("analyst_write", local.date().isoformat())
    return {"pile": pile, "next": f"Writes today's mails {_round()}" if due else "Writes the next mails after 2 AM"}


def _nera() -> dict:
    import services

    waiting = services.get_nera().waiting()
    pile = _pile(waiting, "mails to read", "/outreach")
    if waiting and config.ANALYST_TICK_MINUTES > 0:
        return {"pile": pile, "next": f"Reads the next ones {_round()}"}
    return {"pile": pile, "next": f"Reads the next mail as soon as {NAMES['writer']} has written it"}


def _mailer(store: Store, now: datetime) -> dict:
    import services
    from mailer import BUSINESS_HOURS, PAUSE_KEY

    pile = _pile(len(store.list_outreach("approved")), "approved, to send", "/outreach")
    if not services.gmail_mode():
        return {"stopped": "off", "next": "Gmail isn't connected, see Settings", "pile": pile}
    if config.GITHUB_SYNC_INTERVAL_MINUTES <= 0:
        return {**_SWITCHED_OFF, "pile": pile}
    if why := store.get_value(PAUSE_KEY, ""):
        return {"stopped": "paused", "next": f"Sending is paused: {why}", "pile": pile}
    if not pile["count"]:
        return {"pile": pile, "next": "Nothing approved to send. Reads replies every two hours, 9 AM to 11 PM"}
    mail, opens = services.get_mailer(), now.replace(hour=BUSINESS_HOURS[0], minute=0, second=0, microsecond=0)
    if now >= opens.replace(hour=BUSINESS_HOURS[1]) or mail.sent_today(now) >= mail.daily_cap(now):
        opens += timedelta(days=1)
    while opens.weekday() >= 5:
        opens += timedelta(days=1)
    if opens <= now:
        return {"pile": pile, "next": "Sends the next one within a few minutes"}
    here = opens.astimezone(ZoneInfo(config.TIMEZONE))
    return {"pile": pile, "next": f"Sends from {here:%A} {here:%-I:%M %p}"}


def _rnd(store: Store, local: datetime) -> dict:
    import ai
    import rnd

    if config.GITHUB_SYNC_INTERVAL_MINUTES <= 0:
        return dict(_SWITCHED_OFF)
    year, week, _ = local.isocalendar()
    left = len(rnd.undecided(store.list_issues()))
    soon = not store.job_claimed("rnd_weekly", f"{year}-W{week:02d}") or (left < rnd.TOP_UP_BELOW and ai.provider() == "claude")
    return {"next": "Researches with the next daily run" if soon
            else f"Next research on Monday, or once fewer than {rnd.TOP_UP_BELOW} suggestions wait for you"}


def _dev(store: Store) -> dict:
    import devbot
    import goahead

    bot = devbot.DevBot(store).status()
    waiting = sum(1 for i in store.list_issues("approved") if i["kind"] in ("bug", "improvement"))
    pile = _pile(waiting, "approved, to build", "/crew")
    if not bot["ready"]:
        return {"stopped": "off", "next": "Needs GITHUB_REPOSITORY and GITHUB_TOKEN in tiga/.env", "pile": pile}
    if not waiting:
        line = "Waits for a change you approve, or a small one that needs no yes"
        line = line if goahead.enabled(store) else "Waits for a change you approve on the Crew page"
    elif bot["runs_today"] >= bot["daily_limit"]:
        line = f"Used its {count(bot['daily_limit'], 'run')} for today, so tomorrow"
    else:
        with_the_day = bot["auto"] or goahead.next_up(store) is not None
        line = "Takes the next one with the daily run" if with_the_day else "Starts when you press build on the Crew page"
    return {"pile": pile, "next": line}


def _daily(store: Store, local: datetime, what: str) -> dict:
    if config.GITHUB_SYNC_INTERVAL_MINUTES <= 0:
        return dict(_SWITCHED_OFF)
    hour = f"{config.DAILY_RUN_HOUR % 12 or 12} {'AM' if config.DAILY_RUN_HOUR < 12 else 'PM'}"
    if store.job_claimed("daily_run", local.date().isoformat()):
        return {"next": f"{what} again tomorrow after {hour}"}
    return {"next": f"{what} within 15 minutes" if local.hour >= config.DAILY_RUN_HOUR else f"{what} today after {hour}"}


# ------------------------------------------------------------------------------------------------- opening
def open_up(store: Store, now: datetime) -> None:
    store.tidy_shifts(run=RUN, cut_off=CUT_OFF, before=_utc(now - timedelta(days=KEEP_DAYS)))
    if not store.list_shifts(limit=1):
        _from_the_record(store, now)


def _from_the_record(store: Store, now: datetime) -> None:
    """The first time: the last week's work as the audit trail has it, so the desks don't start out blank. Only what is
    certain: mails written for a shop the Analyst found, read by Nera, sent by the mailer, and Claude's research."""
    since, until = _utc(now - timedelta(days=7)), _utc(now + timedelta(minutes=1))
    mails = {str(r["id"]): r for r in store.list_outreach()}
    from_analyst = {str(i) for i in store.prospects_by_outreach()}
    past: list[tuple[str, str, str]] = []

    def each(action: str, actor: str):
        for row in store.audit_between(action, since, until):
            mail = mails.get(row["entity_id"])
            if row["actor"] == actor and mail:
                yield row, mail, short(mail["company"])

    for row, mail, shop in each("outreach.add", "system"):
        if row["entity_id"] in from_analyst:
            past.append((row["ts"], "writer", f"Wrote the first mail to {shop}"))
        elif mail["followup_n"]:
            past.append((row["ts"], "writer", f"Wrote a follow-up to {shop}"))
    for row, _, shop in each("outreach.edit", "nera"):
        past.append((row["ts"], "nera", f"Rewrote the mail to {shop}" if row["detail"] == "rewritten"
                     else f"Read the mail to {shop} and left the words alone"))
    for row, _, shop in each("outreach.status", "mailer"):
        if row["detail"] == "sent":
            past.append((row["ts"], "mailer", f"Sent the mail to {shop}"))
    for call in store.list_ai_calls(limit=20, feature="research bot"):
        if call["ts"] >= since and call["ok"]:
            past.append((call["ts"], "rnd", "Researched the web for suggestions"))
    for at, agent, did in sorted(past):
        store.record_past_shift(agent, did, at)
