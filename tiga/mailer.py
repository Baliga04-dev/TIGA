"""Cold-email drafting and guarded sending.

Interface: `Mailer(store, sender, postal_address=...)`. `sender(to, subject, body)`
is the seam: Gmail in production, a fake in tests. Nothing is sent without an
explicit `approve`, and every send passes the same checks: suppression list,
compliance footer, weekday business hours, a ramping daily cap and a gap.
"""
from __future__ import annotations

import random
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

import floor
import places
from drafter import DEMO_LINE, last_note
from store import Store

STRICT_TLDS = {"de", "at"}  # opt-in countries for B2B cold email
STRICT_REGIONS = {"uk-sole-trader", "ca", "au"}
OPEN_STATUSES = ("drafted", "approved")
BUSINESS_HOURS = (9, 17)
PAUSE_KEY = "gmail_connector.halted"   # one pause for every send path; Resume on the Outreach page clears it
BOUNCE_WINDOW, BOUNCE_LIMIT = 10, 2   # this many bounces among the last sends pauses sending
BIG_COMPANY = "looks like a chain or a large company: not a freelancer's client"
UNCONFIRMED = "unconfirmed address: only on OpenStreetMap, not on the shop's own site"
# Where an address came from, read off the draft's own source note, and whether first mails may go there.
SOURCES = {"site": "On the shop's own website", "owner": "Found or checked by you", "map": "Only on OpenStreetMap",
           "other": "News leads and others"}
HELD = "map"   # 2 of the first 5 such addresses bounced, and none of the first 6 from shops' own websites
CONFIRMED = "checked by you"
DAY_CAP_KEY = "outreach.day_cap"
RAMP_STEP = 5            # the first week's limit, and what each clean week adds
CLEAN_WEEK = 1           # a week with more bounces, or more unsubscribes, than this doesn't earn the raise
_IST = ZoneInfo("Asia/Kolkata")


class MailerError(RuntimeError):
    pass


def address_source(note: str) -> str:
    """A key of SOURCES for a draft's `source_note`."""
    if note.startswith("OpenStreetMap"):
        return "map"
    if note.startswith(("added by you", "changed by you", CONFIRMED)):
        return "owner"
    return "site" if note.startswith(("http://", "https://")) else "other"


def held(row: dict) -> bool:
    """A first mail to an address nobody has confirmed. It waits until the owner checks the address: a bounce costs the
    good mails their place in the inbox. Someone who already got a mail there (`parent_id`) has proved the address."""
    return not row["parent_id"] and address_source(row["source_note"]) == HELD


def _random_gap() -> int:
    return random.randint(120, 600)


