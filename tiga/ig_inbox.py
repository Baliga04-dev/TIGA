"""Messages people send the owner on Instagram: read, answered with one tap, and never started by Tiga.

Interface:
  check(store, instagram, account, now, draft=) -> {"new", "auto"}   read what's new, send the automatic reply where it applies
  send(store, instagram, account, chat_id, text, now)                the owner's own answer
  chats(store, now) -> the list as the page shows it                 close(store, chat_id)
  auto(store) / set_auto(store, on=, text=, now=)                    the automatic first reply, off until the owner turns it on
  purge(store, now) -> how many old chats were deleted

Instagram only lets Tiga answer someone who wrote first, within a day of their last message. After that the owner
answers in the app. The automatic reply says that it is automatic, goes out once per person, and only to someone who
started the chat after it was switched on: never to a shop the owner wrote to first.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

import floor
import instagram as shop_test
import marketing
from ig_client import MESSAGE_BYTES, Instagram
from ig_client import InstagramError as ApiError
from mailer import _classify
from store import Store

WINDOW = timedelta(hours=24)
KEEP = timedelta(days=180)
INSTANT = timedelta(seconds=20)
BUSY = {4, 17, 32, 613}   # Instagram's codes for "too many requests"
NEWEST = 20   # Instagram gives the words of only the last twenty messages in a chat
_AUTO_KEY = "instagram.auto"
_NO = ("unsubscribed", "declined")
_NO_WORDS = "(a photo or something else that only shows in Instagram)"
AUTO_TEXT = ("This is an automatic reply, just to say your message has arrived. I read every message myself and I'll answer you "
             "here. If it's about your website, send me its address and I can look before I write back. Adithya")
_sleep = asyncio.sleep


class InboxError(ValueError):
    """An answer that can't go out, with the reason."""


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _when(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text) if text else None
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------- reading
async def check(store: Store, instagram: Instagram, account: dict, now: datetime,
                draft: Callable[[dict, list[dict]], Awaitable[str]] | None = None) -> dict:
    known = {c["id"]: c for c in store.list_ig_chats()}
    new = sent = 0
    for conversation in await instagram.conversations():
        chat_id, stamp = conversation["id"], conversation.get("updated_time", "")
        old = (moment := _when(stamp)) is not None and now - moment > KEEP
        if old or stamp and known.get(chat_id, {}).get("seen") == stamp or store.is_suppressed(f"igchat:{chat_id}"):
            continue
        fresh = await _read(store, instagram, account, chat_id, stamp, now)
        if not fresh:
            continue
        new += len(fresh)
        chat = store.get_ig_chat(chat_id)
        words = " ".join(m["text"] for m in fresh)
        verdict = None if _instant(store.list_ig_messages(chat_id), fresh) else _classify("", words)
        _tell_the_test(store, chat, fresh, verdict)
        if verdict not in (*_NO, None):
            store.add_reminder(f"@{chat['handle']} wrote on Instagram: “{words[:80]}”. The answer waits on Tiga's Instagram page.", _iso(now))
        if await _auto_reply(store, instagram, account, chat, verdict, now):
            sent += 1
        if draft and verdict not in (*_NO, None):
            store.save_ig_chat(chat_id, draft=await draft(store.get_ig_chat(chat_id), store.list_ig_messages(chat_id)))
    if new:
        with floor.at_desk(store, "mailer", "Reading your Instagram messages") as shift:
            shift.did(f"Read {floor.count(new, 'new Instagram message')}" + (f" and sent {floor.count(sent, 'automatic reply', 'automatic replies')}" if sent else ""))
    return {"new": new, "auto": sent}


def _instant(messages: list[dict], fresh: list[dict]) -> bool:
    """A shop's own automatic answer: nobody reads a message and answers it within seconds."""
    ours = [m["at"] for m in messages if m["direction"] != "in" and m["at"] <= fresh[0]["at"]]
    return len(fresh) == 1 and bool(ours) and datetime.fromisoformat(fresh[0]["at"]) - datetime.fromisoformat(max(ours)) < INSTANT


