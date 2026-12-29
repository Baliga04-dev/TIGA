"""The daily run: check replies, draft follow-ups, run the tester, sync, then send the report.

Each step is isolated: a failure is recorded and reported, never allowed to skip the mail.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from typing import Awaitable, Callable

import codesync
import config
import crew
import deals
import floor
import goahead
import ig_desk
import reports
import rnd
import services
from mailer import Mailer
from store import Store


async def run_daily(*, store: Store, mailer: Mailer, fetch_thread: Callable[[str], list[dict]],
                    send: Callable[[str, str, str], dict], to: str,
                    cycle_fn: Callable[[], Awaitable[dict]], sync_fn: Callable[[], Awaitable[dict]] | None,
                    today: date, own_address: str = "") -> dict:
    with floor.at_desk(store, "manager", "Starting the daily run") as shift:
        outcome = await _daily_steps(shift, store=store, mailer=mailer, fetch_thread=fetch_thread, send=send, to=to,
                                     cycle_fn=cycle_fn, sync_fn=sync_fn, today=today, own_address=own_address)
        delivery = outcome["report"]
        if outcome["errors"]:
            shift.failed(f"Finished the daily run with trouble: {outcome['errors'][0]}")
        elif delivery.get("ok"):
            shift.did("Today's report was already sent" if "skipped" in delivery else "Mailed you the daily report")
        else:
            shift.did(f"Saved the daily report in Tiga, but it wasn't mailed: {delivery.get('error', 'unknown')}")
    return outcome


async def _daily_steps(shift: floor.Shift, *, store: Store, mailer: Mailer, fetch_thread: Callable[[str], list[dict]],
                       send: Callable[[str, str, str], dict], to: str, cycle_fn: Callable[[], Awaitable[dict]],
                       sync_fn: Callable[[], Awaitable[dict]] | None, today: date, own_address: str) -> dict:
    errors: list[str] = []
    shift.now(f"Waiting for {floor.NAMES['mailer']} to read the replies")

    changed = 0
    try:
        changed = await asyncio.to_thread(mailer.check_replies, fetch_thread, own_address=own_address)
    except Exception as exc:
        errors.append(f"reply check failed: {exc}")

    followups = []
    try:
        followups = mailer.due_followups()
    except Exception as exc:
        errors.append(f"follow-ups failed: {exc}")

    cycle = None
    shift.now(f"Waiting for {floor.NAMES['tester']}'s tests")
    try:
        cycle = await cycle_fn()
        for check in cycle.get("tester", {}).get("checks", []):
            key = f"tester:{check['name']}"
            if not check["ok"]:
                store.open_issue("bug", f"Tester: {check['name']} failing", dedupe_key=key,
                                 source="tester", body=check["detail"], severity="high")
            else:
                store.settle_issue(key, actor="tester", why="passing again")
    except Exception as exc:
        errors.append(f"agent cycle failed: {exc}")

    card = mailer.scorecard()
    try:
        rnd.settle_numbers(store, card)
    except Exception as exc:
        errors.append(f"board tidy-up failed: {exc}")

    sync = None
    if sync_fn is not None:
        shift.now("Backing up the code to GitHub")
        try:
            sync = await sync_fn()
        except Exception as exc:
            errors.append(f"sync failed: {exc}")
            sync = {"ok": False, "error": str(exc)}

    shift.now("Writing the daily report")
    report = reports.build_daily_report(
        scorecard=card, followups_due=len(followups), issues=store.list_issues(),
        cycle=cycle, sync=sync, today=today, money=deals.money_summary(store.list_deals(), today=today),
        went_ahead=goahead.report(store), instagram=ig_desk.report(store, datetime.now(timezone.utc)),
    )
    if errors:
        report["body"] += "\n\nSTEP ERRORS\n" + "\n".join(errors)
    delivery = await asyncio.to_thread(reports.send_daily, store, send, to, report)
    return {"report": delivery, "replies_changed": changed, "followups": len(followups), "errors": errors}


def rnd_context(today: date) -> dict:
    """What the R&D bot is told about Tiga today: outreach, prospects, money and Claude use."""
    import ai

    store = services.get_store()
    return {"card": services.get_mailer().scorecard(), "prospects": store.prospect_counts(),
            "money": deals.money_summary(store.list_deals(), today=today), "ai_today": ai.usage_today()}


def rnd_guide() -> str:
    try:
        return services.get_skills().read("rnd")
    except Exception:
        return ""


async def run_configured_daily() -> dict:
    """run_daily wired to the real store, Gmail, tester and GitHub sync from config."""
    import datetime

    send, mail_to = services.report_mail()
    outcome = await run_daily(
        store=services.get_store(),
        mailer=services.get_mailer(),
        fetch_thread=services.thread_reader(),
        send=send,
        to=mail_to or config.ADMIN_REPORT_EMAIL or config.GMAIL_USER_EMAIL,
        cycle_fn=lambda: crew.run_agent_cycle(),
        sync_fn=(lambda: codesync.push_daily_branch(datetime.date.today())) if config.GITHUB_TOKEN else None,
        today=datetime.date.today(),
        own_address=config.GMAIL_USER_EMAIL,
    )
    if config.DEV_AUTO:  # off unless the owner opted in: one approved issue a day becomes a draft pull request
        import devbot

        bot = devbot.DevBot(services.get_store())
        if bot.precheck() is None:
            outcome["dev"] = await bot.run()
    # once per ISO week; the report is saved in Tiga and mailed only when Gmail works
    try:
        today = datetime.date.today()
        outcome["rnd"] = await asyncio.to_thread(
            rnd.run_weekly, services.get_store(), services.get_mailer().scorecard(),
            send, mail_to, today, context=rnd_context(today), guide=rnd_guide(),
            research=rnd.default_research(), system=rnd.system_map(),
        )
    except Exception as exc:
        outcome["errors"].append(f"R&D report failed: {exc}")
    try:   # small improvements that need no yes: one a night becomes a draft pull request, and the reports say so
        import devbot

        nxt = goahead.next_up(services.get_store())
        if nxt and devbot.DevBot(services.get_store()).precheck(nxt) is None:
            outcome["went_ahead"] = await devbot.DevBot(services.get_store()).run(nxt)
    except Exception as exc:
        outcome["errors"].append(f"Small improvement failed: {exc}")
    try:   # the marketing "what worked" report, once per ISO week; saved in Tiga, mailed only when Gmail works
        import marketing

        outcome["marketing"] = await asyncio.to_thread(
            marketing.run_weekly, services.get_store(), send=send, to=mail_to, today=datetime.date.today(),
            by_source=services.get_mailer().by_source())
    except Exception as exc:
        outcome["errors"].append(f"Marketing report failed: {exc}")
    return outcome
