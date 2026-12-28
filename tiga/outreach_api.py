"""HTTP routes for the lead finder and the approval-gated mailer.

Domain refusals (suppressed address, locked draft, missing postal address) come back
as 200 `{ok: false, error}`, matching the rest of the API.
"""
import asyncio

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

import config
import drafter
import leads
import places
import services
from mailer import BIG_COMPANY, MailerError, held

router = APIRouter(prefix="/api")


class _In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class LeadFindIn(_In):
    topics: list[str] = Field(min_length=1, max_length=10)
    limit: int = Field(default=30, ge=1, le=100)


class DraftIn(_In):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    company: str = Field(default="", max_length=200)
    lead_url: str = Field(default="", max_length=1000)
    source_note: str = Field(default="", max_length=300)
    region: str = Field(default="", max_length=40)


class AutoDraftIn(_In):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    lead_title: str = Field(default="", max_length=300)
    lead_url: str = Field(default="", max_length=1000)
    signals: list[str] = Field(default_factory=list, max_length=10)
    company: str = Field(default="", max_length=200)
    source_note: str = Field(default="", max_length=300)
    region: str = Field(default="", max_length=40)


class DraftEditIn(_In):
    subject: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=5000)
    email: str | None = Field(default=None, min_length=3, max_length=254)


class SuppressIn(_In):
    address: str = Field(min_length=3, max_length=254)
    reason: str = Field(default="manual", max_length=200)


def _guard(fn):
    try:
        return fn()
    except (MailerError, KeyError) as exc:
        return {"ok": False, "error": str(exc).strip("'\"")}


@router.post("/leads/find")
async def find_leads(body: LeadFindIn) -> dict:
    try:
        result = await leads.find_leads(body.topics, limit=body.limit)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": bool(result.leads) or not result.errors,
        "leads": [lead.__dict__ | {"signals": list(lead.signals)} for lead in result.leads],
        "errors": result.errors,
    }


@router.post("/outreach/drafts")
def create_draft(body: DraftIn) -> dict:
    return _guard(lambda: {"ok": True, "draft": services.get_mailer().draft(**body.model_dump())})


@router.post("/outreach/auto-draft")
async def auto_draft(body: AutoDraftIn) -> dict:
    """The bot writes the email; it is saved as a draft that still needs your approval."""
    if not config.SENDER_NAME:
        return {"ok": False, "error": "Set TIGA_SENDER_NAME in tiga/.env so drafts can be signed"}
    lead = {"title": body.lead_title, "signals": body.signals, "company": body.company}
    text = await asyncio.to_thread(
        drafter.write_draft, lead, sender_name=config.SENDER_NAME, offer=config.OFFER,
        complete=services.llm_complete(),
    )
    return _guard(lambda: {"ok": True, "draft": services.get_mailer().draft(
        email=body.email, subject=text["subject"], body=text["body"], company=body.company,
        lead_url=body.lead_url, source_note=body.source_note, region=body.region)})


@router.get("/outreach")
def list_outreach(status: str = "") -> dict:
    statuses = [s for s in status.split(",") if s]
    return {"ok": True, "items": [{**_with_size_warning(r), "held": r["status"] == "drafted" and held(r)}
                                  for r in services.get_store().list_outreach(*statuses)]}


def _with_size_warning(row: dict) -> dict:
    """Drafts written before a name joined the chain list still say so while they wait for you."""
    if (row["status"] in ("drafted", "approved") and BIG_COMPANY not in row["warnings"]
            and places.looks_like_big_company(row["company"], row["email"])):
        return {**row, "warnings": "; ".join(w for w in (row["warnings"], BIG_COMPANY) if w)}
    return row


# Before the /outreach/{outreach_id} routes, which would read "batches" as an id.
class BatchIn(BaseModel):
    niche: str = Field(default="", max_length=40)   # "" = the drafts that came from news leads


@router.get("/outreach/batches")
def batches() -> dict:
    return {"ok": True, "items": services.get_mailer().batches()}


@router.post("/outreach/batches/approve")
def approve_batch(body: BatchIn) -> dict:
    return _guard(lambda: {"ok": True, "count": services.get_mailer().approve_batch(body.niche)})