async def _read(store: Store, instagram: Instagram, account: dict, chat_id: str, stamp: str, now: datetime) -> list[dict]:
    """Save what isn't saved yet. Returns their new messages, oldest first."""
    ids, whole = await instagram.message_ids(chat_id)
    saved = store.list_ig_messages(chat_id)
    have, automatic = {m["id"] for m in saved}, {m["text"] for m in saved if m["direction"] == "auto"}
    me, fresh, person, handle = {account["id"], account.get("app_id")}, [], "", ""
    unread = [m["id"] for m in ids[:NEWEST] if m["id"] not in have]
    rows = []
    for message_id in unread:
        await _sleep(0.5)   # Instagram allows two of these a second
        try:
            m = await instagram.message(message_id)
        except ApiError as exc:
            if not exc.certain or exc.token_gone or exc.code in BUSY:
                raise
            continue   # deleted by whoever sent it
        sender, to = m.get("from") or {}, ((m.get("to") or {}).get("data") or [{}])[0]
        mine = sender.get("id") in me or sender.get("username") == account["username"]
        other = to if mine else sender
        person, handle = other.get("id") or person, other.get("username") or handle
        text, at = m.get("message") or _NO_WORDS, _when(m.get("created_time", ""))
        rows.append({"id": message_id, "direction": "in" if not mine else "auto" if text in automatic else "out", "text": text,
                     "at": _iso(at or now)})
    if not rows or not person:
        if saved:
            store.save_ig_chat(chat_id, seen=stamp)
        return []
    rows.sort(key=lambda r: r["at"])
    if not saved:   # who began is only certain when the whole chat was read
        store.save_ig_chat(chat_id, person=person, handle=handle,
                           they_began=int(whole and len(ids) == len(rows) and rows[0]["direction"] == "in"))
    for r in rows:
        store.add_ig_message(chat_id, r["id"], direction=r["direction"], text=r["text"], at=r["at"])
        if r["direction"] == "in":
            fresh.append(r)
    everything = store.list_ig_messages(chat_id)
    last = lambda direction: max((m["at"] for m in everything if m["direction"] == direction), default="")
    store.save_ig_chat(chat_id, person=person, handle=handle, seen=stamp, last_in_at=last("in"), last_out_at=last("out"),
                       **({"closed": 0, "draft": ""} if fresh else {}))
    return fresh


def _tell_the_test(store: Store, chat: dict, fresh: list[dict], verdict: str | None) -> None:
    """A shop from the twenty answered: the test counts it, and a no is kept for good."""
    dm = _shop(store, chat["handle"])
    first_out = next((m["at"] for m in store.list_ig_messages(chat["id"]) if m["direction"] == "out"), "")
    if dm is None or dm["status"] == "skipped" or verdict is None:
        return
    try:
        if dm["status"] == shop_test.OPEN and first_out:
            shop_test.mark(store, dm["id"], "sent", datetime.fromisoformat(first_out))
        outcome = "declined" if verdict in _NO else "interested" if verdict == "interested" else "replied"
        if store.get_dm(dm["id"])["status"] in ("sent", "replied"):
            shop_test.mark(store, dm["id"], outcome, datetime.fromisoformat(fresh[-1]["at"]))
    except (shop_test.InstagramError, marketing.MarketingError):   # the owner already said what happened
        pass


def _shop(store: Store, handle: str) -> dict | None:
    return next((d for d in store.list_dms() if handle and d["handle"].lower() == handle.lower()), None)


def finding(store: Store, handle: str) -> str:
    return (_shop(store, handle) or {}).get("finding", "")


# ------------------------------------------------------------------------------------- the automatic first reply
def auto(store: Store) -> dict:
    return {"on": False, "text": AUTO_TEXT, "since": "", **json.loads(store.get_value(_AUTO_KEY, "") or "{}")}


def set_auto(store: Store, *, on: bool, text: str, now: datetime) -> dict:
    text = _fits(text)
    if "automatic" not in text.lower():
        raise InboxError("Keep the word “automatic” in it, so people know a person hasn't read their message yet.")
    before = auto(store)
    settings = {"on": on, "text": text, "since": before["since"] if on and before["on"] else _iso(now) if on else ""}
    store.set_value(_AUTO_KEY, json.dumps(settings))
    store.audit("user", "instagram.auto", "instagram", "-", "on" if on else "off")
    return settings


