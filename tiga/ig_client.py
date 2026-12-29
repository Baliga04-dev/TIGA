"""Instagram's official API, and the only code that talks to it.

Interface: `Instagram(token)` with one method per thing Tiga does: `me`, `refresh`, `picture`, `carousel`,
`readiness`, `publish`, `recent`, `permalink`, `conversations`, `message_ids`, `message`, `send`.

This is the "Instagram API with Instagram Login": it works for the owner's own professional account, needs no Facebook
Page, and has no way to write to someone who hasn't written first. Every failure is an `InstagramError`. `certain`
says whether Instagram answered no (nothing happened) or whether nobody knows (a timeout, a server error): anything
that posts or sends must not be repeated blindly after an uncertain one. The token never appears in an error or a log.
"""
from __future__ import annotations

import logging

import httpx

HOST = "https://graph.instagram.com"
VERSION = "v27.0"
MESSAGE_BYTES = 1000   # Instagram's own limit for one message
EXPIRED = 190          # the token was revoked, or 60 days went by
CANT_FETCH = {9004, 2207052}   # Instagram couldn't download the picture from its address
_TIMEOUT = 30

logging.getLogger("httpx").setLevel(logging.WARNING)   # httpx logs whole addresses, and reading sends the token in one


class InstagramError(RuntimeError):
    def __init__(self, message: str, *, code: int = 0, subcode: int = 0, certain: bool = True):
        super().__init__(message)
        self.code, self.subcode, self.certain = code, subcode, certain

    @property
    def token_gone(self) -> bool:
        return self.code == EXPIRED

    @property
    def cant_fetch(self) -> bool:
        return self.code in CANT_FETCH or self.subcode in CANT_FETCH


class Instagram:
    def __init__(self, token: str):
        self._token = token

    # ------------------------------------------------------------------------------------------ the account
    async def me(self) -> dict:
        """user_id, username, name, account_type, profile_picture_url, followers_count, media_count."""
        got = await self._get("me", fields="user_id,username,name,account_type,profile_picture_url,followers_count,media_count")
        data = got.get("data")   # the reference shows a list here, the live answer is flat
        return data[0] if isinstance(data, list) and data else got

    async def refresh(self) -> dict:
        """A new 60 days: {access_token, expires_in}. Refused for a token younger than a day."""
        return await self._call("GET", f"{HOST}/refresh_access_token",
                                params={"grant_type": "ig_refresh_token", "access_token": self._token})

    # -------------------------------------------------------------------------------------------- posting
    async def picture(self, account: str, url: str, *, caption: str = "", alt: str = "", in_carousel: bool = False) -> str:
        """Hand Instagram one picture. Nothing shows until `publish`."""
        data = {"image_url": url, "alt_text": alt, **({"is_carousel_item": "true"} if in_carousel else {"caption": caption})}
        return (await self._post(f"{account}/media", data=data))["id"]

    async def carousel(self, account: str, children: list[str], *, caption: str) -> str:
        return (await self._post(f"{account}/media", data={"media_type": "CAROUSEL", "children": ",".join(children),
                                                           "caption": caption}))["id"]

    async def readiness(self, container: str) -> str:
        """IN_PROGRESS, FINISHED (ready to publish), PUBLISHED, ERROR or EXPIRED."""
        return (await self._get(container, fields="status_code")).get("status_code", "")

    async def publish(self, account: str, container: str) -> str:
        return (await self._post(f"{account}/media_publish", data={"creation_id": container}))["id"]

    async def recent(self) -> list[dict]:
        return (await self._get("me/media", fields="id,caption,permalink,timestamp", limit="10")).get("data", [])

    async def permalink(self, media: str) -> str:
        return (await self._get(media, fields="permalink")).get("permalink", "")

    # ------------------------------------------------------------------------------------------- messages
    async def conversations(self, limit: int = 25) -> list[dict]:
        """Newest first: {id, updated_time}. Not every answer carries the time."""
        return (await self._get("me/conversations", platform="instagram", fields="id,updated_time", limit=str(limit))).get("data", [])

    async def message_ids(self, conversation: str) -> tuple[list[dict], bool]:
        """({id, created_time} newest first, whether that is the whole conversation)."""
        page = (await self._get(conversation, fields="messages")).get("messages", {})
        return page.get("data", []), not page.get("paging", {}).get("next")

    async def message(self, message_id: str) -> dict:
        return await self._get(message_id, fields="id,created_time,from,to,message")

    async def send(self, account: str, person: str, text: str) -> str:
        """Answer someone who wrote first (Instagram refuses anything else, and anything a day after they wrote)."""
        got = await self._post(f"{account}/messages", json={"recipient": {"id": person}, "message": {"text": text}})
        return got.get("message_id", "")

    # ------------------------------------------------------------------------------------------- the wire
    async def _get(self, path: str, **params) -> dict:
        return await self._call("GET", f"{HOST}/{VERSION}/{path}", params={**params, "access_token": self._token})

    async def _post(self, path: str, **body) -> dict:
        return await self._call("POST", f"{HOST}/{VERSION}/{path}", headers={"Authorization": f"Bearer {self._token}"}, **body)

    async def _call(self, method: str, url: str, **kwargs) -> dict:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as http:
                response = await http.request(method, url, **kwargs)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise InstagramError("Couldn't reach Instagram. Is the internet on?") from exc
        except httpx.HTTPError as exc:   # it may have arrived: the answer is what got lost
            raise InstagramError("Instagram didn't answer in time.", certain=False) from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.status_code < 400 and "error" not in body:
            return body
        error = body.get("error") if isinstance(body.get("error"), dict) else {}
        words = error.get("error_user_msg") or error.get("message") or f"Instagram answered with error {response.status_code}."
        raise InstagramError(str(words).replace(self._token, "[token]")[:400], code=int(error.get("code") or 0),
                             subcode=int(error.get("error_subcode") or 0), certain=response.status_code < 500)