class Mailer:
    def __init__(self, store: Store, sender: Callable[[str, str, str], dict], *, postal_address: str,
                 hard_cap: int = 25, gap_seconds: Callable[[], int] = _random_gap, privacy_url: str = "",
                 sender_name: str = "", domain_ok: Callable[[str], bool] | None = None):
        self.store, self.sender, self.privacy_url, self.sender_name = store, sender, privacy_url, sender_name
        self.domain_ok = domain_ok   # does this mail domain exist? None = don't check (tests)
        self.postal_address, self.hard_cap, self.gap_seconds = postal_address.strip(), hard_cap, gap_seconds
        self._queue, self._sending = threading.Lock(), 0   # the mail being sent right now can't be taken back

    # --- drafting and approval -------------------------------------------
    def draft(self, *, email: str, subject: str, body: str, company: str = "", lead_url: str = "",
              source_note: str = "", region: str = "", parent_id: int | None = None, followup_n: int = 0) -> dict:
        if not _ADDRESS.fullmatch(email.strip()):
            raise MailerError(f"{email or 'an empty address'} is not an email address")
        if self.store.is_suppressed(email):
            raise MailerError(f"{email} is suppressed")
        if self.store.list_outreach(*OPEN_STATUSES, email=email):
            raise MailerError(f"{email} already has an open draft")
        tld = email.rpartition(".")[2].lower()
        notes = ["review: strict-consent region, get consent or skip"] if (
            tld in STRICT_TLDS or region in STRICT_REGIONS) else []
        if source_note.startswith("OpenStreetMap") and not parent_id:
            notes.append(UNCONFIRMED)   # two of the first five such addresses bounced (2026-12-21)
        if places.looks_like_big_company(company, email):
            notes.append(BIG_COMPANY)
        warnings = "; ".join(notes)
        return self.store.add_outreach(
            email, subject, body, company=company, lead_url=lead_url, source_note=source_note,
            region=region, warnings=warnings, parent_id=parent_id, followup_n=followup_n,
        )

    def get(self, outreach_id: int) -> dict:
        return self.store.get_outreach(outreach_id)

    def readdress(self, outreach_id: int, email: str) -> dict:
        """The owner sends a draft to a better address (another branch, a name instead of info@)."""
        row, email = self.get(outreach_id), email.strip().lower()
        if row["status"] != "drafted":
            raise MailerError(f"a {row['status']} mail can't be sent to someone else; only drafts can")
        if row["parent_id"]:
            raise MailerError("this mail belongs to a conversation, so its address can't be changed")
        if email == row["email"]:
            return row
        if not _ADDRESS.fullmatch(email):
            raise MailerError(f"{email or 'an empty address'} is not an email address")
        if self.store.is_suppressed(email):
            raise MailerError(f"{email} is suppressed")
        if self.store.list_outreach(email=email):
            raise MailerError(f"{email} already has a mail on the Outreach page")
        kept = [w for w in row["warnings"].split("; ") if w and w not in (UNCONFIRMED, BIG_COMPANY)]
        if places.looks_like_big_company(row["company"], email):
            kept.append(BIG_COMPANY)
        return self.store.readdress_outreach(outreach_id, email, actor="user", warnings="; ".join(kept),
                                             source_note=f"changed by you (was {row['email']}, {row['source_note']})"[:300])

    def approve(self, outreach_id: int) -> dict:
        row = self.get(outreach_id)
        if row["status"] != "drafted":
            raise MailerError(f"only drafts can be approved (this one is {row['status']})")
        if held(row):
            raise MailerError(f"{row['email']} is only on OpenStreetMap, and addresses like that bounce. Check it first "
                              "(call, or look at their Instagram or Google page), then press \"I've checked this address\"")
        return self.store.update_outreach(outreach_id, actor="user", status="approved")

    def confirm_address(self, outreach_id: int) -> dict:
        """The owner has checked that this address is the shop's: the draft may be approved like any other."""
        row = self.get(outreach_id)
        if row["status"] != "drafted" or not held(row):
            raise MailerError("only a draft that is held back for its address needs this")
        kept = "; ".join(w for w in row["warnings"].split("; ") if w and w != UNCONFIRMED)
        return self.store.readdress_outreach(outreach_id, row["email"], actor="user", warnings=kept,
                                             source_note=f"{CONFIRMED} (was {row['source_note']})"[:300])

    def take_back(self, outreach_id: int) -> dict:
        """An approved mail becomes a draft again, unless it is already on its way."""
        with self._queue:
            row = self.get(outreach_id)
            if row["status"] != "approved" or outreach_id == self._sending:
                raise MailerError("this mail is already on its way" if outreach_id == self._sending
                                  else f"only an approved mail can be taken back (this one is {row['status']})")
            return self.store.update_outreach(outreach_id, actor="user", status="drafted")

    def todays(self, size: int | None = None, *, now: datetime | None = None) -> list[dict]:
        """The drafts to read today, best first, each with its reason (see picks.py): as many as one day's limit still
        has room for. Approves nothing."""
        import picks   # it reads marketing's wording, and marketing is only loaded when a page asks

        if size is None:
            size = max(0, self.daily_cap(now or datetime.now(timezone.utc)) - len(self.store.list_outreach("approved")))
        return picks.best([r for r in self.store.list_outreach("drafted") if not held(r)],
                          self.store.prospects_by_outreach(), size)

    def approve_seen(self, seen: list[dict]) -> dict:
        """Approve several drafts the owner has just read, each only if it still says what they read.

        `seen` is `[{"id", "updated_at"}]` as the page showed them. One that changed since (Nera rewrites drafts by
        itself) or is no longer waiting is left alone and counted, so nobody approves words they never saw.
        """
        approved = 0
        for item in seen:
            row = self.get(item["id"])
            if row["status"] == "drafted" and row["updated_at"] == item["updated_at"] and not held(row):
                self.approve(row["id"])
                approved += 1
        return {"approved": approved, "changed": len(seen) - approved}

    def reject(self, outreach_id: int) -> dict:
        with self._queue:
            if outreach_id == self._sending:
                raise MailerError("this mail is already on its way")
            return self.store.update_outreach(outreach_id, actor="user", status="rejected")

    # --- niche batches: approve one kind of shop at a time, and see which kind replies ----------------
    def _niche_of(self) -> Callable[[dict], str]:
        niches, rows = self.store.outreach_niches(), {r["id"]: r for r in self.store.list_outreach()}

        def niche(row: dict) -> str:   # a follow-up belongs to its first mail's batch
            while row["parent_id"] and row["parent_id"] in rows:
                row = rows[row["parent_id"]]
            return niches.get(row["id"], "")
        return niche

    def batches(self) -> list[dict]:
        """Per kind of shop ('' = news leads): drafts waiting, approved, sent and how the sent ones answered."""
        import marketing   # only for the shop-owner wording of the niche

        niche, out = self._niche_of(), {}
        for row in self.store.list_outreach():
            b = out.setdefault(niche(row), {**{k: 0 for k in ("drafted", "approved", "sent", "replies", "interested",
                                                               "declined", "unsubscribed", "bounced", "held")}, "draft_ids": []})
            if row["status"] in ("drafted", "approved"):
                b[row["status"]] += 1
            if row["status"] == "drafted":
                b["draft_ids"].append(row["id"])
                b["held"] += held(row)
            if row["sent_at"]:
                b["sent"] += 1
            if _answered(row):
                b["replies"] += 1
            if row["status"] in ("interested", "declined", "unsubscribed", "bounced"):
                b[row["status"]] += 1
        rows = [{"niche": k, "label": marketing.niche_label(k), **v} for k, v in out.items()]
        return sorted(rows, key=lambda b: (-b["drafted"], -b["sent"], b["label"]))

    def by_source(self) -> list[dict]:
        """Per place an address came from: first mails sent, bounced and answered, and drafts waiting there. Follow-ups
        are left out: they only go to addresses that already took a mail, so they would hide the bounces."""
        out = {key: {"source": key, "label": label, "held": key == HELD, "sent": 0, "bounced": 0, "replies": 0, "waiting": 0}
               for key, label in SOURCES.items()}
        for row in self.store.list_outreach():
            if row["parent_id"]:
                continue
            b = out[address_source(row["source_note"])]
            b["sent"] += bool(row["sent_at"])
            b["bounced"] += row["status"] == "bounced"
            b["replies"] += _answered(row)
            b["waiting"] += row["status"] == "drafted"
        return [b for b in out.values() if b["sent"] or b["waiting"]]

    def _each_draft_in(self, niche: str, act: Callable[[int], dict], *, also_held: bool = True) -> int:
        of = self._niche_of()
        rows = [r for r in self.store.list_outreach("drafted") if of(r) == niche and (also_held or not held(r))]
        for row in rows:
            act(row["id"])
        return len(rows)

    def approve_batch(self, niche: str) -> int:
        return self._each_draft_in(niche, self.approve, also_held=False)

    def reject_batch(self, niche: str) -> int:
        return self._each_draft_in(niche, self.reject)

    # --- limits -------------------------------------------------------------
    def daily_cap(self, now: datetime) -> int:
        """5 a day in week one, +5 for each clean week since the first send, never above the hard cap.

        The owner can ask for more on one date (`set_day_cap`); the hard cap still holds and the next day ramps again.
        """
        own = self._own_cap(now)
        return self._ramp(now)[0] if own is None else min(self.hard_cap, own)

    def cap_note(self, now: datetime) -> str:
        """Why the limit isn't going up, in words for the owner; empty when nothing holds it back."""
        return self._ramp(now)[1] if self._own_cap(now) is None else ""

    def _own_cap(self, now: datetime) -> int | None:
        day, _, count = self.store.get_value(DAY_CAP_KEY).partition(":")
        return int(count) if day == now.date().isoformat() and count.isdecimal() else None

    def _ramp(self, now: datetime) -> tuple[int, str]:
        """(limit, why it is held). A week counts from the first send. One with 2 or more bounces, or 2 or more
        unsubscribes, adds nothing: more mail from an address that bounces is how it ends up in spam folders."""
        sent = [(_ts(r["sent_at"]), r["status"]) for r in self.store.list_outreach() if r["sent_at"]]
        first = min((at for at, _ in sent), default=now)
        week = lambda moment: max(0, (moment - first).days) // 7
        bad: dict[int, str] = {}
        for w in {week(at) for at, _ in sent}:
            bounced, left = (sum(1 for at, status in sent if week(at) == w and status == s) for s in ("bounced", "unsubscribed"))
            what = ([f"{bounced} mails bounced"] if bounced > CLEAN_WEEK else []) + (
                [f"{left} people asked to be left alone"] if left > CLEAN_WEEK else [])
            if what:
                bad[w] = " and ".join(what)
        this = week(now)
        cap = min(self.hard_cap, RAMP_STEP * (1 + sum(1 for w in range(this) if w not in bad)))
        held = next((w for w in (this, this - 1) if w in bad), None)
        if held is None or cap >= self.hard_cap:
            return cap, ""
        on = lambda w: f"{(first + timedelta(weeks=w)).astimezone(_IST):%-d %B}"
        return cap, (f"The limit stays at {cap} a day: {bad[held]} in the week from {on(held)}. It goes up after a week "
                     f"with no more than one of either, on {on(held + 2)} at the earliest.")

    def set_day_cap(self, count: int, *, now: datetime | None = None) -> int:
        """The owner's own number for today (UTC date, like sent_today). Returns the cap that now applies."""
        now = now or datetime.now(timezone.utc)
        self.store.set_value(DAY_CAP_KEY, f"{now.date().isoformat()}:{max(0, count)}")
        self.store.audit("user", "outreach.day_cap", "outreach", "-", str(count))
        return self.daily_cap(now)

    def sent_today(self, now: datetime) -> int:
        return sum(1 for r in self.store.list_outreach() if r["sent_at"] and _ts(r["sent_at"]).date() == now.date())

    # --- sending ------------------------------------------------------------
    def send_next(self, *, now: datetime | None = None) -> dict | None:
        """Send at most one approved mail if every limit allows it; otherwise do nothing."""
        now = now or datetime.now(timezone.utc)
        with self._queue:
            due = self.next_due(now=now)
            if not due or self._sending:
                return None
            self._sending = due["id"]
        try:
            thread = {"reply_thread_id": due["reply_thread_id"]} if due["reply_thread_id"] else {}
            shop = floor.short(self.get(due["id"])["company"])
            with floor.at_desk(self.store, "mailer", f"Sending the mail to {shop}") as shift:
                result = self.sender(due["to"], due["subject"], due["body"], **thread)
                sent = self.record_send(due["id"], result, now=now)
                if sent:
                    shift.did(f"Sent the mail to {shop}")
                else:
                    shift.failed(f"Couldn't send the mail to {shop}: {result.get('error', 'send failed')}")
            return sent
        finally:
            self._sending = 0

    def next_due(self, *, now: datetime | None = None) -> dict | None:
        """The one approved mail every limit allows right now, footer added, or None. Sends nothing.

        `send_next` uses it with the Gmail sender; `relay.py` hands it to Claude's Gmail
        connector and reports back through `record_send`, so both paths share these checks.
        """
        now = now or datetime.now(timezone.utc)
        if self.store.get_value(PAUSE_KEY, ""):
            return None
        if now.weekday() >= 5 or not BUSINESS_HOURS[0] <= now.hour < BUSINESS_HOURS[1]:
            return None
        if self.sent_today(now) >= self.daily_cap(now):
            return None
        last = max((_ts(r["sent_at"]) for r in self.store.list_outreach() if r["sent_at"]), default=None)
        if last and now - last < timedelta(seconds=self.gap_seconds()):
            return None
        # A mail that failed waits behind the others, longest wait first, so one bad address can't block the queue.
        for row in sorted(self.store.list_outreach("approved"),
                          key=lambda r: (1, r["updated_at"]) if r["last_error"] else (0, "")):
            if self.store.is_suppressed(row["email"]):
                self.store.update_outreach(row["id"], status="rejected", last_error="suppressed after approval")
                continue
            domain = row["email"].rpartition("@")[2]
            if self.domain_ok and not self.domain_ok(domain):
                self.store.update_outreach(row["id"], status="drafted", last_error=f"{domain} has no mail server; fix the address")
                continue
            if not self.postal_address:
                raise MailerError("Set a postal address (SETTINGS) before sending: CAN-SPAM requires one")
            parent = self.store.get_outreach(row["parent_id"]) if row["parent_id"] else None
            return {"id": row["id"], "to": row["email"], "subject": row["subject"], "body": self._with_footer(row["body"]),
                    "reply_thread_id": (parent or {}).get("thread_id") or ""}
        return None

    def record_send(self, outreach_id: int, result: dict, *, now: datetime | None = None) -> dict | None:
        """Store the outcome of sending a mail `next_due` picked: sent, or approved with the error."""
        now = now or datetime.now(timezone.utc)
        if self.get(outreach_id)["status"] != "approved":
            raise MailerError("only an approved mail picked by next_due can be recorded as sent")
        if not result.get("ok"):
            self.store.update_outreach(outreach_id, last_error=str(result.get("error", "send failed")))
            return None
        return self.store.update_outreach(
            outreach_id, actor="mailer", status="sent", sent_at=now.isoformat(timespec="seconds"),
            message_id=result.get("message_id") or "", thread_id=result.get("thread_id") or "", last_error="",
        )

    # --- replies and follow-ups ----------------------------------------------
    def check_replies(self, fetch_thread: Callable[[str], list[dict]], *, now: datetime | None = None,
                      own_address: str = "") -> int:
        """Classify the first real reply on every sent thread; returns how many changed."""
        waiting = floor.count(len(self.store.list_outreach("sent")), "mail")
        if waiting.startswith("0 "):
            return 0
        with floor.at_desk(self.store, "mailer", f"Looking for replies to {waiting}") as shift:
            changed = self._read_replies(fetch_thread, now, own_address)
            shift.did(f"Looked for replies to {waiting}: " + (f"{changed} came back" if changed else "nothing new"))
        return changed

    def _read_replies(self, fetch_thread: Callable[[str], list[dict]], now: datetime | None, own_address: str) -> int:
        now, changed = now or datetime.now(timezone.utc), 0
        for row in self.store.list_outreach("sent"):
            if self.get(row["id"])["status"] != "sent":
                continue  # already settled through a sibling thread
            status = None
            for message in fetch_thread(row["thread_id"]):
                if own_address and own_address.lower() in message["from"].lower():
                    continue
                status = _classify(message["from"], message["body"])
                if status:
                    break
            if not status:
                continue
            for sibling in self.store.list_outreach("sent", email=row["email"]):
                self.store.update_outreach(sibling["id"], actor="mailer", status=status,
                                           replied_at=now.isoformat(timespec="seconds"))
                changed += 1
            for waiting in self.store.list_outreach(*OPEN_STATUSES, email=row["email"]):
                if waiting["followup_n"]:   # they answered: a "closing the loop" note must not go out
                    self.store.update_outreach(waiting["id"], actor="mailer", status="rejected")
            if status in ("unsubscribed", "declined", "bounced"):
                self.store.suppress(row["email"], reason=status)
            if status == "bounced":
                self._pause_if_bouncing()
            who = row["company"] or row["email"]
            if status == "interested":  # a warm reply becomes a deal on the Pipeline page, and gets an answer fast
                self.store.create_deal({"email": row["email"], "company": row["company"], "outreach_id": row["id"]})
                self._draft_answer(row)
                self.store.add_reminder(f"{who} replied: interested. Answer within the hour: a reply is drafted on "
                                        "the Outreach page for you to approve.", now.isoformat(timespec="seconds"))
            elif status == "replied":
                self.store.add_reminder(f"{who} replied to your email. Read it in Gmail and answer today.",
                                        now.isoformat(timespec="seconds"))
        return changed

    def _pause_if_bouncing(self) -> None:
        recent = sorted((r for r in self.store.list_outreach() if r["sent_at"]), key=lambda r: r["sent_at"])[-BOUNCE_WINDOW:]
        bounced = sum(1 for r in recent if r["status"] == "bounced")
        if bounced >= BOUNCE_LIMIT and not self.store.get_value(PAUSE_KEY, ""):
            self.store.set_value(PAUSE_KEY, f"{bounced} of the last {len(recent)} mails bounced; check the addresses "
                                            "still waiting, then resume")
            self.store.audit("mailer", "outreach.pause", "outreach", "-", f"{bounced} bounces")

    def _draft_answer(self, row: dict) -> None:
        demo = re.search(re.escape(DEMO_LINE) + r"[^\n]*?(https?://\S+)", row["body"])
        body = ("Hi,\n\nThanks for getting back to me. Would a 15-minute call this week suit you? I can show you what "
                f"a site for {row['company'] or 'you'} could look like"
                + (f", starting from the demo I sent: {demo.group(1)}" if demo else "")
                + ".\n\nJust tell me a day and time that works.\n\nBest," + (f"\n{self.sender_name}" if self.sender_name else ""))
        subject = row["subject"] if row["subject"].lower().startswith("re:") else f"Re: {row['subject']}"
        try:
            self.draft(email=row["email"], subject=subject, body=body, company=row["company"], lead_url=row["lead_url"],
                       source_note=row["source_note"], region=row["region"], parent_id=row["id"])
        except MailerError:
            pass   # a draft is already open for them

    def followups_due(self, *, now: datetime | None = None) -> list[dict]:
        """The quiet prospects whose one last note is due and not written yet."""
        now, rows = now or datetime.now(timezone.utc), self.store.list_outreach()
        followed = {r["parent_id"] for r in rows if r["parent_id"]}
        return [r for r in rows if r["status"] == "sent" and r["sent_at"] and r["followup_n"] < MAX_FOLLOWUPS
                and now - _ts(r["sent_at"]) >= FOLLOWUP_AFTER and r["id"] not in followed]

    def due_followups(self, *, now: datetime | None = None) -> list[dict]:
        """Draft (never send) one short last note for quiet prospects, after FOLLOWUP_AFTER."""
        due = self.followups_due(now=now)
        if not due:
            return []
        with floor.at_desk(self.store, "writer", f"Writing {floor.count(len(due), 'follow-up')}") as shift:
            created = self._write_followups(due)
            shift.did(f"Wrote {floor.count(len(created), 'follow-up')}")
        return created

    def _write_followups(self, due: list[dict]) -> list[dict]:
        created = []
        for row in due:
            body = last_note(row["company"], self.sender_name)
            subject = row["subject"] if row["subject"].lower().startswith("re:") else f"Re: {row['subject']}"
            try:
                created.append(self.draft(
                    email=row["email"], subject=subject, body=body, company=row["company"],
                    lead_url=row["lead_url"], source_note=row["source_note"], region=row["region"],
                    parent_id=row["id"], followup_n=row["followup_n"] + 1,
                ))
            except MailerError:
                continue  # suppressed since, or a draft is already open
        return created

    def scorecard(self, *, now: datetime | None = None) -> dict:
        """The outreach numbers the daily report leads with."""
        now = now or datetime.now(timezone.utc)
        rows = self.store.list_outreach()
        pipeline: dict[str, int] = {}
        for row in rows:
            pipeline[row["status"]] = pipeline.get(row["status"], 0) + 1
        week_ago = now - timedelta(days=7)
        sent = [r for r in rows if r["sent_at"]]
        week = [r for r in sent if _ts(r["sent_at"]) > week_ago]
        return {
            "sent_today": self.sent_today(now),
            "sent_week": len(week),
            # what came back from this week's sends, so a rate never mixes old replies with new mail
            "week": {"replies": sum(1 for r in week if _answered(r)),
                     **{k: sum(1 for r in week if r["status"] == k) for k in ("bounced", "unsubscribed")}},
            "replies": sum(1 for r in rows if _answered(r)),
            "interested": pipeline.get("interested", 0),
            "declined": pipeline.get("declined", 0),
            "unsubscribed": pipeline.get("unsubscribed", 0),
            "bounced": pipeline.get("bounced", 0),
            "followups_sent": sum(1 for r in sent if r["followup_n"]),
            "awaiting_approval": sum(1 for r in rows if r["status"] == "drafted" and not held(r)),
            "held": sum(1 for r in rows if r["status"] == "drafted" and held(r)),
            "by_source": self.by_source(),
            "daily_cap": self.daily_cap(now),
            "cap_note": self.cap_note(now),
            "pipeline": pipeline,
            "by_niche": self.batches(),
        }

    def _with_footer(self, body: str) -> str:
        notice = f"How I handle your details, and how to have them deleted: {self.privacy_url}\n" if self.privacy_url else ""
        return (f"{body.rstrip()}\n\n--\n{self.postal_address}\n{notice}"
                "If you'd rather not hear from me, just reply STOP and I won't email you again.")