async def _auto_reply(store: Store, instagram: Instagram, account: dict, chat: dict, verdict: str | None, now: datetime) -> bool:
    settings, messages = auto(store), store.list_ig_messages(chat["id"])
    if (not settings["on"] or not chat["they_began"] or chat["auto_at"] or verdict in (*_NO, None) or _shop(store, chat["handle"])
            or any(m["direction"] != "in" for m in messages) or messages[0]["at"] < settings["since"]
            or now - datetime.fromisoformat(chat["last_in_at"]) >= WINDOW):
        return False
    if not store.claim_ig_auto_reply(chat["id"], _iso(now)):
        return False
    try:
        await instagram.send(account["id"], chat["person"], settings["text"])
    except ApiError as exc:   # claimed all the same: better none than two
        store.audit("mailer", "instagram.auto_failed", "ig_chat", chat["id"], str(exc))
        if exc.token_gone:
            raise
        return False
    store.add_ig_message(chat["id"], f"tiga:{uuid.uuid4().hex}", direction="auto", text=settings["text"], at=_iso(now))
    store.audit("mailer", "instagram.auto_reply", "ig_chat", chat["id"])
    return True


# ------------------------------------------------------------------------------------------- the owner's answer
def _fits(text: str) -> str:
    text = text.strip()
    if not text:
        raise InboxError("Write the message first.")
    if len(text.encode()) > MESSAGE_BYTES:
        raise InboxError("That's longer than one Instagram message can be. Shorten it a little.")
    return text


async def send(store: Store, instagram: Instagram, account: dict, chat_id: str, text: str, now: datetime) -> dict:
    try:
        chat = store.get_ig_chat(chat_id)
    except KeyError as exc:
        raise InboxError("That chat isn't here any more.") from exc
    text, wrote = _fits(text), _when(chat["last_in_at"])
    if wrote is None or now - wrote >= WINDOW:
        raise InboxError("More than a day has passed since they wrote, so Instagram won't take an answer from Tiga. Copy it and send it in the chat.")
    once = f"{chat_id}:{chat['last_in_at']}:{hashlib.sha256(text.encode()).hexdigest()[:16]}"
    if not store.claim_job("instagram_answer", once):
        raise InboxError("You already sent exactly that.")
    try:
        await instagram.send(account["id"], chat["person"], text)
    except ApiError as exc:
        if exc.certain:
            store.release_job("instagram_answer", once)
            raise
        raise InboxError("Instagram didn't say whether it went. Look in the chat before you send it again.") from exc
    store.add_ig_message(chat_id, f"tiga:{uuid.uuid4().hex}", direction="out", text=text, at=_iso(now))
    store.audit("user", "instagram.answer", "ig_chat", chat_id)
    return store.save_ig_chat(chat_id, last_out_at=_iso(now), draft="")


def close(store: Store, chat_id: str) -> None:
    """Answered in the app, or nothing to say. It comes back when they write again."""
    try:
        store.get_ig_chat(chat_id)
    except KeyError as exc:
        raise InboxError("That chat isn't here any more.") from exc
    store.save_ig_chat(chat_id, closed=1, draft="")


def chats(store: Store, now: datetime) -> list[dict]:
    """Waiting for an answer first, the longest wait on top, then the rest, newest first."""
    out = []
    for c in store.list_ig_chats():
        wrote = _when(c["last_in_at"])
        waiting = bool(wrote) and not c["closed"] and c["last_in_at"] > c["last_out_at"]
        out.append({"id": c["id"], "handle": c["handle"], "waiting": waiting, "draft": c["draft"], "last_in_at": c["last_in_at"],
                    "until": _iso(wrote + WINDOW) if waiting and now - wrote < WINDOW else "", "finding": finding(store, c["handle"]),
                    "url": f"https://ig.me/m/{c['handle']}",
                    "messages": [{k: m[k] for k in ("id", "direction", "text", "at")} for m in store.list_ig_messages(c["id"])][-12:]})
    return sorted((c for c in out if c["waiting"]), key=lambda c: c["last_in_at"]) + [c for c in out if not c["waiting"]]


def purge(store: Store, now: datetime) -> int:
    cutoff = _iso(now - KEEP)
    return store.delete_ig_chats([c["id"] for c in store.list_ig_chats() if max(c["last_in_at"], c["last_out_at"]) < cutoff])
