"""What a visitor can see is wrong on a shop's own website, each point with the exact words that prove it.

Interface: `await look(url, *, year, problems=()) -> Look`. `Look.facts` is strongest first; every `Fact.say` is a
true sentence said to the owner ("Your opening hours read ..."), and `Fact.quote` is on the page word for word.
Reads the homepage and up to four of its own pages, follows robots.txt, and never raises for a site that won't open.

It reads more pages than `sitecheck.inspect` (which finds and scores prospects) because a mail makes a claim to the
owner's face: "no phone number on your site" must hold for the contact page too, not only for the homepage.
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

import sitecheck

MAX_PAGES, MAX_LINKS, RETRY_SECONDS = 5, 12, 3
ENOUGH_TEXT = 300   # less than this is a page drawn by scripts: what is missing from it can't be claimed
_ORDER = ("hours", "template_text", "broken_link", "site_down", "no_https", "not_mobile", "no_phone", "old_year",
          "slow", "no_area")
_PAGES = ("contact", "service", "menu", "about", "room", "price", "treatment", "product")
_REFUSED = {401, 403, 406, 429, 503}   # the site turned a robot away: it may be fine for people
_TEMPLATE = re.compile(
    r"lorem ipsum|just another wordpress site|this is a sample page|your (?:text|content|tagline|address) (?:goes )?here|"
    r"add your (?:text|content) here|click (?:here )?to edit|we are a creative (?:web )?(?:design )?agency|"
    r"we speciali[sz]e in wordpress|your company name|123 (?:main )?street|\[(?:your|company)[^\]]{0,30}\]", re.I)
_DAY = r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*"
_HOURS = re.compile(rf"(?:(?P<days>{_DAY}(?:\s*(?:-|–|to|&|and)\s*{_DAY})?)\s*[:\-–]?\s*)?"
                    r"(?P<span>(?P<h1>\d{1,2})(?:[:.](?P<m1>\d{2}))?\s*(?P<a1>[ap])\.?m\.?\s*(?:-|–|—|to)\s*"
                    r"(?P<h2>\d{1,2})(?:[:.](?P<m2>\d{2}))?\s*(?P<a2>[ap])\.?m\b\.?)", re.I)
_PHONE = re.compile(r"\+91[\s-]?\d[\d\s-]{8,}|\b1800[\s-]?\d|\b0\d{2,4}[\s-]\d{6,8}\b")
_HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)
_HIDDEN_CLASS = re.compile(r"\b(?:popup|modal|hidden|hide|d-none|sr-only|screen-reader-text)\b", re.I)


@dataclass(frozen=True)
class Fact:
    kind: str
    say: str          # said to the owner, ready to go into a mail
    quote: str = ""   # the words on the page behind it
    page: str = ""


@dataclass
class Look:
    opened: bool = False
    refused: bool = False      # robots.txt or the server turned Tiga away: nothing can be said either way
    no_solicit: bool = False
    facts: list[Fact] = field(default_factory=list)


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _visible(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    for tag in soup.find_all(style=_HIDDEN):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def _shown(link) -> bool:
    return not any(_HIDDEN_CLASS.search(" ".join(p.get("class") or [])) for p in [link, *link.parents] if p.name)


def _links(soup: BeautifulSoup, page: str) -> list[tuple[str, str]]:
    """(text, address) of the links a visitor can see to the site's own pages."""
    out = []
    for a in soup.find_all("a", href=True):
        text = re.sub(r"\s+", " ", a.get_text(" ")).strip()
        url = urldefrag(urljoin(page, a["href"].strip()))[0]
        if len(text) >= 2 and url.startswith(("http://", "https://")) and _host(url) == _host(page) and _shown(a):
            out.append((text[:60], url))
    return out


def odd_hours(text: str) -> list[tuple[str, str]]:
    """(days, span) of opening hours that can't be right: 20 to 23 hours open means a swapped AM and PM."""
    def minutes(h: str, m: str | None, half: str) -> int:
        return (int(h) % 12 + (12 if half.lower() == "p" else 0)) * 60 + int(m or 0)

    out = []
    for m in _HOURS.finditer(text):
        if not (1 <= int(m["h1"]) <= 12 and 1 <= int(m["h2"]) <= 12):
            continue
        open_for = (minutes(m["h2"], m["m2"], m["a2"]) - minutes(m["h1"], m["m1"], m["a1"])) % 1440
        if 20 * 60 < open_for < 23 * 60:
            out.append(((m["days"] or "").strip(), m["span"].strip()))
    return out


def _sentence(text: str, start: int, end: int) -> str:
    """The sentence around a match, short enough to quote."""
    left = max(text.rfind(p, 0, start) for p in (". ", "! ", "? ")) + 1
    right = min((i for i in (text.find(p, end) for p in (".", "!", "?")) if i >= 0), default=len(text)) + 1
    sentence = text[left:right].strip()
    return sentence if len(sentence) <= 110 else text[start:end]


def _page_facts(text: str, page: str) -> list[Fact]:
    path = urlparse(page).path.rstrip("/")
    where = f"One of your pages ({path})" if path else "Your homepage"
    out = []
    for days, span in odd_hours(text)[:1]:
        days = re.sub(r"\s*(?:-|–)\s*", " to ", days)
        out.append(Fact("hours", f"Your website lists the opening hours{f' for {days}' if days else ''} as \"{span}\", so "
                                 "the AM and PM look mixed up.", span, page))
    if m := _TEMPLATE.search(text):
        quote = _sentence(text, *m.span())
        out.append(Fact("template_text", f"{where} still has leftover template text: \"{quote}\"", quote, page))
    return out


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response | None:
    try:
        return await client.get(url)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return None


