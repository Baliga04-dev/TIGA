"""The connection to the owner's Instagram account.

Interface:
  connect(store, token, now)    try the token the owner pasted, remember the account, say what it allows
  account(store) -> dict        who is connected ({} when nobody is)
  client(store)                 an `Instagram` to work with, or None
  keep_fresh(store, now)        renew the token before its 60 days are up
  lost(store, exc)              Instagram said the token is no good any more
  disconnect(store)

The token sits in its own file that only the owner's user can read, never in the database, a log or an answer to the
page. Tiga never sees the Instagram password.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
from ig_client import Instagram, InstagramError
from store import Store

_KEY = "instagram.account"
FIRST_REFRESH, REFRESH_EVERY = timedelta(hours=25), timedelta(days=7)   # Instagram won't renew a token younger than a day
LIFE = timedelta(days=60)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _token() -> str:
    try:
        return Path(config.INSTAGRAM_TOKEN_FILE).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _keep(token: str) -> None:
    path = Path(config.INSTAGRAM_TOKEN_FILE)
    fresh = path.with_name(path.name + ".new")
    fresh.unlink(missing_ok=True)
    with os.fdopen(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(token)
    os.replace(fresh, path)


def account(store: Store) -> dict:
    saved = store.get_value(_KEY, "")
    return json.loads(saved) if saved and _token() else {}


def client(store: Store) -> Instagram | None:
    who = account(store)
    return Instagram(_token()) if who and not who["broken"] else None


async def connect(store: Store, token: str, now: datetime) -> dict:
    token = re.sub(r"\s+", "", token)
    if token.startswith("EAA"):   # Facebook's and "Unified login" tokens work on another address, with another kind of app
        raise InstagramError("That token is from Meta's Facebook or Unified login setup. Tiga needs one from “API setup with Instagram login”.")
    if not re.fullmatch(r"[\w.|-]{30,1000}", token):
        raise InstagramError("That doesn't look like a token. Copy the whole line that Meta shows after Generate token.")
    instagram = Instagram(token)
    me = await instagram.me()
    who = {"id": str(me.get("user_id") or me.get("id") or ""), "app_id": str(me.get("id") or ""),
           "username": me.get("username", ""), "name": me.get("name", ""), "type": me.get("account_type", ""),
           "posts": me.get("media_count", 0), "followers": me.get("followers_count", 0), "broken": "",
           "connected_at": _iso(now), "refreshed_at": "", "expires_at": _iso(now + LIFE)}
    if not who["id"]:
        raise InstagramError("Instagram accepted the token but didn't say which account it is for.")
    try:
        await instagram.conversations(limit=1)
        who.update(reads=True, reads_error="")
    except InstagramError as exc:   # posting still works, so this isn't a reason to refuse
        who.update(reads=False, reads_error=str(exc))
    _keep(token)
    store.set_value(_KEY, json.dumps(who))
    store.audit("user", "instagram.connect", "instagram", who["username"])
    return who


async def keep_fresh(store: Store, now: datetime) -> None:
    who = account(store)
    if not who or who["broken"]:
        return
    due = (datetime.fromisoformat(who["refreshed_at"]) + REFRESH_EVERY if who["refreshed_at"]
           else datetime.fromisoformat(who["connected_at"]) + FIRST_REFRESH)
    if now < due:
        return
    got = await Instagram(_token()).refresh()
    if not got.get("access_token"):
        raise InstagramError("Instagram didn't give a new token.")
    _keep(got["access_token"])
    who.update(refreshed_at=_iso(now), expires_at=_iso(now + timedelta(seconds=int(got.get("expires_in") or LIFE.total_seconds()))))
    store.set_value(_KEY, json.dumps(who))


def lost(store: Store, exc: InstagramError) -> None:
    who = account(store)
    if who and not who["broken"]:
        who["broken"] = str(exc)
        store.set_value(_KEY, json.dumps(who))
        store.audit("system", "instagram.lost", "instagram", who["username"], str(exc))


def disconnect(store: Store) -> None:
    Path(config.INSTAGRAM_TOKEN_FILE).unlink(missing_ok=True)
    store.set_value(_KEY, "")
    store.audit("user", "instagram.disconnect", "instagram", "-")
