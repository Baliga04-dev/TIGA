"""What Tiga does on Instagram by itself, every few minutes, and the lines about it in the daily report.

Interface: `tick(store, now) -> {"done": [...], "errors": [...]}`, `report(store) -> lines`, `overview(store, now)`.

Nothing here posts or sends anything the owner hasn't approved: posts need their yes one version at a time, and the
only message Tiga sends by itself is the automatic first reply, which stays off until the owner switches it on.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

import ai
import ig_account
import ig_inbox
import ig_pictures
import ig_posts
import ig_writer
import instagram as shop_test
import marketing
import services
from ig_client import InstagramError
from store import Store

logger = logging.getLogger("tiga")
_one_at_a_time = asyncio.Lock()   # the page can ask for a check while the loop is in the middle of one


def first_name() -> str:
    return (marketing.owner_name() or "Adithya").split()[0]


def _writer(feature: str):
    complete = ai.completer()

    def write(system: str, user: str) -> str:
        with ai.using(feature):
            return complete(system, user)

    return write if complete else None


async def _draft(chat: dict, messages: list[dict]) -> str:
    try:
        return await asyncio.to_thread(ig_writer.answer, _writer("Instagram replies"), name=first_name(), messages=messages,
                                       finding=ig_inbox.finding(services.get_store(), chat["handle"]))
    except Exception as exc:   # no draft is fine: the message itself is what matters
        logger.warning("No draft for an Instagram message: %s", exc)
        return ""


def _guide() -> str:
    try:
        return services.get_skills().read("instagram")
    except KeyError:
        return ""


async def tick(store: Store, now: datetime) -> dict:
    async with _one_at_a_time:
        done, errors = [], []

        async def step(name: str, work):
            try:
                if result := await work():
                    done.append(name)
                return result
            except InstagramError as exc:
                if exc.token_gone:
                    ig_account.lost(store, exc)
                errors.append(f"{name}: {exc}")
            except Exception as exc:
                logger.exception("Instagram: %s failed; will retry", name)
                errors.append(f"{name}: {type(exc).__name__}")
            return None

        await step("looking at the shops' sites again", lambda: shop_test.look_again(store, now))
        await step("renewing the connection", lambda: ig_account.keep_fresh(store, now))
        if ig_account.client(store):
            await step("posting", lambda: ig_posts.publish_due(store, ig_account.client(store), ig_account.account(store), now))
        if ig_account.client(store) and ig_account.account(store)["reads"]:
            await step("reading messages", lambda: ig_inbox.check(store, ig_account.client(store), ig_account.account(store), now, _draft))
        if ig_account.client(store):
            await step("writing posts", lambda: asyncio.to_thread(ig_writer.top_up, store, _writer("Instagram posts"), _guide(), now, first_name()))
        return {"done": done, "errors": errors}


def overview(store: Store, now: datetime) -> dict:
    """Everything the page needs in one answer."""
    who, plan = ig_account.account(store), ig_posts.plan(store, now)
    posts = [{**{k: p[k] for k in ("id", "title", "colour", "cards", "caption", "status", "version", "link", "error", "posted_at")},
              "goes_out": plan[p["id"]].isoformat(timespec="minutes") if p["id"] in plan else ""} for p in store.list_ig_posts()]
    keep = ("username", "name", "type", "followers", "broken", "reads", "reads_error", "expires_at")
    return {"account": {k: who[k] for k in keep} if who else None, "posts": posts, "missing": ig_pictures.ready(),
            "chats": ig_inbox.chats(store, now), "auto": {k: v for k, v in ig_inbox.auto(store).items() if k != "since"}}


def report(store: Store, now: datetime) -> list[str]:
    """For the daily report. Nothing at all before the account is connected."""
    who = ig_account.account(store)
    if not who:
        return []
    if who["broken"]:
        return [f"@{who['username']} is disconnected ({who['broken']}). Paste a new token on the Instagram page."]
    waiting = sum(1 for c in ig_inbox.chats(store, now) if c["waiting"])
    counts = {s: len(store.list_ig_posts(s)) for s in ("posted", "approved", "draft", "failed")}
    return [f"Posts: {counts['posted']} up, {counts['approved']} approved and scheduled, {counts['draft']} for you to read",
            *([f"Posts that didn't go through: {counts['failed']}"] if counts["failed"] else []),
            f"Messages waiting for your answer: {waiting}"]
