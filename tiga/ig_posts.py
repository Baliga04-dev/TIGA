"""Posts on the owner's Instagram: written ahead, shown with their pictures, and posted only after a yes.

Interface:
  approve(store, picks) / take_back / skip / edit / posted_by_hand     what the owner decides; `picks` name the version they saw
  pictures(post) -> the JPEGs, the same ones every time    check(...) -> what is wrong with a post's words
  plan(store, now) -> {post id: when it goes out}
  publish_due(store, instagram, account, now) -> what happened, or None when nothing is due

The first three approved posts go out an hour apart, so a new profile isn't empty; after that one each Monday,
Wednesday and Friday evening. If the laptop was asleep then, it goes out when Tiga is next awake, between 8 AM and
10 PM. A post is never sent twice: when Instagram doesn't say whether it posted, Tiga looks at the profile first.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, time, timedelta, timezone
from functools import lru_cache
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo

import floor
import ig_pictures
import signboard
from ig_client import Instagram, InstagramError
from ig_pictures import PictureError
from store import Store, TransitionError

IST = ZoneInfo("Asia/Kolkata")
WEEKDAYS, SLOT = (0, 2, 4), time(18, 30)
FIRST, FIRST_GAP = 3, timedelta(hours=1)
AWAKE = (8, 22)
CAPTION_LIMIT, CARDS_LIMIT = 2200, 10
WAIT_AFTER_TROUBLE = timedelta(hours=1)
UNCLEAR = timedelta(minutes=10)   # how long Instagram gets to finish a post it never confirmed
_RETRY_KEY = "instagram.post_again_after"
_sleep = asyncio.sleep


class PostError(ValueError):
    """A step the owner asked for that can't be done, with the reason."""


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------------------------------- the words and pictures
def check(*, colour: str, cards: list[dict], caption: str) -> list[str]:
    out = [] if colour in signboard.COLOURS else [f"the colour must be one of: {', '.join(signboard.COLOURS)}"]
    if not 1 <= len(cards) <= CARDS_LIMIT:
        out.append(f"a post has 1 to {CARDS_LIMIT} pictures")
    for card in cards:
        out += signboard.problems(card)
    if not caption.strip():
        out.append("the post has no text")
    if len(caption) > CAPTION_LIMIT:
        out.append(f"the text is longer than Instagram's {CAPTION_LIMIT} characters")
    return out


def pictures(post: dict) -> list[bytes]:
    return list(_draw(json.dumps(post["cards"], sort_keys=True), post["colour"]))


@lru_cache(maxsize=24)
def _draw(cards: str, colour: str) -> tuple[bytes, ...]:
    cards = json.loads(cards)
    return tuple(signboard.draw(card, colour, n, len(cards)) for n, card in enumerate(cards, 1))


def in_words(card: dict) -> str:
    """What a picture says, for people who can't see it."""
    parts = [card["head"], *card.get("rows", []), card.get("body", "")]
    if card["kind"] == "browser":
        parts.append(f"A browser at {card.get('address', 'yourshop.in')} shows: {card.get('says', '')}")
    if card["kind"] == "phone":
        parts.append("Next to the words, a phone shows a shop's web page.")
    return "A painted shop board. " + " ".join(" ".join(p.split()).rstrip(".") + "." for p in parts if p.strip())


# ------------------------------------------------------------------------------------------------ the owner's yes
def approve(store: Store, picks: list[dict]) -> int:
    """`picks`: [{id, version}] as shown on the page. A post whose words changed since is left as a draft."""
    done = 0
    for pick in picks:
        try:
            store.move_ig_post(pick["id"], "approved", actor="user", version=pick["version"], error="")
            done += 1
        except (TransitionError, KeyError):
            continue
    if picks and not done:
        raise PostError("Those posts changed in the meantime. Look at them again.")
    return done


def _move(store: Store, post_id: int, status: str) -> dict:
    try:
        return store.move_ig_post(post_id, status, actor="user", error="")
    except KeyError as exc:
        raise PostError("That post isn't there any more.") from exc
    except TransitionError as exc:
        raise PostError("It's too late for that: this post is already on its way or up.") from exc


def take_back(store: Store, post_id: int) -> dict:
    return _move(store, post_id, "draft")


def skip(store: Store, post_id: int) -> dict:
    return _move(store, post_id, "skipped")


def posted_by_hand(store: Store, post_id: int, now: datetime) -> dict:
    """The owner put it up from the app, so Tiga must not post it again."""
    if store.list_ig_posts("publishing"):
        raise PostError("Tiga is posting right now. Try again in a minute.")
    try:
        return store.move_ig_post(post_id, "posted", actor="user", posted_at=_iso(now), error="")
    except (KeyError, TransitionError) as exc:
        raise PostError("That post can't be marked as posted.") from exc


def edit(store: Store, post_id: int, *, cards: list[dict], caption: str) -> dict:
    try:
        post = store.get_ig_post(post_id)
    except KeyError as exc:
        raise PostError("That post isn't there any more.") from exc
    if wrong := check(colour=post["colour"], cards=cards, caption=caption):
        raise PostError("; ".join(wrong).capitalize() + ".")
    try:
        return store.edit_ig_post(post_id, title=post["title"], colour=post["colour"], cards=cards, caption=caption.strip())
    except TransitionError as exc:
        raise PostError("Take the post back first, then change it.") from exc


# ---------------------------------------------------------------------------------------------------- when
def _awake(at: datetime) -> datetime:
    local = at.astimezone(IST)
    if local.hour < AWAKE[0]:
        return local.replace(hour=AWAKE[0], minute=0, second=0, microsecond=0)
    if local.hour >= AWAKE[1]:
        return (local + timedelta(days=1)).replace(hour=AWAKE[0], minute=0, second=0, microsecond=0)
    return local