async def _broken(client: httpx.AsyncClient, robots, links: list[tuple[str, str, str]], read: set[str]) -> list[Fact]:
    checked, broken = 0, []
    for text, url, page in links:
        if url in read or not robots.can_fetch(sitecheck.USER_AGENT, url):
            continue
        read.add(url)
        checked += 1
        response = await _get(client, url)
        if response is not None and response.status_code in (404, 410):
            broken.append(Fact("broken_link", f"The \"{text}\" link on your website opens a page that isn't there.", text, page))
        if checked >= MAX_LINKS:
            break
    # Most links failing at once is a site that doesn't answer robots properly, not a site full of dead links.
    return [] if checked >= 4 and len(broken) > checked / 2 else broken[:2]


async def look(url: str, *, year: int, problems: tuple[str, ...] | list[str] = (), area: str = "") -> Look:
    seen = Look()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return seen
    async with httpx.AsyncClient(timeout=15, follow_redirects=True,
                                 headers={"user-agent": sitecheck.USER_AGENT}) as client:
        robots = await sitecheck._robots(client, f"{parsed.scheme}://{parsed.netloc}")
        if not robots.can_fetch(sitecheck.USER_AGENT, url):
            seen.refused = True
            return seen
        started = time.monotonic()
        home = await _get(client, url)
        seconds = time.monotonic() - started
        if home is None or home.status_code >= 400:
            await asyncio.sleep(RETRY_SECONDS)
            home = await _get(client, url)
        if home is not None and home.status_code in _REFUSED:
            seen.refused = True
            return seen
        if home is None or home.status_code >= 400:
            if "site_down" in problems:   # it was down when the Analyst looked, and it still is
                seen.facts = [Fact("site_down", "Your website didn't open when I tried it this week.")]
            return seen
        seen.opened = True

        base, facts, texts, links, phone = str(home.url), [], [], [], False
        todo, read = [(base, home)], {urldefrag(base)[0], url}
        while todo:
            page, response = todo.pop(0)
            soup = BeautifulSoup(response.text, "lxml")
            mobile = soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)}) is not None
            live_year = "getFullYear" in response.text
            phone = phone or bool(soup.select('a[href^="tel:"]'))
            own = _links(soup, page)
            text = _visible(soup)
            texts.append(text)
            links += [(t, u, page) for t, u in own]
            facts += [f for f in _page_facts(text, page) if f.kind not in {x.kind for x in facts}]
            if page == base:
                if not mobile:
                    facts.append(Fact("not_mobile", "Your website is hard to read on a phone, because the text comes up "
                                                    "tiny.", page=page))
                years = [(int(m[1]), m[0]) for m in sitecheck._YEAR.finditer(text)]
                if years and not live_year and max(years)[0] < year - 3:
                    facts.append(Fact("old_year", f"The bottom of your website still says {max(years)[0]}.",
                                      max(years)[1], page))
                # one page per kind, the shortest address first: "/services" says more than "/services/tax/returns"
                wanted = [min(match, key=len) for w in _PAGES
                          if (match := [u for t, u in own if u not in read and w in (t + urlparse(u).path).lower()])]
                for u in dict.fromkeys(wanted):
                    if len(todo) + 1 >= MAX_PAGES:
                        break
                    if u in read or not robots.can_fetch(sitecheck.USER_AGENT, u):
                        continue
                    read.add(u)
                    response = await _get(client, u)
                    if response is None:
                        continue
                    if response.status_code in (404, 410):
                        name = next(t for t, v in own if v == u)
                        facts.append(Fact("broken_link", f"The \"{name}\" link on your website opens a page that isn't "
                                                         "there.", name, page))
                    elif response.status_code < 400 and "html" in response.headers.get("content-type", "html"):
                        todo.append((str(response.url), response))
        everything = " ".join(texts)
        seen.no_solicit = bool(sitecheck._NO_SOLICIT.search(everything))
        if not any(f.kind == "broken_link" for f in facts):
            facts += await _broken(client, robots, links, read)
        if base.startswith("http://"):
            secure = await _get(client, "https://" + base.removeprefix("http://"))
            if secure is None or secure.status_code >= 500:
                facts.append(Fact("no_https", "Browsers mark your website \"Not secure\" next to its address.",
                                  "Not secure", base))
        if len(everything) >= ENOUGH_TEXT:
            if not phone and not sitecheck._PHONE.search(everything) and not _PHONE.search(everything):
                facts.append(Fact("no_phone", "I couldn't find a phone number anywhere on your website.", page=base))
            if not any(w in everything.lower() for w in sitecheck._local_words(area)):
                facts.append(Fact("no_area", "Your website doesn't say which part of Bengaluru you're in.", page=base))
        if seconds > sitecheck.SLOW_SECONDS:
            facts.append(Fact("slow", f"Your website took about {round(seconds)} seconds to open when I tried it.",
                              page=base))
    seen.facts = sorted(facts, key=lambda f: _ORDER.index(f.kind))
    return seen
