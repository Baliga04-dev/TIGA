"""Process-wide singletons (store, mailer) built lazily from config, resettable for tests."""
import threading
from typing import Callable

import httpx

import config
import gmail_service
import drafter
import leads
import nera
import places
import sitecheck
import sitefacts
from analyst import Analyst
from mailer import Mailer
from skills import Skills
from store import Store

_lock = threading.Lock()
_store: Store | None = None
_mailer: Mailer | None = None


def use_connector() -> bool:
    """Mail goes through Claude's Gmail connector when it is switched on and Tiga has no Gmail login of its own."""
    return gmail_mode() == "connector"


def send_email(to: str, subject: str, body: str, reply_thread_id: str = "") -> dict:
    if use_connector():
        import gmail_connector

        return gmail_connector.send(to, subject, body, reply_thread_id=reply_thread_id)
    return gmail_service.gmail_service.send_email(to, subject, body, reply_thread_id=reply_thread_id)


def gmail_mode() -> str:
    """How Tiga reaches Gmail: "own" (its own login), "connector" (through Claude) or "" (it can't)."""
    from pathlib import Path

    if Path(config.GMAIL_CREDENTIALS_FILE).exists():
        return "own"
    return "connector" if config.GMAIL_CONNECTOR else ""


def report_mail() -> tuple[Callable[[str, str, str], dict], str]:
    """(send, to) for Tiga's own reports to the owner; `to` is "" when there is no way to mail them."""
    to = config.ADMIN_REPORT_EMAIL or config.GMAIL_USER_EMAIL
    if not to or not gmail_mode():
        return (lambda *_: {"ok": False, "error": "Gmail is not configured"}), ""
    if use_connector():
        import gmail_connector

        return gmail_connector.send_to_owner, to
    return send_email, to


def fetch_thread(thread_id: str) -> list[dict]:
    return gmail_service.gmail_service.thread_messages(thread_id)


def thread_reader():
    """fetch_thread for one reply check. Through the connector, every sent thread is read up front in a few batched
    sessions (one session per thread would be slow), then served from that."""
    if not use_connector():
        return fetch_thread
    import gmail_connector

    cache: dict[str, list[dict]] | None = None

    def read(thread_id: str) -> list[dict]:
        nonlocal cache
        if cache is None:
            ids = [r["thread_id"] for r in get_store().list_outreach("sent") if r["thread_id"]]
            cache = gmail_connector.read_threads(ids)
        return cache.get(thread_id, [])

    return read


def get_store() -> Store:
    global _store
    with _lock:
        if _store is None:
            _store = Store(config.DB_PATH)
        return _store


def mail_domain_exists(domain: str) -> bool:
    """True unless DNS says the domain doesn't exist. A DNS outage counts as fine so sending isn't blocked by it, and
    so does a domain with no website address (EAI_NODATA): plenty of those only receive mail."""
    import socket

    try:
        socket.getaddrinfo(domain, 25)
    except socket.gaierror as exc:
        return exc.errno != socket.EAI_NONAME
    return True


def get_mailer() -> Mailer:
    global _mailer
    store = get_store()
    with _lock:
        if _mailer is None:
            import marketing

            _mailer = Mailer(store, send_email, postal_address=config.POSTAL_ADDRESS, hard_cap=config.OUTREACH_DAILY_CAP,
                             privacy_url=marketing.privacy_url(), sender_name=marketing.owner_name(),
                             domain_ok=mail_domain_exists)
        return _mailer


def reset() -> None:
    global _store, _mailer
    with _lock:
        if _store is not None:
            _store.close()
        _store = _mailer = None


def get_skills() -> Skills:
    return Skills(config.SKILLS_DIR)


def llm_complete():
    """The configured AI as `complete(system, user) -> str` (Claude subscription first), or None for rules only."""
    import ai

    return ai.completer()


def openai_complete(system: str, user: str) -> str:
    response = httpx.post(
        f"{config.OPENAI_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"},
        json={"model": config.OPENAI_MODEL, "temperature": 0.4,
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def write_draft(lead: dict) -> dict:
    import ai
    import marketing

    # A shop Nera can check gets the plain template: Nera then rewrites it from the shop's own website.
    complete = None if drafter._finding(lead) else llm_complete()
    category = lead.get("category", "")
    demo = marketing.demo_for(category, marketing.demos_url()) if category in marketing.DEMOS else ""
    with ai.using("email writer"):
        return drafter.write_draft(lead, sender_name=config.SENDER_NAME or "Tiga", offer=config.OFFER,
                                   complete=complete, demo_url=demo, portfolio_url=config.PORTFOLIO_URL,
                                   demo_kind=marketing.DEMO_KINDS.get(marketing.DEMOS.get(category, ""), ""))


def get_nera() -> nera.Nera:
    """The mail editor, on the owner's Claude when there is one (a plain version of the same facts otherwise)."""
    import datetime

    import ai

    complete = ai.completer()

    def write(system: str, user: str) -> str:
        with ai.using("Nera, mail editor"):
            return complete(system, user)

    try:
        guide = get_skills().read("nera")
    except KeyError:
        guide = ""
    return nera.Nera(get_store(), look=sitefacts.look, complete=write if complete else None, guide=guide,
                     year=datetime.date.today().year, sender_name=config.SENDER_NAME or "Tiga",
                     portfolio_url=config.PORTFOLIO_URL)


def get_analyst() -> Analyst:
    return Analyst(get_store(), get_mailer(), fetch_businesses=places.fetch_businesses, inspect=sitecheck.inspect,
                   find_leads=leads.find_leads, write_draft=write_draft,
                   categories=[c for c in places.CATEGORIES if c not in config.ANALYST_SKIP] or None,
                   drafts_per_morning=config.ANALYST_DRAFTS_PER_MORNING, tz=config.TIMEZONE,
                   polish=lambda outreach_id: get_nera().edit(outreach_id))
