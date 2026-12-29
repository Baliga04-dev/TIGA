"""Puts a post's pictures where Instagram can fetch them.

Interface: `put(pictures) -> for each picture, the addresses to try`, `PictureError`, `repository()`.

Instagram doesn't take a picture from Tiga: it downloads it from a public address. So an approved post's pictures go
into the owner's public website repository, on a branch of their own (`BRANCH`). The website is built from another
branch, so nothing on the site changes. A picture's name is a hash of the picture, so the same one is only sent once.
"""
from __future__ import annotations

import base64
import hashlib
from urllib.parse import urlparse

import httpx

import config

BRANCH = "instagram-pictures"
_API = "https://api.github.com"


class PictureError(RuntimeError):
    pass


def repository() -> str:
    """owner/name. The website's own repository, unless tiga/.env names another public one."""
    if config.INSTAGRAM_PICTURES_REPO:
        return config.INSTAGRAM_PICTURES_REPO
    host = urlparse(config.PORTFOLIO_URL).hostname or ""
    return f"{host.removesuffix('.github.io')}/{host}" if host.endswith(".github.io") else ""


def ready() -> str:
    """What is missing before pictures can go out, or ''."""
    if not repository():
        return "Tiga has nowhere public to put the pictures. Set TIGA_INSTAGRAM_PICTURES_REPO in tiga/.env."
    return "" if config.GITHUB_TOKEN else "Tiga needs GITHUB_TOKEN in tiga/.env to put the pictures on GitHub."


async def put(pictures: list[bytes]) -> list[list[str]]:
    if missing := ready():
        raise PictureError(missing)
    repo, out = repository(), []
    headers = {"Authorization": f"Bearer {config.GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
    try:
        async with httpx.AsyncClient(timeout=60, headers=headers) as http:
            await _branch(http, repo)
            for picture in pictures:
                path = f"ig/{hashlib.sha256(picture).hexdigest()[:24]}.jpg"
                file = f"{_API}/repos/{repo}/contents/{path}"
                if (await http.get(file, params={"ref": BRANCH})).status_code == 404:
                    _ok(await http.put(file, json={"message": "Picture for an Instagram post", "branch": BRANCH,
                                                   "content": base64.b64encode(picture).decode()}))
                out.append([f"https://raw.githubusercontent.com/{repo}/{BRANCH}/{path}",
                            f"https://cdn.jsdelivr.net/gh/{repo}@{BRANCH}/{path}"])
    except httpx.HTTPError as exc:
        raise PictureError(f"Couldn't reach GitHub ({type(exc).__name__}).") from exc
    return out


async def _branch(http: httpx.AsyncClient, repo: str) -> None:
    if (await http.get(f"{_API}/repos/{repo}/branches/{BRANCH}")).status_code != 404:
        return
    main = _ok(await http.get(f"{_API}/repos/{repo}"))["default_branch"]
    top = _ok(await http.get(f"{_API}/repos/{repo}/branches/{main}"))["commit"]["sha"]
    _ok(await http.post(f"{_API}/repos/{repo}/git/refs", json={"ref": f"refs/heads/{BRANCH}", "sha": top}))


def _ok(response: httpx.Response) -> dict:
    if response.status_code >= 400:
        try:
            why = response.json().get("message", "")
        except ValueError:
            why = ""
        raise PictureError(f"GitHub refused the picture: {why or response.status_code}")
    return response.json()