@router.post("/outreach/batches/reject")
def reject_batch(body: BatchIn) -> dict:
    return _guard(lambda: {"ok": True, "count": services.get_mailer().reject_batch(body.niche)})


class SeenDraft(BaseModel):
    id: int
    updated_at: str = Field(max_length=40)


class SeenIn(BaseModel):
    items: list[SeenDraft] = Field(min_length=1, max_length=25)   # the highest daily limit


@router.get("/outreach/today")
def todays_drafts() -> dict:
    return {"ok": True, "items": services.get_mailer().todays()}


@router.post("/outreach/approve-seen")
def approve_seen(body: SeenIn) -> dict:
    return _guard(lambda: {"ok": True, **services.get_mailer().approve_seen([i.model_dump() for i in body.items])})


@router.patch("/outreach/{outreach_id}")
def edit_draft(outreach_id: int, body: DraftEditIn) -> dict:
    def edit():
        row = services.get_mailer().get(outreach_id)
        if row["status"] != "drafted":
            raise MailerError(f"a {row['status']} mail can't be edited; only drafts can")
        changes = body.model_dump(exclude_none=True)
        email = changes.pop("email", None)
        if email is not None:
            row = services.get_mailer().readdress(outreach_id, email)
        if changes:   # the owner's own words: Nera leaves this mail alone from now on
            row = services.get_store().update_outreach(outreach_id, actor="user", edited_by="owner", edit_note="", **changes)
        return {"ok": True, "draft": row}

    return _guard(edit)


@router.get("/nera")
def nera_status() -> dict:
    """How many drafts Nera, the mail editor, still has to read."""
    return {"ok": True, "waiting": services.get_nera().waiting()}


@router.post("/nera/run")
async def nera_run() -> dict:
    """Read the next few drafts now. Only rewrites words: nothing is approved or sent."""
    return {"ok": True, **await services.get_nera().tick()}


@router.post("/outreach/{outreach_id}/approve")
def approve(outreach_id: int) -> dict:
    return _guard(lambda: {"ok": True, "draft": services.get_mailer().approve(outreach_id)})


@router.post("/outreach/{outreach_id}/confirm-address")
def confirm_address(outreach_id: int) -> dict:
    return _guard(lambda: {"ok": True, "draft": services.get_mailer().confirm_address(outreach_id)})


@router.post("/outreach/{outreach_id}/take-back")
def take_back(outreach_id: int) -> dict:
    return _guard(lambda: {"ok": True, "draft": services.get_mailer().take_back(outreach_id)})


@router.post("/outreach/{outreach_id}/reject")
def reject(outreach_id: int) -> dict:
    return _guard(lambda: {"ok": True, "draft": services.get_mailer().reject(outreach_id)})


@router.post("/outreach/send-next")
async def send_next() -> dict:
    try:
        sent = await asyncio.to_thread(services.get_mailer().send_next)
    except (MailerError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "sent": sent}


@router.post("/outreach/check-replies")
async def check_replies() -> dict:
    try:
        changed = await asyncio.to_thread(
            services.get_mailer().check_replies, services.thread_reader(), own_address=config.GMAIL_USER_EMAIL
        )
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "changed": changed}


@router.post("/outreach/followups")
def draft_followups() -> dict:
    return {"ok": True, "drafts": services.get_mailer().due_followups()}


@router.get("/outreach/scorecard")
def scorecard() -> dict:
    return {"ok": True, "scorecard": services.get_mailer().scorecard()}


@router.get("/outreach/connector")
def connector_status() -> dict:
    """Whether mail goes through Claude's Gmail connector, and why it halted if it did."""
    import gmail_connector

    on = services.use_connector()
    return {"ok": True, "enabled": on, "halted": gmail_connector.halted() if on else ""}


@router.post("/outreach/connector/resume")
def connector_resume() -> dict:
    import gmail_connector

    gmail_connector.resume()
    return {"ok": True}


@router.get("/suppressions")
def list_suppressions() -> dict:
    return {"ok": True, "items": services.get_store().suppressions()}


@router.post("/suppressions")
def add_suppression(body: SuppressIn) -> dict:
    services.get_store().suppress(body.address, reason=body.reason)
    return {"ok": True}
