"""The few drafts worth reading today, best first, so nobody has to read eighty to send five.

Interface: `best(drafts, prospects, size=5) -> [{"id", "why"}]`. Pure: it orders what is waiting, and approves nothing.

A draft is only offered when it has earned it: someone read it against the shop's website (Nera) or the owner wrote it,
the address is confirmed and the shop's own, and nothing about it carries a warning. Then the strongest finding goes first ("your opening
hours look wrong" before "your site doesn't name your area"), and each further shop of the same kind has to be
clearly better, so the week's replies say something about more than one kind of shop.
"""
from __future__ import annotations

from urllib.parse import urlparse

import config
import marketing
import places
import sitefacts

SIZE = 5
# How much a finding matters to a visitor: a wrong hour or a dead site costs the shop a customer today.
STRENGTH = {"hours": 10, "site_down": 9, "broken_link": 8, "template_text": 8, "no_website": 7, "no_https": 7,
            "not_mobile": 6, "no_phone": 6, "old_year": 4, "slow": 3, "no_area": 2}
WORDS = {"hours": "wrong opening hours on their site", "site_down": "their site doesn't open",
         "broken_link": "a broken link on their site", "template_text": "leftover template text on their site",
         "no_website": "no website", "no_https": "their site says Not secure", "not_mobile": "hard to read on a phone",
         "no_phone": "no phone number on their site", "old_year": "an old date on their site", "slow": "a slow site",
         "no_area": "their area isn't on the site"}
ANSWER, OWNER, FOLLOW_UP = 100, 9, 5   # someone waiting for a reply comes before any stranger
SAME_KIND = 3   # taken off for every shop of the same kind already picked
NEVER = {"school", "coaching"}


FREE_MAIL = {"gmail", "googlemail", "yahoo", "ymail", "hotmail", "outlook", "live", "rediffmail", "icloud", "aol", "protonmail"}
_NOT_A_NAME = {"www", "mail", "com", "co", "in", "org", "net", "shop", "store", "info", "bangalore", "bengaluru"}


def _names(host: str) -> set[str]:
    return {part for part in host.lower().split(".") if len(part) > 2} - _NOT_A_NAME


def own_address(email: str, website: str) -> bool:
    """Free mail, or a name that is also in the shop's web address. Anything else may be the web designer's, a parent
    company's or a domain seller's, so it is not offered as one of the few."""
    names, site = _names(email.rpartition("@")[2]), _names(urlparse(website).hostname or "")
    return not site or bool(names & (FREE_MAIL | site))


def _score(row: dict, prospect: dict | None) -> tuple[int, str]:
    """(0, "") when the draft isn't ready to be offered."""
    if row["parent_id"] and not row["followup_n"]:
        return ANSWER, "an answer to their reply"
    if row["warnings"] or places.looks_like_big_company(row["company"], row["email"]):
        return 0, ""
    if (prospect or {}).get("category") in NEVER | config.ANALYST_SKIP:
        return 0, ""
    if row["followup_n"]:
        return FOLLOW_UP, "the one follow-up they are due"
    if not own_address(row["email"], (prospect or {}).get("website") or ""):
        return 0, ""
    if row["edited_by"] == "owner":
        return OWNER, "you wrote this one yourself"
    kinds = sitefacts.kinds_in(row["edit_note"]) if row["edited_by"] else []
    if not kinds:
        return 0, ""
    return STRENGTH[kinds[0]] + len(kinds) - 1, " and ".join(WORDS[k] for k in kinds[:2])


def best(drafts: list[dict], prospects: dict[int, dict], size: int = SIZE) -> list[dict]:
    pool = []
    for row in drafts:
        prospect = prospects.get(row["parent_id"] or row["id"])
        score, why = _score(row, prospect)
        if score:
            pool.append((score, row["id"], (prospect or {}).get("category") or "", why))
    picked: list[dict] = []
    taken: dict[str, int] = {}
    while pool and len(picked) < size:
        # highest score after the same-kind penalty, then the draft that has waited longest
        top = max(pool, key=lambda p: (p[0] - SAME_KIND * taken.get(p[2], 0) * (p[0] < ANSWER), -p[1]))
        pool.remove(top)
        _, draft_id, kind, why = top
        taken[kind] = taken.get(kind, 0) + 1
        noun = marketing.SHOP_NOUNS.get(kind, "")
        picked.append({"id": draft_id, "why": why[0].upper() + why[1:] + (f" ({noun})" if noun else "")})
    return picked