def _after(last: datetime | None, already: int, now: datetime) -> datetime:
    if last is None:
        return _awake(now)
    if already < FIRST:
        return _awake(max(last + FIRST_GAP, now))
    day = last.astimezone(IST).date() + timedelta(days=1)
    while day.weekday() not in WEEKDAYS:
        day += timedelta(days=1)
    return _awake(max(datetime.combine(day, SLOT, IST), now))


def plan(store: Store, now: datetime) -> dict[int, datetime]:
    posted = [datetime.fromisoformat(p["posted_at"]) for p in store.list_ig_posts("posted")]
    last, already, out = max(posted, default=None), len(posted), {}
    for post in store.list_ig_posts("approved"):
        last = out[post["id"]] = _after(last, already, now)
        already += 1
    return out


# ------------------------------------------------------------------------------------------------- posting
async def publish_due(store: Store, instagram: Instagram, account: dict, now: datetime,
                      put: Callable[[list[bytes]], Awaitable[list[list[str]]]] = ig_pictures.put) -> dict | None:
    for post in store.list_ig_posts("publishing"):
        await _settle(store, instagram, post, now)
    if store.list_ig_posts("publishing") or store.get_value(_RETRY_KEY, "") > _iso(now):
        return None
    due = [post_id for post_id, at in plan(store, now).items() if at <= now]
    if not due:
        return None
    post = store.get_ig_post(due[0])
    with floor.at_desk(store, "mailer", f"Posting “{post['title']}” on Instagram") as shift:
        try:
            post = await _publish(store, instagram, account["id"], post, now, put)
        except (InstagramError, PictureError) as exc:   # nothing went up
            if isinstance(exc, InstagramError) and exc.token_gone:
                raise
            if isinstance(exc, InstagramError) and exc.certain and exc.code:
                post = store.move_ig_post(post["id"], "failed", actor="mailer", error=str(exc))
            else:   # no internet, or GitHub had trouble: it stays approved and is tried again
                store.set_value(_RETRY_KEY, _iso(now + WAIT_AFTER_TROUBLE))
                post = store.note_ig_post(post["id"], error=str(exc))
            shift.failed(f"Couldn't post “{post['title']}”: {exc}")
            return post
        if post["status"] == "posted":
            shift.did(f"Posted “{post['title']}” on Instagram")
        elif post["status"] == "publishing":
            shift.failed(f"Instagram didn't confirm “{post['title']}”, so I'll look at the profile before anything else")
        else:
            shift.did(f"Instagram is still preparing “{post['title']}”")
    return post


async def _publish(store: Store, instagram: Instagram, account: str, post: dict, now: datetime, put) -> dict:
    container = post["container"]
    if container and await instagram.readiness(container) in ("ERROR", "EXPIRED"):
        container = ""
    if not container:
        addresses = await put(await asyncio.to_thread(pictures, post))
        container = await _hand_over(instagram, account, post, addresses)
        store.note_ig_post(post["id"], container=container)
    for _ in range(10):
        state = await instagram.readiness(container)
        if state != "IN_PROGRESS":
            break
        await _sleep(6)
    if state == "IN_PROGRESS":
        return store.get_ig_post(post["id"])   # the next round picks it up where it was
    if state not in ("FINISHED", ""):
        store.note_ig_post(post["id"], container="")
        raise InstagramError("Instagram couldn't use the pictures.", code=-1)
    store.move_ig_post(post["id"], "publishing", actor="mailer", version=post["version"], error="")
    try:
        media = await instagram.publish(account, container)
    except InstagramError as exc:
        if not exc.certain:
            return store.get_ig_post(post["id"])
        store.move_ig_post(post["id"], "approved", actor="mailer")
        raise
    try:
        link = await instagram.permalink(media)
    except InstagramError:   # it is up; only its address is missing
        link = ""
    return store.move_ig_post(post["id"], "posted", actor="mailer", media=media, link=link, posted_at=_iso(now))


async def _hand_over(instagram: Instagram, account: str, post: dict, addresses: list[list[str]]) -> str:
    async def one(tries: list[str], card: dict, **kwargs) -> str:
        for i, url in enumerate(tries):
            try:
                return await instagram.picture(account, url, alt=in_words(card)[:1000], **kwargs)
            except InstagramError as exc:
                if not exc.cant_fetch or i == len(tries) - 1:
                    raise
        raise PictureError("There was no address to fetch the picture from.")

    if len(post["cards"]) == 1:
        return await one(addresses[0], post["cards"][0], caption=post["caption"])
    children = [await one(tries, card, in_carousel=True) for tries, card in zip(addresses, post["cards"])]
    return await instagram.carousel(account, children, caption=post["caption"])


async def _settle(store: Store, instagram: Instagram, post: dict, now: datetime) -> None:
    """Instagram never said whether this one went up. Look at the profile, then at what became of it."""
    known = {p["media"] for p in store.list_ig_posts("posted")}
    for up in await instagram.recent():
        if up["id"] not in known and (up.get("caption") or "").strip() == post["caption"].strip():
            store.move_ig_post(post["id"], "posted", actor="mailer", media=up["id"], link=up.get("permalink", ""), posted_at=_iso(now))
            return
    if now - datetime.fromisoformat(post["updated_at"]) < UNCLEAR:
        return
    state = await instagram.readiness(post["container"])
    if state == "PUBLISHED":
        store.move_ig_post(post["id"], "posted", actor="mailer", posted_at=_iso(now))
    elif state == "FINISHED":   # ready, and still not published
        store.move_ig_post(post["id"], "approved", actor="mailer")
    elif state in ("ERROR", "EXPIRED"):
        store.move_ig_post(post["id"], "failed", actor="mailer", container="", error="Instagram dropped this post before it went up.")
