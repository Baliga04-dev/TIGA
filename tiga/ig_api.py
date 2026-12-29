"""Routes for the Instagram page: the connection, the posts and their pictures, messages, and the automatic reply.

Only this PC reaches them: main.py lets other devices on the Wi-Fi reach the phone's routes and nothing else.
"""
from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

import ig_account
import ig_desk
import ig_inbox
import ig_posts
import marketing
import services
import signboard
from ig_client import InstagramError
from ig_inbox import InboxError
from ig_posts import PostError

router = APIRouter(prefix="/api/instagram")


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class TokenIn(_In):
    token: str = Field(min_length=1, max_length=2000)


class Pick(_In):
    id: int
    version: int


class PicksIn(_In):
    picks: list[Pick] = Field(min_length=1, max_length=50)


class PostIn(_In):
    cards: list[dict] = Field(min_length=1, max_length=ig_posts.CARDS_LIMIT)
    caption: str = Field(max_length=5000)


class TextIn(_In):
    text: str = Field(default="", max_length=2000)


class AutoIn(TextIn):
    on: bool


def _all(**extra) -> dict:
    return {"ok": True, **ig_desk.overview(services.get_store(), marketing.now()), **extra}


def _refuse(exc: Exception) -> dict:
    return {"ok": False, "error": str(exc)}


@router.get("")
def overview() -> dict:
    return _all()


# --- the connection -----------------------------------------------------------------------------------------
@router.post("/connect")
async def connect(body: TokenIn) -> dict:
    try:
        await ig_account.connect(services.get_store(), body.token, marketing.now())
    except InstagramError as exc:
        return _refuse(exc)
    return _all()


@router.post("/disconnect")
def disconnect() -> dict:
    ig_account.disconnect(services.get_store())
    return _all()


@router.post("/check")
async def check() -> dict:
    """Do now what the loop does every few minutes."""
    result = await ig_desk.tick(services.get_store(), marketing.now())
    return {"ok": False, "error": result["errors"][0]} if result["errors"] else _all()


# --- posts ----------------------------------------------------------------------------------------------------
@router.post("/posts/approve")
def approve(body: PicksIn) -> dict:
    try:
        done = ig_posts.approve(services.get_store(), [p.model_dump() for p in body.picks])
    except PostError as exc:
        return _refuse(exc)
    return _all(approved=done)


@router.post("/posts/{post_id}/{step}")
def decide(post_id: int, step: str) -> dict:
    steps = {"back": ig_posts.take_back, "skip": ig_posts.skip,
             "posted": lambda store, i: ig_posts.posted_by_hand(store, i, marketing.now())}
    if step not in steps:
        return {"ok": False, "error": "There is no such step."}
    try:
        steps[step](services.get_store(), post_id)
    except PostError as exc:
        return _refuse(exc)
    return _all()


@router.put("/posts/{post_id}")
def edit(post_id: int, body: PostIn) -> dict:
    try:
        ig_posts.edit(services.get_store(), post_id, cards=body.cards, caption=body.caption)
    except PostError as exc:
        return _refuse(exc)
    return _all()


@router.get("/posts/{post_id}/picture/{n}")
def picture(post_id: int, n: int) -> Response:
    """The very bytes that would be posted. The page adds the version to the address, so it may be kept."""
    try:
        jpeg = ig_posts.pictures(services.get_store().get_ig_post(post_id))[n - 1 if n > 0 else 10_000]
    except (KeyError, IndexError):
        return Response(status_code=404)
    except ImportError:
        return Response("Pillow isn't installed: run pip install -r requirements.txt in tiga/.", status_code=503)
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/profile-picture")
def profile_picture() -> Response:
    return Response(signboard.profile_picture(), media_type="image/jpeg",
                    headers={"Content-Disposition": 'attachment; filename="instagram-profile-picture.jpg"'})


# --- messages ---------------------------------------------------------------------------------------------------
@router.post("/chats/{chat_id}/send")
async def send(chat_id: str, body: TextIn) -> dict:
    store = services.get_store()
    instagram = ig_account.client(store)
    if instagram is None:
        return {"ok": False, "error": "Instagram isn't connected."}
    try:
        await ig_inbox.send(store, instagram, ig_account.account(store), chat_id, body.text, marketing.now())
    except (InboxError, InstagramError) as exc:
        return _refuse(exc)
    return _all()


@router.post("/chats/{chat_id}/close")
def close(chat_id: str) -> dict:
    try:
        ig_inbox.close(services.get_store(), chat_id)
    except InboxError as exc:
        return _refuse(exc)
    return _all()


@router.put("/auto")
def auto(body: AutoIn) -> dict:
    try:
        ig_inbox.set_auto(services.get_store(), on=body.on, text=body.text, now=marketing.now())
    except InboxError as exc:
        return _refuse(exc)
    return _all()
