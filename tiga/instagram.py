"""The Instagram test: twenty shops, one message each, sent by the owner's own hand (approved 28 December 2026).

Interface:
  add(store, prospect_id, handle=, finding=, page=, text=)   puts a shop in the test, with the message to send it
  shops(store) -> the list as the page shows it
  mark(store, dm_id, outcome, now) / reword(store, dm_id, text)   what the owner did, and their own words
  summary(store, now) -> the test so far against cold mail, and when to decide
  today(store, now) -> the shops to write to today            look_again(store, now) checks that their sites are still down

Tiga never opens Instagram, logs in or sends there: it keeps the words and remembers what the owner says happened.
Every message says one thing that was really seen to be wrong, gives the fix away, and promises not to write again, so a
shop is only ever asked once. Shops that have a cold mail are refused: the two ways are being compared.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import httpx

import marketing
import places
from store import Store

SIZE, A_DAY, DECIDE_AFTER = 20, 5, timedelta(days=14)
LOOK_AGAIN = timedelta(hours=12)
_BROKEN = ("The website doesn't open", "Browsers warn", "The website shows")   # findings that may have been fixed since
FIXED = "This site opened normally when Tiga looked again. Check it yourself before you send this."
OPEN, ANSWERED = "ready", {"replied", "interested", "declined"}
OUTCOMES = {"sent", "replied", "interested", "declined", "skipped", OPEN}


class InstagramError(ValueError):
    """A step the test refuses, with a reason the owner can act on."""


def add(store: Store, prospect_id: int, *, handle: str, finding: str, page: str, text: str) -> dict:
    p = store.get_prospect(prospect_id)
    contact = store.find_contact(prospect_id=prospect_id)
    if p["outreach_id"] or p["email"] and store.is_suppressed(p["email"]) or contact and contact["dnc"]:
        raise InstagramError(f"{p['name']} already has a mail, or asked not to be contacted.")
    if places.looks_like_big_company(p["name"], p["email"]):
        raise InstagramError(f"{p['name']} is a chain or a large company.")
    if any(d["prospect_id"] == prospect_id or d["handle"].lower() == handle.lower() for d in store.list_dms()):
        raise InstagramError(f"{p['name']} is already in the test.")
    return store.add_dm(prospect_id=prospect_id, handle=handle, finding=finding, page=page, message=text.strip())


# ------------------------------------------------------------------------------------------- what happened
def _get(store: Store, dm_id: int) -> dict:
    try:
        return store.get_dm(dm_id)
    except KeyError as exc:
        raise InstagramError("That shop isn't in the test any more.") from exc


def reword(store: Store, dm_id: int, text: str) -> dict:
    if _get(store, dm_id)["status"] != OPEN:
        raise InstagramError("This one was already sent, so its words stay as they were.")
    if not text.strip():
        raise InstagramError("Write the message first.")
    return store.update_dm(dm_id, message=text.strip()[:1000])


def mark(store: Store, dm_id: int, outcome: str, now: datetime) -> dict:
    """What the owner did or heard. Sending goes into the contacts ledger, and a no is kept there for good."""
    dm = _get(store, dm_id)
    if outcome not in OUTCOMES:
        raise InstagramError(f"That must be one of: {', '.join(sorted(OUTCOMES))}.")
    if outcome == dm["status"]:
        return dm
    at = marketing._iso(now)
    if outcome in ANSWERED and not dm["sent_at"]:
        raise InstagramError("Mark it as sent first.")
    if outcome == "sent" and dm["status"] != OPEN:
        raise InstagramError("This one was already sent.")
    if outcome == "skipped" and dm["sent_at"]:
        raise InstagramError("This one was already sent, so it stays in the count.")
    if outcome == "sent":
        prospect = store.get_prospect(dm["prospect_id"])
        contact = marketing._contact_for(store, prospect, name="", phone="", source="map",
                                         detail=f"Instagram @{dm['handle']}, linked from their website or their map listing")
        if contact["dnc"]:
            raise InstagramError(f"{prospect['name']} asked not to be contacted.")
        touch = store.add_touch(contact["id"], channel="instagram", direction="out", kind="message", at=at)
        return store.update_dm(dm_id, status="sent", sent_at=at, contact_id=contact["id"], touch_id=touch["id"])
    if outcome == OPEN:   # pressed by mistake
        if dm["status"] in ANSWERED:
            raise InstagramError("They already answered, so this can't be undone.")
        if dm["touch_id"]:
            store.delete_touch(dm["touch_id"])
        return store.update_dm(dm_id, status=OPEN, sent_at="", touch_id=None)
    if outcome in ANSWERED:
        if not dm["answered_at"]:
            store.add_touch(dm["contact_id"], channel="instagram", direction="in", kind="message", at=at,
                            outcome={"interested": "interested", "declined": "not_interested"}.get(outcome, ""))
        if outcome == "declined":
            marketing.do_not_contact(store, dm["contact_id"], "said no on Instagram", now)
        return store.update_dm(dm_id, status=outcome, answered_at=dm["answered_at"] or at)
    return store.update_dm(dm_id, status=outcome)


def summary(store: Store, now: datetime) -> dict:
    """The test against cold mail, first messages only, and a plain verdict once it is due."""
    dms = [d for d in store.list_dms() if d["sent_at"]]
    replies = sum(1 for d in dms if d["answered_at"])
    mails = [o for o in store.list_outreach() if o["sent_at"] and not o["parent_id"] and o["status"] != "bounced"]
    mail_replies = sum(1 for o in mails if o["replied_at"])
    today = now.astimezone(marketing.IST).date()
    sent_today = sum(1 for d in dms if datetime.fromisoformat(d["sent_at"]).astimezone(marketing.IST).date() == today)
    decide = max(datetime.fromisoformat(d["sent_at"]) for d in dms) + DECIDE_AFTER if len(dms) >= SIZE else None
    verdict = ""
    if decide and now >= decide:
        better = replies / len(dms) > (mail_replies / len(mails) if mails else 0)
        verdict = (f"{replies} of {len(dms)} answered on Instagram and {mail_replies} of {len(mails)} by mail. "
                   + ("Instagram did better, so another twenty is worth it." if better else
                      "Instagram did no better than mail, so put the time into walk-ins instead."))
    return {"size": SIZE, "a_day": A_DAY, "sent": len(dms), "sent_today": sent_today, "replies": replies,
            "interested": sum(1 for d in dms if d["status"] == "interested"), "mails": len(mails), "mail_replies": mail_replies,
            "decide_on": decide.astimezone(marketing.IST).date().isoformat() if decide else "", "verdict": verdict}


def shops(store: Store) -> list[dict]:
    """The test's list as the page shows it: still to send first, then what was sent, with each shop's own details."""
    order = {OPEN: 0, "sent": 1}
    out = []
    for d in store.list_dms():
        p = store.get_prospect(d["prospect_id"])
        out.append({**{k: d[k] for k in ("id", "handle", "finding", "page", "message", "status", "sent_at", "answered_at", "warning")},
                    "name": p["name"], "category": p["category"], "website": p["website"], "area": p["address"],
                    "profile_url": f"https://www.instagram.com/{d['handle']}/", "chat_url": f"https://ig.me/m/{d['handle']}"})
    return sorted(out, key=lambda d: (order.get(d["status"], 2 if d["status"] != "skipped" else 3), d["id"]))


def today(store: Store, now: datetime) -> list[dict]:
    """The next shops to write to, as many as still fit in today's five."""
    left = max(A_DAY - summary(store, now)["sent_today"], 0)
    return [s for s in shops(store) if s["status"] == OPEN][:left]


async def look_again(store: Store, now: datetime) -> int:
    """A message that says a site is down must still be true on the day it is sent. Only today's shops, twice a day at most."""
    stale = marketing._iso(now - LOOK_AGAIN)
    rows = [store.get_dm(s["id"]) for s in today(store, now)]
    rows = [d for d in rows if d["finding"].startswith(_BROKEN) and d["page"] and d["checked_at"] < stale]
    if not rows:
        return 0
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (TigaBot; site check)"}) as http:
        async def opens(url: str) -> bool:
            try:
                return (await http.get(url)).status_code < 400
            except (httpx.HTTPError, httpx.InvalidURL):
                return False

        for d, up in zip(rows, await asyncio.gather(*(opens(d["page"]) for d in rows))):
            store.update_dm(d["id"], warning=FIXED if up else "", checked_at=marketing._iso(now))
    return len(rows)