_AUTO = re.compile(r"out of office|automatic reply|auto-?reply|away from (my )?(email|desk)", re.I)
_ADDRESS = re.compile(r"[A-Za-z0-9._+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# "stop" opts out, whatever the wording, unless it is plainly a visit or a place ("stop by our shop", "bus stop")
_STOP = re.compile(r"(?<!\bone[ -])(?<!\bbus )(?<!\bmetro )(?<!\bnon[ -])\bstop\b(?!\s+(?:by|over|in at|at (?:our|the|my))\b)|unsubscribe|remove me|take me off|do not (contact|email)|don't (contact|email)", re.I)
_NO = re.compile(r"not interested|no thanks|no thank you|not now|don't need|do not need", re.I)
_YES = re.compile(r"interested|schedule|\bcall\b|sounds good|let's talk|tell me more|send (me )?(a |the )?(quote|proposal|details)|\byes\b", re.I)
_QUOTE_START = re.compile(r"^(>|On .{0,80}wrote:?\s*$)", re.I)
FOLLOWUP_AFTER = timedelta(days=4)   # day 4-5 replies best; under 48 hours roughly halves replies
MAX_FOLLOWUPS = 1   # one follow-up per contact: more reads as pressure and invites spam reports


def _answered(row: dict) -> bool:
    """A person wrote back. A bounce is also dated in replied_at, but it is not a reply."""
    return bool(row["replied_at"]) and row["status"] != "bounced"


def _fresh_text(body: str) -> str:
    """The reply itself, without quoted history (which contains our own STOP footer)."""
    lines = []
    for line in body.splitlines():
        if _QUOTE_START.match(line.strip()):
            break
        lines.append(line)
    return "\n".join(lines)


def _classify(sender: str, body: str) -> str | None:
    """bounced / unsubscribed / declined / interested / replied, or None for auto-replies."""
    if re.search(r"mailer-daemon|postmaster", sender, re.I):
        return "bounced"
    text = _fresh_text(body)
    if _AUTO.search(text):
        return None
    for pattern, status in ((_STOP, "unsubscribed"), (_NO, "declined"), (_YES, "interested")):
        if pattern.search(text):
            return status
    return "replied"


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value)
