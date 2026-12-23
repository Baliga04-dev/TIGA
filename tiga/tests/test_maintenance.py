"""The optional in-process maintenance loop and its lifecycle."""
import asyncio

import pytest
from fastapi.testclient import TestClient

import config
import main
import crew


def run_loop(monkeypatch, *, hours, outcome=None):
    """Run the daily loop for one check per entry in `hours` (the Bengaluru hour at each check)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    calls, clock = [], iter(hours)
    now = {"t": None}

    async def once():
        calls.append(now["t"])
        if outcome:
            return outcome(len(calls))
        return {"report": {"ok": True}, "errors": []}

    async def fake_sleep(_seconds):
        try:
            day, hour = next(clock)
        except StopIteration:
            raise asyncio.CancelledError
        now["t"] = datetime(2026, 11, day, hour, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

    monkeypatch.setattr(main, "_maintenance_once", once)
    monkeypatch.setattr(main, "_sleep", fake_sleep)
    monkeypatch.setattr(main, "_local_now", lambda: now["t"])
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main._daily_maintenance())
    return calls


def test_the_daily_run_happens_once_a_day_soon_after_start_whatever_the_restarts(monkeypatch):
    calls = run_loop(monkeypatch, hours=[(1, 9), (1, 10), (1, 23), (2, 8), (2, 9)])
    assert [c.day for c in calls] == [1, 2]


def test_it_waits_for_the_morning(monkeypatch):
    calls = run_loop(monkeypatch, hours=[(1, 3), (1, 6), (1, 7)])
    assert [c.hour for c in calls] == [7]


def test_a_run_that_crashes_is_tried_again_at_the_next_check(monkeypatch):
    def outcome(n):
        if n == 1:
            raise RuntimeError("boom")
        return {"report": {"ok": True}, "errors": []}

    calls = run_loop(monkeypatch, hours=[(1, 9), (1, 9), (1, 10)], outcome=outcome)
    assert len(calls) == 2


def lifecycle(monkeypatch, *, interval, token):
    started, cancelled = [], []

    async def fake_loop():
        started.append(1)
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            cancelled.append(1)
            raise

    monkeypatch.setattr(main, "_daily_maintenance", fake_loop)
    monkeypatch.setattr(config, "GITHUB_SYNC_INTERVAL_MINUTES", interval)
    monkeypatch.setattr(config, "GITHUB_TOKEN", token)
    with TestClient(main.app):
        pass
    return started, cancelled


def test_loop_starts_and_stops_with_the_app_when_enabled(monkeypatch):
    started, cancelled = lifecycle(monkeypatch, interval=5, token="t")
    assert started == [1] and cancelled == [1]


def test_loop_does_not_start_when_disabled(monkeypatch):
    started, _ = lifecycle(monkeypatch, interval=0, token="t")
    assert started == []


def reply_store(sent_at, checked=""):
    from store import Store

    store = Store(":memory:")
    row = store.add_outreach("a@b.io", "s", "b")
    store.update_outreach(row["id"], status="sent", sent_at=sent_at)
    store.set_value(main.REPLY_CHECK_KEY, checked)
    return store


def test_a_reply_check_is_not_forgotten_when_the_laptop_restarts():
    from datetime import datetime

    now = datetime.fromisoformat("2026-12-24T15:00:00+05:30")
    monday = "2026-12-21T10:00:00+00:00"
    assert main._reply_check_due(reply_store(monday), now)   # never checked
    assert main._reply_check_due(reply_store(monday, "2026-12-24T12:59:00+05:30"), now)
    assert not main._reply_check_due(reply_store(monday, "2026-12-24T13:30:00+05:30"), now)
    just_sent = reply_store("2026-12-24T09:25:00+00:00", "2026-12-24T14:50:00+05:30")   # 14:55, five minutes ago
    assert main._reply_check_due(just_sent, now)
    assert not main._reply_check_due(reply_store(monday), now.replace(hour=2))


def test_the_first_checks_come_soon_after_a_start(monkeypatch):
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            raise asyncio.CancelledError

    monkeypatch.setattr(main, "_sleep", fake_sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main._outreach_loop())
    assert waits == [main.FIRST_CHECK_SECONDS, main.OUTREACH_TICK_SECONDS, main.OUTREACH_TICK_SECONDS]
