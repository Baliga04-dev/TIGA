"""SQLite store for everything Tiga's bots need to remember.

Interface: `Store(path)`. Job claims make scheduled work idempotent, issues move
through one state machine (every step audited), suppressions are permanent.
Callers never see SQL; statuses change only through `transition_issue`.
"""
import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone

DEAL_FLOW = {
    "interested": {"call_booked", "proposal_sent", "lost"},
    "call_booked": {"proposal_sent", "lost"},
    "proposal_sent": {"won", "lost", "call_booked"},
    "won": {"in_progress", "lost"},
    "in_progress": {"delivered"},
    "delivered": {"paid"},
    "paid": set(),
    "lost": {"interested"},
}
CLOSED_DEAL_STAGES = {"paid", "lost"}

ISSUE_FLOW = {
    "open": {"triaged", "approved", "rejected"},
    "triaged": {"approved", "rejected"},
    "approved": {"in_progress", "rejected"},
    "in_progress": {"pr_open", "approved", "triaged"},   # triaged: it went ahead unasked and needs the owner after all
    "pr_open": {"tested", "in_progress", "rejected"},
    "tested": {"done", "in_progress"},
    "done": set(),
    "rejected": set(),
}

IG_POST_FLOW = {
    "draft": {"approved", "skipped", "posted"},   # posted: the owner put it up by hand
    "approved": {"draft", "publishing", "failed", "posted"},
    "publishing": {"posted", "failed", "approved"},   # approved: Instagram says nothing was posted, so it may go again
    "posted": set(),
    "failed": {"approved", "draft", "skipped"},
    "skipped": {"draft"},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS job_runs (
    job_name TEXT NOT NULL, run_date TEXT NOT NULL, claimed_at TEXT NOT NULL,
    UNIQUE (job_name, run_date)
);
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open', severity TEXT NOT NULL DEFAULT 'normal',
    source TEXT NOT NULL, dedupe_key TEXT NOT NULL UNIQUE,
    occurrences INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suppressions (
    address TEXT PRIMARY KEY, reason TEXT NOT NULL, added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outreach (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL, company TEXT NOT NULL DEFAULT '', lead_url TEXT NOT NULL DEFAULT '',
    source_note TEXT NOT NULL DEFAULT '', region TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL, body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'drafted', warnings TEXT NOT NULL DEFAULT '',
    last_error TEXT NOT NULL DEFAULT '', message_id TEXT NOT NULL DEFAULT '',
    thread_id TEXT NOT NULL DEFAULT '', followup_n INTEGER NOT NULL DEFAULT 0,
    edited_by TEXT NOT NULL DEFAULT '', edit_note TEXT NOT NULL DEFAULT '',
    parent_id INTEGER, sent_at TEXT NOT NULL DEFAULT '', replied_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, report_date TEXT NOT NULL,
    subject TEXT NOT NULL, body TEXT NOT NULL, recipient TEXT NOT NULL,
    created_at TEXT NOT NULL, sent_at TEXT NOT NULL DEFAULT '', delivery_error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS interviews (
    id TEXT PRIMARY KEY, state TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prospects (
    id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, source TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '', website TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '', email_source TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '', link TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
    signals TEXT NOT NULL DEFAULT '[]', problems TEXT NOT NULL DEFAULT '[]', score INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'new', note TEXT NOT NULL DEFAULT '', outreach_id INTEGER,
    lat REAL, lon REAL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, business TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
    area TEXT NOT NULL DEFAULT '', source TEXT NOT NULL, source_detail TEXT NOT NULL DEFAULT '',
    owner_published INTEGER NOT NULL DEFAULT 0, prospect_id INTEGER, consent TEXT NOT NULL DEFAULT '{}',
    notice_at TEXT NOT NULL DEFAULT '', dnc INTEGER NOT NULL DEFAULT 0, dnc_reason TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS touches (
    id INTEGER PRIMARY KEY AUTOINCREMENT, contact_id INTEGER NOT NULL, channel TEXT NOT NULL,
    direction TEXT NOT NULL, kind TEXT NOT NULL, outcome TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dms (
    id INTEGER PRIMARY KEY AUTOINCREMENT, prospect_id INTEGER NOT NULL UNIQUE, handle TEXT NOT NULL,
    finding TEXT NOT NULL, page TEXT NOT NULL DEFAULT '', message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ready',
    contact_id INTEGER, touch_id INTEGER, sent_at TEXT NOT NULL DEFAULT '', answered_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ig_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, title TEXT NOT NULL, colour TEXT NOT NULL,
    cards TEXT NOT NULL, caption TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
    version INTEGER NOT NULL DEFAULT 1, container TEXT NOT NULL DEFAULT '', media TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', posted_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ig_chats (
    id TEXT PRIMARY KEY, person TEXT NOT NULL, handle TEXT NOT NULL DEFAULT '', they_began INTEGER NOT NULL DEFAULT 0,
    seen TEXT NOT NULL DEFAULT '', last_in_at TEXT NOT NULL DEFAULT '', last_out_at TEXT NOT NULL DEFAULT '',
    auto_at TEXT NOT NULL DEFAULT '', draft TEXT NOT NULL DEFAULT '', closed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ig_messages (
    id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, direction TEXT NOT NULL, text TEXT NOT NULL, at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ig_messages_by_chat ON ig_messages (chat_id, at);
CREATE TABLE IF NOT EXISTS owner_interviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT, contact_id INTEGER, business TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '', answers TEXT NOT NULL DEFAULT '{}', prices TEXT NOT NULL DEFAULT '{}',
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proofs (
    deal_id INTEGER PRIMARY KEY, permissions TEXT NOT NULL DEFAULT '{}', facts TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_actions (
    id TEXT PRIMARY KEY, tool TEXT NOT NULL, args TEXT NOT NULL, summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '',
    company TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', service TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT 'interested', amount INTEGER NOT NULL DEFAULT 0,
    advance_paid INTEGER NOT NULL DEFAULT 0, balance_paid INTEGER NOT NULL DEFAULT 0,
    minutes_logged INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '',
    outreach_id INTEGER, prospect_id INTEGER, paid_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, deal_id INTEGER NOT NULL,
    number TEXT NOT NULL DEFAULT '', data TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, due_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS routines (
    id INTEGER PRIMARY KEY AUTOINCREMENT, command TEXT NOT NULL, rule TEXT NOT NULL, when_text TEXT NOT NULL,
    next_at TEXT NOT NULL, last_at TEXT NOT NULL DEFAULT '', last_result TEXT NOT NULL DEFAULT '',
    runs INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'transcribing', duration_s REAL NOT NULL DEFAULT 0,
    transcript TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS lab_incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, rule TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
    mission TEXT NOT NULL DEFAULT '', opened_at TEXT NOT NULL, last_seen TEXT NOT NULL, resolved_at TEXT NOT NULL DEFAULT '',
    seen INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, day TEXT NOT NULL, feature TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '', system TEXT NOT NULL DEFAULT '', prompt TEXT NOT NULL DEFAULT '',
    reply TEXT NOT NULL DEFAULT '', input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0, duration_ms INTEGER NOT NULL DEFAULT 0, ok INTEGER NOT NULL DEFAULT 1,
    error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS chat_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, user_text TEXT NOT NULL, reply TEXT NOT NULL,
    mode TEXT NOT NULL, actions TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS shifts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL, run TEXT NOT NULL, doing TEXT NOT NULL,
    did TEXT NOT NULL DEFAULT '', ok INTEGER NOT NULL DEFAULT 1, started_at TEXT NOT NULL, ended_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS shifts_by_time ON shifts (started_at);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, entity TEXT NOT NULL, entity_id TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


class TransitionError(ValueError):
    """The requested issue status change is not allowed from the current status."""


def _hashed(address: str) -> str:
    """How an erased person's address is kept: enough to recognise it again. Not anonymous: a phone number's hash can be
    found by trying every number, so it is kept only to honour the request, and the notice doesn't claim otherwise."""
    return "sha256:" + hashlib.sha256(address.encode()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            if path != ":memory:":
                self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(SCHEMA)
            columns = {row["name"] for row in self._db.execute("PRAGMA table_info(reports)")}
            if "delivery_error" not in columns:  # databases created before in-app reports
                self._db.execute("ALTER TABLE reports ADD COLUMN delivery_error TEXT NOT NULL DEFAULT ''")
            columns = {row["name"] for row in self._db.execute("PRAGMA table_info(issues)")}
            for name in ("pr_url", "dev_note"):   # databases created before the Dev bot
                if name not in columns:
                    self._db.execute(f"ALTER TABLE issues ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
            if "auto" not in columns:   # databases created before small improvements went ahead without asking
                self._db.execute("ALTER TABLE issues ADD COLUMN auto INTEGER NOT NULL DEFAULT 0")
            columns = {row["name"] for row in self._db.execute("PRAGMA table_info(outreach)")}
            for name in ("edited_by", "edit_note"):   # databases created before Nera, the mail editor
                if name not in columns:
                    self._db.execute(f"ALTER TABLE outreach ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
            columns = {row["name"] for row in self._db.execute("PRAGMA table_info(dms)")}
            for name in ("warning", "checked_at"):   # databases created before a finding was looked at again on the day
                if name not in columns:
                    self._db.execute(f"ALTER TABLE dms ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
            columns = {row["name"] for row in self._db.execute("PRAGMA table_info(prospects)")}
            for name in ("lat", "lon"):   # databases created before walk-in routes
                if name not in columns:
                    self._db.execute(f"ALTER TABLE prospects ADD COLUMN {name} REAL")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # --- scheduled jobs -------------------------------------------------
    def claim_job(self, job_name: str, run_date: str) -> bool:
        """True only for the first caller for this (job, date); a restart or double fire gets False."""
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO job_runs (job_name, run_date, claimed_at) VALUES (?, ?, ?)",
                (job_name, run_date, _now()),
            )
            return cur.rowcount == 1

    def release_job(self, job_name: str, run_date: str) -> None:
        """Give the claim back after a failure so the job can be retried."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM job_runs WHERE job_name = ? AND run_date = ?", (job_name, run_date))

    def job_claimed(self, job_name: str, run_date: str) -> bool:
        with self._lock:
            return bool(self._db.execute("SELECT 1 FROM job_runs WHERE job_name = ? AND run_date = ?",
                                         (job_name, run_date)).fetchone())

    # --- the agents' own record of their work (floor.py) ------------------
    def start_shift(self, agent: str, run: str, doing: str) -> int:
        with self._lock, self._db:
            return self._db.execute("INSERT INTO shifts (agent, run, doing, started_at) VALUES (?, ?, ?, ?)",
                                    (agent, run, doing, _now())).lastrowid

    def change_shift(self, shift_id: int, doing: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE shifts SET doing = ? WHERE id = ?", (doing, shift_id))

    def end_shift(self, shift_id: int, did: str, *, ok: bool) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE shifts SET did = ?, ok = ?, ended_at = ? WHERE id = ?", (did, int(ok), _now(), shift_id))

    def record_past_shift(self, agent: str, did: str, at: str) -> None:
        """Work done before shifts were recorded: known to have happened, but not how long it took."""
        with self._lock, self._db:
            self._db.execute("INSERT INTO shifts (agent, run, doing, did, started_at, ended_at) VALUES (?, '', ?, ?, ?, ?)",
                             (agent, did, did, at, at))

    def list_shifts(self, *, agent: str = "", since: str = "", limit: int = 1000) -> list[dict]:
        """Newest first. An empty `ended_at` means it hasn't ended, or that Tiga was stopped in the middle."""
        with self._lock:
            return [dict(r) for r in self._db.execute(
                "SELECT * FROM shifts WHERE (? = '' OR agent = ?) AND started_at >= ? ORDER BY started_at DESC, id DESC LIMIT ?",
                (agent, agent, since, limit))]

    def tidy_shifts(self, *, run: str, cut_off: str, before: str) -> None:
        """End what another run of Tiga left open (nobody knows when it stopped, so it counts as no time at all),
        and forget entries older than `before`."""
        with self._lock, self._db:
            self._db.execute("UPDATE shifts SET did = ?, ok = 0, ended_at = started_at WHERE ended_at = '' AND run != ?", (cut_off, run))
            self._db.execute("DELETE FROM shifts WHERE started_at < ?", (before,))

    # --- issues ---------------------------------------------------------
    def open_issue(self, kind: str, title: str, *, dedupe_key: str, source: str,
                   body: str = "", severity: str = "normal") -> dict:
        """File an issue, or count another occurrence of the one with this key.

        A user's rejection stands; a finished issue that recurs is reopened. The words follow the latest occurrence
        ("45 drafts waiting", not the count from the first time) until someone approves them.
        """
        with self._lock, self._db:
            row = self._db.execute("SELECT * FROM issues WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
            now = _now()
            if row is None:
                cur = self._db.execute(
                    "INSERT INTO issues (kind, title, body, severity, source, dedupe_key, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (kind, title, body, severity, source, dedupe_key, now, now),
                )
                self._write_audit(source, "issue.open", "issue", str(cur.lastrowid), title)
                return self.get_issue(cur.lastrowid)
            status = "open" if row["status"] == "done" else row["status"]
            self._db.execute(
                "UPDATE issues SET occurrences = occurrences + 1, status = ?, updated_at = ? WHERE id = ?",
                (status, now, row["id"]),
            )
            if status in ("open", "triaged"):
                self._db.execute("UPDATE issues SET title = ?, body = ? WHERE id = ?", (title, body or row["body"], row["id"]))
            if status != row["status"]:
                self._write_audit(source, "issue.reopen", "issue", str(row["id"]), "regression")
            return self.get_issue(row["id"])

    def transition_issue(self, issue_id: int, status: str, *, actor: str) -> dict:
        with self._lock, self._db:
            row = self._db.execute("SELECT status, kind FROM issues WHERE id = ?", (issue_id,)).fetchone()
            if row is None:
                raise KeyError(f"no issue {issue_id}")
            allowed = set(ISSUE_FLOW.get(row["status"], set()))
            if row["kind"] == "idea" and row["status"] == "approved":
                allowed.add("done")   # the owner carries out an idea: there is no code to build or test
            if status not in allowed:
                raise TransitionError(f"{row['status']} -> {status} is not allowed")
            self._db.execute("UPDATE issues SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), issue_id))
            self._write_audit(actor, "issue.transition", "issue", str(issue_id), f"{row['status']} -> {status}")
        return self.get_issue(issue_id)

    def settle_issue(self, dedupe_key: str, *, actor: str, why: str) -> bool:
        """The problem behind a board item has gone away by itself: close it, unless someone is already working on it."""
        with self._lock, self._db:
            row = self._db.execute("SELECT id FROM issues WHERE dedupe_key = ? AND status IN ('open', 'triaged')",
                                   (dedupe_key,)).fetchone()
            if row is None:
                return False
            self._db.execute("UPDATE issues SET status = 'done', updated_at = ? WHERE id = ?", (_now(), row["id"]))
            self._write_audit(actor, "issue.settle", "issue", str(row["id"]), why)
            return True

    def reword_issue(self, dedupe_key: str, title: str, body: str) -> None:
        """Bring an undecided board item up to date without counting it as seen again."""
        with self._lock, self._db:
            self._db.execute("UPDATE issues SET title = ?, body = ? WHERE dedupe_key = ? AND status IN ('open', 'triaged')",
                             (title, body, dedupe_key))

    def set_issue_dev(self, issue_id: int, *, pr_url: str | None = None, dev_note: str | None = None) -> None:
        """What the Dev bot last did with an issue: its pull request, or why it handed the issue back."""
        with self._lock, self._db:
            if pr_url is not None:
                self._db.execute("UPDATE issues SET pr_url = ? WHERE id = ?", (pr_url, issue_id))
            if dev_note is not None:
                self._db.execute("UPDATE issues SET dev_note = ? WHERE id = ?", (dev_note[:2000], issue_id))

    def set_issue_auto(self, issue_id: int, on: bool) -> None:
        """Whether this one went ahead without the owner's yes (goahead.py)."""
        with self._lock, self._db:
            self._db.execute("UPDATE issues SET auto = ? WHERE id = ?", (int(on), issue_id))

    def get_issue(self, issue_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM issues WHERE id = ?", (issue_id,)).fetchone()
        if row is None:
            raise KeyError(f"no issue {issue_id}")
        return dict(row)

    def list_issues(self, status: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM issues", ()
        if status:
            sql, args = sql + " WHERE status = ?", (status,)
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY id", args)]

    # --- outreach -------------------------------------------------------
    _OUTREACH_FIELDS = {
        "company", "lead_url", "source_note", "region", "subject", "body", "status", "warnings",
        "last_error", "message_id", "thread_id", "followup_n", "parent_id", "sent_at", "replied_at",
        "edited_by", "edit_note",
    }

    def add_outreach(self, email: str, subject: str, body: str, **fields) -> dict:
        self._check_outreach_fields(fields)
        columns = ["email", "subject", "body", "created_at", "updated_at", *fields]
        values = [email.strip().lower(), subject, body, _now(), _now(), *fields.values()]
        with self._lock, self._db:
            cur = self._db.execute(
                f"INSERT INTO outreach ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})", values
            )
            self._write_audit("system", "outreach.add", "outreach", str(cur.lastrowid), email)
            return self.get_outreach(cur.lastrowid)

    def update_outreach(self, outreach_id: int, *, actor: str = "system", **fields) -> dict:
        self._check_outreach_fields(fields)
        assignments = ", ".join(f"{name} = ?" for name in [*fields, "updated_at"])
        with self._lock, self._db:
            cur = self._db.execute(
                f"UPDATE outreach SET {assignments} WHERE id = ?", [*fields.values(), _now(), outreach_id]
            )
            if cur.rowcount == 0:
                raise KeyError(f"no outreach {outreach_id}")
            if "status" in fields:
                self._write_audit(actor, "outreach.status", "outreach", str(outreach_id), fields["status"])
        return self.get_outreach(outreach_id)

    def edit_draft(self, row: dict, *, by: str, note: str, subject: str = "", body: str = "", warning: str = "") -> bool:
        """New words for a draft someone read as `row`. False, and nothing changes, if it was approved, rejected or
        edited in the meantime: writing takes a while, and the owner's own decision always wins."""
        with self._lock, self._db:
            warnings = "; ".join(w for w in (row["warnings"], warning) if w)
            cur = self._db.execute(
                "UPDATE outreach SET subject = ?, body = ?, warnings = ?, edited_by = ?, edit_note = ?, updated_at = ?"
                " WHERE id = ? AND status = 'drafted' AND subject = ? AND body = ? AND edited_by = ?",
                (subject or row["subject"], body or row["body"], warnings, by, note[:1000], _now(),
                 row["id"], row["subject"], row["body"], row["edited_by"]))
            if cur.rowcount:
                self._write_audit(by, "outreach.edit", "outreach", str(row["id"]), "rewritten" if body else "read")
            return cur.rowcount == 1

    def readdress_outreach(self, outreach_id: int, email: str, *, source_note: str, warnings: str, actor: str) -> dict:
        with self._lock, self._db:
            self._db.execute("UPDATE outreach SET email = ?, source_note = ?, warnings = ?, updated_at = ? WHERE id = ?",
                             (email.strip().lower(), source_note, warnings, _now(), outreach_id))
            self._write_audit(actor, "outreach.readdress", "outreach", str(outreach_id), "address changed")
        return self.get_outreach(outreach_id)

    def get_outreach(self, outreach_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
        if row is None:
            raise KeyError(f"no outreach {outreach_id}")
        return dict(row)

    def outreach_niches(self) -> dict[int, str]:
        """outreach id -> the kind of shop it went to (from the prospect it was drafted for)."""
        with self._lock:
            rows = self._db.execute("SELECT outreach_id, category FROM prospects WHERE outreach_id IS NOT NULL")
            return {r["outreach_id"]: r["category"] for r in rows}

    def list_outreach(self, *statuses: str, email: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM outreach WHERE 1=1", []
        if statuses:
            sql += f" AND status IN ({', '.join('?' * len(statuses))})"
            args += statuses
        if email:
            sql += " AND email = ?"
            args.append(email.strip().lower())
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY id", args)]

    def _check_outreach_fields(self, fields: dict) -> None:
        unknown = set(fields) - self._OUTREACH_FIELDS
        if unknown:
            raise ValueError(f"unknown outreach field(s): {', '.join(sorted(unknown))}")

    # --- prospects (businesses the Analyst found) --------------------------
    _PROSPECT_FIELDS = {"source", "name", "category", "website", "email", "email_source", "phone", "address",
                        "link", "title", "signals", "problems", "score", "status", "note", "outreach_id", "lat", "lon"}
    _PROSPECT_JSON = {"signals", "problems"}
    # Details a fresh sighting may refresh; progress fields (status, email found, problems) are kept.
    _PROSPECT_REFRESH = {"name", "category", "website", "phone", "address", "link", "title", "lat", "lon"}

    def upsert_prospect(self, data: dict) -> tuple[dict, bool]:
        """Insert by `key`, or refresh the listing details of an existing one. Returns (row, created)."""
        fields = {k: v for k, v in data.items() if k != "key"}
        self._check_prospect_fields(fields)
        with self._lock, self._db:
            row = self._db.execute("SELECT id FROM prospects WHERE key = ?", (data["key"],)).fetchone()
            if row:
                refresh = {k: v for k, v in fields.items() if k in self._PROSPECT_REFRESH and v}
                if refresh:
                    self._write_prospect(row["id"], refresh)
                return self.get_prospect(row["id"]), False
            stored = {k: json.dumps(v) if k in self._PROSPECT_JSON else v for k, v in fields.items()}
            columns = ["key", "created_at", "updated_at", *stored]
            cur = self._db.execute(
                f"INSERT INTO prospects ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                [data["key"], _now(), _now(), *stored.values()],
            )
            return self.get_prospect(cur.lastrowid), True

    def update_prospect(self, prospect_id: int, **fields) -> dict:
        self._check_prospect_fields(fields)
        with self._lock, self._db:
            self._write_prospect(prospect_id, fields)
        return self.get_prospect(prospect_id)

    def get_prospect(self, prospect_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM prospects WHERE id = ?", (prospect_id,)).fetchone()
        if row is None:
            raise KeyError(f"no prospect {prospect_id}")
        return self._decode_prospect(row)

    def list_prospects(self, *statuses: str, limit: int = 500) -> list[dict]:
        sql, args = "SELECT * FROM prospects", []
        if statuses:
            sql += f" WHERE status IN ({', '.join('?' * len(statuses))})"
            args += statuses
        with self._lock:
            rows = self._db.execute(sql + " ORDER BY score DESC, id LIMIT ?", [*args, limit])
            return [self._decode_prospect(r) for r in rows]

    def prospects_by_outreach(self) -> dict[int, dict]:
        """outreach id -> the prospect it was drafted for."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM prospects WHERE outreach_id IS NOT NULL")
            return {r["outreach_id"]: self._decode_prospect(r) for r in rows}

    def prospect_counts(self) -> dict[str, int]:
        with self._lock:
            rows = self._db.execute("SELECT status, COUNT(*) AS n FROM prospects GROUP BY status")
            return {r["status"]: r["n"] for r in rows}

    def _write_prospect(self, prospect_id: int, fields: dict) -> None:
        stored = {k: json.dumps(v) if k in self._PROSPECT_JSON else v for k, v in fields.items()}
        assignments = ", ".join(f"{name} = ?" for name in [*stored, "updated_at"])
        cur = self._db.execute(f"UPDATE prospects SET {assignments} WHERE id = ?", [*stored.values(), _now(), prospect_id])
        if cur.rowcount == 0:
            raise KeyError(f"no prospect {prospect_id}")

    def _decode_prospect(self, row) -> dict:
        out = dict(row)
        for name in self._PROSPECT_JSON:
            out[name] = json.loads(out[name] or "[]")
        return out

    def _check_prospect_fields(self, fields: dict) -> None:
        unknown = set(fields) - self._PROSPECT_FIELDS
        if unknown:
            raise ValueError(f"unknown prospect field(s): {', '.join(sorted(unknown))}")

    # --- deals (a client job from first "interested" to paid) --------------------
    _DEAL_FIELDS = {"contact", "company", "phone", "service", "amount", "advance_paid", "balance_paid",
                    "minutes_logged", "notes", "outreach_id", "prospect_id"}

    def create_deal(self, data: dict) -> dict:
        """Open a deal, or return the client's deal that is still open (one live deal per address)."""
        email = data["email"].strip().lower()
        fields = {k: v for k, v in data.items() if k != "email"}
        self._check_deal_fields(fields)
        with self._lock, self._db:
            row = self._db.execute(
                "SELECT id FROM deals WHERE email = ? AND stage NOT IN ('paid', 'lost') ORDER BY id DESC LIMIT 1",
                (email,)).fetchone()
            if row:
                return self.get_deal(row["id"])
            columns = ["email", "created_at", "updated_at", *fields]
            cur = self._db.execute(
                f"INSERT INTO deals ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                [email, _now(), _now(), *fields.values()])
            self._write_audit("system", "deal.open", "deal", str(cur.lastrowid), email)
            return self.get_deal(cur.lastrowid)

    def update_deal(self, deal_id: int, **fields) -> dict:
        self._check_deal_fields(fields)
        assignments = ", ".join(f"{name} = ?" for name in [*fields, "updated_at"])
        with self._lock, self._db:
            cur = self._db.execute(f"UPDATE deals SET {assignments} WHERE id = ?", [*fields.values(), _now(), deal_id])
            if cur.rowcount == 0:
                raise KeyError(f"no deal {deal_id}")
        return self.get_deal(deal_id)

    def move_deal(self, deal_id: int, stage: str, *, actor: str) -> dict:
        with self._lock, self._db:
            row = self._db.execute("SELECT stage FROM deals WHERE id = ?", (deal_id,)).fetchone()
            if row is None:
                raise KeyError(f"no deal {deal_id}")
            if stage not in DEAL_FLOW.get(row["stage"], set()):
                raise TransitionError(f"{row['stage']} -> {stage} is not allowed")
            paid_at = _now() if stage == "paid" else ""
            self._db.execute("UPDATE deals SET stage = ?, paid_at = ?, updated_at = ? WHERE id = ?",
                             (stage, paid_at, _now(), deal_id))
            self._write_audit(actor, "deal.move", "deal", str(deal_id), f"{row['stage']} -> {stage}")
        return self.get_deal(deal_id)

    def get_deal(self, deal_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if row is None:
            raise KeyError(f"no deal {deal_id}")
        return dict(row)

    def list_deals(self, *stages: str) -> list[dict]:
        sql, args = "SELECT * FROM deals", []
        if stages:
            sql += f" WHERE stage IN ({', '.join('?' * len(stages))})"
            args += stages
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY updated_at DESC, id DESC", args)]

    def _check_deal_fields(self, fields: dict) -> None:
        unknown = set(fields) - self._DEAL_FIELDS
        if unknown:
            raise ValueError(f"unknown deal field(s): {', '.join(sorted(unknown))}")

    # --- proposals and invoices (immutable once issued) -------------------------
    def add_document(self, kind: str, deal_id: int, data: dict, number: str = "") -> dict:
        with self._lock, self._db:
            cur = self._db.execute("INSERT INTO documents (kind, deal_id, number, data, created_at) VALUES (?, ?, ?, ?, ?)",
                                   (kind, deal_id, number, json.dumps(data), _now()))
            self._write_audit("user", f"{kind}.issue", "deal", str(deal_id), number)
        return self.get_document(cur.lastrowid)

    def get_document(self, document_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        if row is None:
            raise KeyError(f"no document {document_id}")
        return {**dict(row), "data": json.loads(row["data"])}

    def list_documents(self, deal_id: int) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT id, kind, number, created_at FROM documents WHERE deal_id = ? ORDER BY id",
                                    (deal_id,))
            return [dict(r) for r in rows]

    # --- marketing contacts and touches (rules live in marketing.py) -----------------
    _CONTACT_FIELDS = {"name", "business", "category", "phone", "email", "area", "source", "source_detail",
                       "owner_published", "prospect_id", "consent", "notice_at", "dnc", "dnc_reason", "note"}

    def add_contact(self, fields: dict) -> dict:
        unknown = set(fields) - self._CONTACT_FIELDS
        if unknown:
            raise ValueError(f"unknown contact fields: {sorted(unknown)}")
        stored = {k: json.dumps(v) if k == "consent" else v for k, v in fields.items()}
        columns = [*stored, "created_at", "updated_at"]
        with self._lock, self._db:
            cur = self._db.execute(f"INSERT INTO contacts ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                                   [*stored.values(), _now(), _now()])
            self._write_audit("user", "contact.add", "contact", str(cur.lastrowid), fields.get("source", ""))
        return self.get_contact(cur.lastrowid)

    def update_contact(self, contact_id: int, **fields) -> dict:
        unknown = set(fields) - self._CONTACT_FIELDS
        if unknown:
            raise ValueError(f"unknown contact fields: {sorted(unknown)}")
        stored = {k: json.dumps(v) if k == "consent" else v for k, v in fields.items()}
        with self._lock, self._db:
            self._db.execute(f"UPDATE contacts SET {', '.join(f'{k} = ?' for k in [*stored, 'updated_at'])} WHERE id = ?",
                             [*stored.values(), _now(), contact_id])
        return self.get_contact(contact_id)

    def get_contact(self, contact_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        if row is None:
            raise KeyError(f"no contact {contact_id}")
        return self._decode_contact(row)

    def find_contact(self, *, phone: str = "", prospect_id: int | None = None) -> dict | None:
        """The contact for this shop (by prospect) or this number, if there is one."""
        with self._lock:
            row = None
            if prospect_id is not None:
                row = self._db.execute("SELECT * FROM contacts WHERE prospect_id = ? ORDER BY id LIMIT 1", (prospect_id,)).fetchone()
            if row is None and phone:
                row = self._db.execute("SELECT * FROM contacts WHERE phone = ? ORDER BY id LIMIT 1", (phone,)).fetchone()
        return self._decode_contact(row) if row else None

    def list_contacts(self, source: str = "", limit: int = 1000) -> list[dict]:
        sql, args = "SELECT * FROM contacts", []
        if source:
            sql, args = sql + " WHERE source = ?", [source]
        with self._lock:
            rows = self._db.execute(sql + " ORDER BY updated_at DESC, id DESC LIMIT ?", [*args, limit])
            return [self._decode_contact(r) for r in rows]

    def delete_contact(self, contact_id: int) -> None:
        """Erase a person and their history. Suppressions stay, so a "no" outlives the record."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM touches WHERE contact_id = ?", (contact_id,))
            self._db.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
            self._write_audit("user", "contact.delete", "contact", str(contact_id))

    @staticmethod
    def _decode_contact(row) -> dict:
        out = dict(row)
        out["consent"] = json.loads(out["consent"] or "{}")
        out["dnc"], out["owner_published"] = bool(out["dnc"]), bool(out["owner_published"])
        return out

    def add_touch(self, contact_id: int, *, channel: str, direction: str, kind: str, outcome: str = "",
                  note: str = "", at: str) -> dict:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO touches (contact_id, channel, direction, kind, outcome, note, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (contact_id, channel, direction, kind, outcome, note, at))
            self._db.execute("UPDATE contacts SET updated_at = ? WHERE id = ?", (_now(), contact_id))
            row = self._db.execute("SELECT * FROM touches WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def delete_touch(self, touch_id: int) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM touches WHERE id = ?", (touch_id,))

    # --- the Instagram test (rules live in instagram.py) -----------------------------
    _DM_FIELDS = {"message", "status", "contact_id", "touch_id", "sent_at", "answered_at", "warning", "checked_at"}

    def add_dm(self, *, prospect_id: int, handle: str, finding: str, page: str, message: str) -> dict:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO dms (prospect_id, handle, finding, page, message, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (prospect_id, handle, finding, page, message, _now(), _now()))
            self._write_audit("system", "dm.add", "dm", str(cur.lastrowid), handle)
        return self.get_dm(cur.lastrowid)

    def update_dm(self, dm_id: int, **fields) -> dict:
        unknown = set(fields) - self._DM_FIELDS
        if unknown:
            raise ValueError(f"unknown dm fields: {sorted(unknown)}")
        with self._lock, self._db:
            self._db.execute(f"UPDATE dms SET {', '.join(f'{k} = ?' for k in [*fields, 'updated_at'])} WHERE id = ?",
                             [*fields.values(), _now(), dm_id])
            if "status" in fields:
                self._write_audit("user", "dm.status", "dm", str(dm_id), fields["status"])
        return self.get_dm(dm_id)

    def get_dm(self, dm_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM dms WHERE id = ?", (dm_id,)).fetchone()
        if row is None:
            raise KeyError(f"no dm {dm_id}")
        return dict(row)

    def list_dms(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM dms ORDER BY id")]

    # --- the owner's own Instagram: posts, and chats people start (rules live in ig_posts.py and ig_inbox.py) --------
    _IG_POST_FIELDS = {"container", "media", "link", "error", "posted_at"}
    _IG_CHAT_FIELDS = {"person", "handle", "they_began", "seen", "last_in_at", "last_out_at", "auto_at", "draft", "closed"}

    def add_ig_post(self, key: str, *, title: str, colour: str, cards: list[dict], caption: str, by: str) -> bool:
        """A new draft. False when a post with this key was already written, whatever became of it."""
        with self._lock, self._db:
            cur = self._db.execute("INSERT OR IGNORE INTO ig_posts (key, title, colour, cards, caption, created_at, updated_at)"
                                   " VALUES (?, ?, ?, ?, ?, ?, ?)",
                                   (key, title, colour, json.dumps(cards), caption, _now(), _now()))
            if cur.rowcount:
                self._write_audit(by, "ig_post.add", "ig_post", str(cur.lastrowid), title)
            return cur.rowcount == 1

    def edit_ig_post(self, post_id: int, *, title: str, colour: str, cards: list[dict], caption: str) -> dict:
        """New words for a draft. Its version goes up, so an approval of the old words no longer fits."""
        with self._lock, self._db:
            cur = self._db.execute("UPDATE ig_posts SET title = ?, colour = ?, cards = ?, caption = ?, container = '',"
                                   " version = version + 1, updated_at = ? WHERE id = ? AND status = 'draft'",
                                   (title, colour, json.dumps(cards), caption, _now(), post_id))
            if not cur.rowcount:
                raise TransitionError("only a draft can be edited")
            self._write_audit("user", "ig_post.edit", "ig_post", str(post_id))
        return self.get_ig_post(post_id)

    def move_ig_post(self, post_id: int, status: str, *, actor: str, version: int | None = None, **fields) -> dict:
        """`version`: only if the words are still the ones that were read."""
        self._check_ig_fields(fields, self._IG_POST_FIELDS)
        with self._lock, self._db:
            row = self.get_ig_post(post_id)
            if status not in IG_POST_FLOW[row["status"]]:
                raise TransitionError(f"{row['status']} -> {status} is not allowed")
            if version is not None and version != row["version"]:
                raise TransitionError("the words changed after they were read")
            names = ["status", *fields, "updated_at"]
            self._db.execute(f"UPDATE ig_posts SET {', '.join(f'{n} = ?' for n in names)} WHERE id = ?",
                             [status, *fields.values(), _now(), post_id])
            self._write_audit(actor, "ig_post.status", "ig_post", str(post_id), f"{row['status']} -> {status}")
        return self.get_ig_post(post_id)

    def note_ig_post(self, post_id: int, **fields) -> dict:
        self._check_ig_fields(fields, self._IG_POST_FIELDS)
        with self._lock, self._db:
            self._db.execute(f"UPDATE ig_posts SET {', '.join(f'{n} = ?' for n in fields)} WHERE id = ?", [*fields.values(), post_id])
        return self.get_ig_post(post_id)

    def get_ig_post(self, post_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM ig_posts WHERE id = ?", (post_id,)).fetchone()
        if row is None:
            raise KeyError(f"no post {post_id}")
        return {**dict(row), "cards": json.loads(row["cards"])}

    def list_ig_posts(self, *statuses: str) -> list[dict]:
        """In the order they were written, which is the order they go out in."""
        with self._lock:
            rows = [{**dict(r), "cards": json.loads(r["cards"])} for r in self._db.execute("SELECT * FROM ig_posts ORDER BY id")]
        return [r for r in rows if not statuses or r["status"] in statuses]

    def save_ig_chat(self, chat_id: str, **fields) -> dict:
        self._check_ig_fields(fields, self._IG_CHAT_FIELDS)
        with self._lock, self._db:
            self._db.execute("INSERT OR IGNORE INTO ig_chats (id, person, created_at, updated_at) VALUES (?, ?, ?, ?)",
                             (chat_id, fields.get("person", ""), _now(), _now()))
            self._db.execute(f"UPDATE ig_chats SET {', '.join(f'{n} = ?' for n in [*fields, 'updated_at'])} WHERE id = ?",
                             [*fields.values(), _now(), chat_id])
        return self.get_ig_chat(chat_id)

    def claim_ig_auto_reply(self, chat_id: str, at: str) -> bool:
        """True once per chat, before the automatic reply is sent: better none than two."""
        with self._lock, self._db:
            return self._db.execute("UPDATE ig_chats SET auto_at = ? WHERE id = ? AND auto_at = ''", (at, chat_id)).rowcount == 1

    def get_ig_chat(self, chat_id: str) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM ig_chats WHERE id = ?", (chat_id,)).fetchone()
        if row is None:
            raise KeyError(f"no chat {chat_id}")
        return {**dict(row), "they_began": bool(row["they_began"]), "closed": bool(row["closed"])}

    def list_ig_chats(self) -> list[dict]:
        with self._lock:
            ids = [r["id"] for r in self._db.execute("SELECT id FROM ig_chats ORDER BY MAX(last_in_at, last_out_at) DESC")]
            return [self.get_ig_chat(i) for i in ids]

    def add_ig_message(self, chat_id: str, message_id: str, *, direction: str, text: str, at: str) -> bool:
        """`tiga:` ids are messages Tiga sent and hasn't read back yet; Instagram's own copy takes their place."""
        with self._lock, self._db:
            if direction != "in" and not message_id.startswith("tiga:"):
                self._db.execute("DELETE FROM ig_messages WHERE id = (SELECT id FROM ig_messages WHERE chat_id = ? AND text = ?"
                                 " AND id LIKE 'tiga:%' ORDER BY at LIMIT 1)", (chat_id, text))
            return self._db.execute("INSERT OR IGNORE INTO ig_messages (id, chat_id, direction, text, at) VALUES (?, ?, ?, ?, ?)",
                                    (message_id, chat_id, direction, text, at)).rowcount == 1

    def list_ig_messages(self, chat_id: str) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM ig_messages WHERE chat_id = ? ORDER BY at, rowid", (chat_id,))]

    def delete_ig_chats(self, chat_ids: list[str]) -> int:
        with self._lock, self._db:
            for chat_id in chat_ids:
                self._db.execute("DELETE FROM ig_messages WHERE chat_id = ?", (chat_id,))
                self._db.execute("DELETE FROM ig_chats WHERE id = ?", (chat_id,))
        return len(chat_ids)

    @staticmethod
    def _check_ig_fields(fields: dict, known: set[str]) -> None:
        if unknown := set(fields) - known:
            raise ValueError(f"unknown Instagram field(s): {', '.join(sorted(unknown))}")

    def list_touches(self, contact_id: int | None = None, *, since: str = "", until: str = "") -> list[dict]:
        """Touches oldest first, each with its contact's source; filtered by contact and by time when given."""
        sql = "SELECT t.*, c.source AS source FROM touches t LEFT JOIN contacts c ON c.id = t.contact_id WHERE 1 = 1"
        args: list = []
        if contact_id is not None:
            sql, args = sql + " AND t.contact_id = ?", [*args, contact_id]
        if since:
            sql, args = sql + " AND t.at >= ?", [*args, since]
        if until:
            sql, args = sql + " AND t.at < ?", [*args, until]
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY t.at, t.id", args)]

    def add_owner_interview(self, *, business: str, category: str, answers: dict, prices: dict, at: str,
                            contact_id: int | None = None) -> dict:
        with self._lock, self._db:
            cur = self._db.execute("INSERT INTO owner_interviews (contact_id, business, category, answers, prices, at)"
                                   " VALUES (?, ?, ?, ?, ?, ?)",
                                   (contact_id, business, category, json.dumps(answers), json.dumps(prices), at))
            self._write_audit("user", "interview.add", "interview", str(cur.lastrowid), category)
            row = self._db.execute("SELECT * FROM owner_interviews WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._decode_interview(row)

    def list_owner_interviews(self) -> list[dict]:
        with self._lock:
            return [self._decode_interview(r) for r in self._db.execute("SELECT * FROM owner_interviews ORDER BY at DESC, id DESC")]

    @staticmethod
    def _decode_interview(row) -> dict:
        out = dict(row)
        out["answers"], out["prices"] = json.loads(out["answers"]), json.loads(out["prices"])
        return out

    def save_proof(self, deal_id: int, *, permissions: dict, facts: dict) -> dict:
        with self._lock, self._db:
            self._db.execute("INSERT INTO proofs (deal_id, permissions, facts, updated_at) VALUES (?, ?, ?, ?) "
                             "ON CONFLICT(deal_id) DO UPDATE SET permissions = excluded.permissions, facts = excluded.facts, "
                             "updated_at = excluded.updated_at", (deal_id, json.dumps(permissions), json.dumps(facts), _now()))
            self._write_audit("user", "proof.save", "deal", str(deal_id), ",".join(k for k, v in permissions.items() if v))
        return self.get_proof(deal_id)

    def get_proof(self, deal_id: int) -> dict:
        with self._lock:
            row = self._db.execute("SELECT * FROM proofs WHERE deal_id = ?", (deal_id,)).fetchone()
        if row is None:
            return {"deal_id": deal_id, "permissions": {}, "facts": {}, "updated_at": ""}
        return {**dict(row), "permissions": json.loads(row["permissions"]), "facts": json.loads(row["facts"])}

    def count_documents(self, kind: str, since: str, until: str) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM documents WHERE kind = ? AND created_at >= ? AND created_at < ?",
                                    (kind, since, until)).fetchone()[0]

    def audit_between(self, action: str, since: str, until: str) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM audit_log WHERE action = ? AND ts >= ? AND ts < ? ORDER BY id",
                                    (action, since, until))
            return [dict(r) for r in rows]

    # --- reminders and notes -------------------------------------------------------
    def add_reminder(self, text: str, due_at: str) -> dict:
        with self._lock, self._db:
            cur = self._db.execute("INSERT INTO reminders (text, due_at, created_at) VALUES (?, ?, ?)",
                                   (text.strip()[:500], due_at, _now()))
            return dict(self._db.execute("SELECT * FROM reminders WHERE id = ?", (cur.lastrowid,)).fetchone())

    def list_reminders(self, status: str = "pending", due_before: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM reminders WHERE status = ?", [status]
        if due_before:
            sql, args = sql + " AND due_at <= ?", [*args, due_before]
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY due_at", args)]

    def close_reminder(self, reminder_id: int, status: str = "done") -> bool:
        with self._lock, self._db:
            cur = self._db.execute("UPDATE reminders SET status = ? WHERE id = ? AND status = 'pending'",
                                   (status, reminder_id))
            return bool(cur.rowcount)

    def add_note(self, text: str) -> dict:
        with self._lock, self._db:
            cur = self._db.execute("INSERT INTO notes (text, created_at) VALUES (?, ?)", (text.strip()[:2000], _now()))
            return dict(self._db.execute("SELECT * FROM notes WHERE id = ?", (cur.lastrowid,)).fetchone())

    def list_notes(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM notes ORDER BY id DESC LIMIT ?", (limit,))]

    def delete_note(self, note_id: int) -> bool:
        with self._lock, self._db:
            return bool(self._db.execute("DELETE FROM notes WHERE id = ?", (note_id,)).rowcount)

    # --- AI usage and chat history (for the owner to review how Claude is spent) -----
    def add_ai_call(self, *, feature: str, day: str, model: str, system: str, prompt: str, reply: str,
                    input_tokens: int = 0, output_tokens: int = 0, cost_usd: float = 0, duration_ms: int = 0,
                    ok: bool = True, error: str = "") -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO ai_calls (ts, day, feature, model, system, prompt, reply, input_tokens, output_tokens,"
                " cost_usd, duration_ms, ok, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (_now(), day, feature, model, system[:20000], prompt[:20000], reply[:20000], input_tokens,
                 output_tokens, cost_usd, duration_ms, int(ok), error[:500]))

    def list_ai_calls(self, limit: int = 100, feature: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM ai_calls", []
        if feature:
            sql, args = sql + " WHERE feature = ?", [feature]
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY id DESC LIMIT ?", [*args, limit])]

    def ai_usage(self, since_day: str) -> dict:
        totals = "COUNT(*) AS calls, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens," \
                 " ROUND(SUM(cost_usd), 4) AS cost_usd, SUM(1 - ok) AS failed"
        with self._lock:
            by_day = [dict(r) for r in self._db.execute(
                f"SELECT day, {totals} FROM ai_calls WHERE day >= ? GROUP BY day ORDER BY day DESC", (since_day,))]
            by_feature = [dict(r) for r in self._db.execute(
                f"SELECT feature, {totals} FROM ai_calls WHERE day >= ? GROUP BY feature ORDER BY calls DESC", (since_day,))]
        return {"by_day": by_day, "by_feature": by_feature}

    def add_chat(self, user_text: str, reply: str, mode: str, actions: list) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO chat_log (ts, user_text, reply, mode, actions) VALUES (?, ?, ?, ?, ?)",
                             (_now(), user_text[:4000], reply[:4000], mode, json.dumps(actions, default=str)[:20000]))

    def list_chats(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM chat_log ORDER BY id DESC LIMIT ?", (limit,))
            return [{**dict(r), "actions": json.loads(r["actions"])} for r in rows]

    # --- assistant actions waiting for the owner's click ----------------------
    def add_pending(self, pending_id: str, tool: str, args: dict, summary: str, expires_at: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO pending_actions (id, tool, args, summary, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                (pending_id, tool, json.dumps(args), summary, _now(), expires_at),
            )
            self._write_audit("assistant", "tool.pending", "tool", tool, summary)

    def take_pending(self, pending_id: str) -> dict | None:
        """Claim a pending action exactly once. None if it is unknown, used or cancelled."""
        with self._lock, self._db:
            row = self._db.execute(
                "SELECT * FROM pending_actions WHERE id = ? AND status = 'pending'", (pending_id,)).fetchone()
            if row is None:
                return None
            self._db.execute("UPDATE pending_actions SET status = 'used' WHERE id = ?", (pending_id,))
            return {**dict(row), "args": json.loads(row["args"])}

    def cancel_pending(self, pending_id: str) -> bool:
        with self._lock, self._db:
            cur = self._db.execute(
                "UPDATE pending_actions SET status = 'cancelled' WHERE id = ? AND status = 'pending'", (pending_id,))
            if cur.rowcount:
                self._write_audit("user", "tool.cancel", "pending", pending_id)
            return bool(cur.rowcount)

    # --- routines (recurring tasks; the schedule maths lives in routines.py) ------
    def add_routine(self, command: str, rule: str, when_text: str, next_at: str) -> dict:
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO routines (command, rule, when_text, next_at, created_at) VALUES (?, ?, ?, ?, ?)",
                (command.strip()[:500], rule, when_text, next_at, _now()))
            return dict(self._db.execute("SELECT * FROM routines WHERE id = ?", (cur.lastrowid,)).fetchone())

    def list_routines(self, due_before: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM routines", []
        if due_before:
            sql, args = sql + " WHERE active = 1 AND next_at <= ?", [due_before]
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY next_at", args)]

    def record_routine_run(self, routine_id: int, next_at: str, result: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE routines SET next_at = ?, last_at = ?, last_result = ?, runs = runs + 1 WHERE id = ?",
                             (next_at, _now(), result[:1000], routine_id))

    def set_routine(self, routine_id: int, *, active: bool | None = None, next_at: str | None = None) -> bool:
        sets = {k: v for k, v in (("active", None if active is None else int(active)), ("next_at", next_at)) if v is not None}
        if not sets:
            return False
        with self._lock, self._db:
            cur = self._db.execute(f"UPDATE routines SET {', '.join(k + ' = ?' for k in sets)} WHERE id = ?",
                                   (*sets.values(), routine_id))
            return bool(cur.rowcount)

    def delete_routine(self, routine_id: int) -> bool:
        with self._lock, self._db:
            return bool(self._db.execute("DELETE FROM routines WHERE id = ?", (routine_id,)).rowcount)

    # --- meeting notes (the work is in meetings.py) ---------------------------------
    def add_meeting(self, title: str) -> dict:
        with self._lock, self._db:
            cur = self._db.execute("INSERT INTO meetings (title, created_at) VALUES (?, ?)", (title, _now()))
            return dict(self._db.execute("SELECT * FROM meetings WHERE id = ?", (cur.lastrowid,)).fetchone())

    def update_meeting(self, meeting_id: int, **fields) -> None:
        allowed = {"status", "duration_s", "transcript", "notes", "error"}
        fields = {k: v for k, v in fields.items() if k in allowed}
        with self._lock, self._db:
            self._db.execute(f"UPDATE meetings SET {', '.join(k + ' = ?' for k in fields)} WHERE id = ?",
                             (*fields.values(), meeting_id))

    def list_meetings(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(
                "SELECT id, title, created_at, status, duration_s, notes, error FROM meetings ORDER BY id DESC")]

    def get_meeting(self, meeting_id: int) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        return dict(row) if row else None

    def delete_meeting(self, meeting_id: int) -> bool:
        with self._lock, self._db:
            return bool(self._db.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,)).rowcount)

    # --- ShopLab incidents (rules live in lab.py) -------------------------------------
    def upsert_lab_incident(self, rule: str, title: str, detail: str, mission: str) -> dict:
        """Open an incident for this rule, or refresh the one already open."""
        now = _now()
        with self._lock, self._db:
            row = self._db.execute("SELECT id FROM lab_incidents WHERE rule = ? AND resolved_at = ''", (rule,)).fetchone()
            if row:
                self._db.execute("UPDATE lab_incidents SET title = ?, detail = ?, last_seen = ?, seen = seen + 1 WHERE id = ?",
                                 (title, detail, now, row["id"]))
                iid = row["id"]
            else:
                iid = self._db.execute("INSERT INTO lab_incidents (rule, title, detail, mission, opened_at, last_seen)"
                                       " VALUES (?, ?, ?, ?, ?, ?)", (rule, title, detail, mission, now, now)).lastrowid
            return dict(self._db.execute("SELECT * FROM lab_incidents WHERE id = ?", (iid,)).fetchone())

    def resolve_lab_incidents(self, keep: list[str]) -> int:
        """Close every open incident whose rule no longer fires."""
        with self._lock, self._db:
            marks = ",".join("?" * len(keep)) or "''"
            return self._db.execute(f"UPDATE lab_incidents SET resolved_at = ? WHERE resolved_at = '' AND rule NOT IN ({marks})",
                                    (_now(), *keep)).rowcount

    def list_lab_incidents(self, limit: int = 50) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(
                "SELECT * FROM lab_incidents ORDER BY (resolved_at = '') DESC, id DESC LIMIT ?", (limit,))]

    # --- small key-value settings (cursors) ----------------------------------
    def get_value(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._db.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_value(self, key: str, value: str) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                             (key, value))

    # --- interviews (opaque JSON state owned by interview.py) ---------------
    def save_interview(self, interview_id: str, state: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO interviews (id, state, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET state = excluded.state, updated_at = excluded.updated_at",
                (interview_id, state, _now()),
            )

    def load_interview(self, interview_id: str) -> str:
        with self._lock:
            row = self._db.execute("SELECT state FROM interviews WHERE id = ?", (interview_id,)).fetchone()
        if row is None:
            raise KeyError(f"no interview {interview_id}")
        return row["state"]

    # --- reports ----------------------------------------------------------
    def save_report(self, kind: str, report_date: str, subject: str, body: str, recipient: str) -> int:
        """One archived report per (kind, date); saving again refreshes its text."""
        with self._lock, self._db:
            row = self._db.execute(
                "SELECT id FROM reports WHERE kind = ? AND report_date = ?", (kind, report_date)).fetchone()
            if row:
                self._db.execute("UPDATE reports SET subject = ?, body = ?, recipient = ? WHERE id = ?",
                                 (subject, body, recipient, row["id"]))
                return row["id"]
            cur = self._db.execute(
                "INSERT INTO reports (kind, report_date, subject, body, recipient, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (kind, report_date, subject, body, recipient, _now()),
            )
            return cur.lastrowid

    def mark_report_sent(self, report_id: int) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE reports SET sent_at = ?, delivery_error = '' WHERE id = ?", (_now(), report_id))

    def mark_report_unsent(self, report_id: int, error: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE reports SET delivery_error = ? WHERE id = ?", (error[:300], report_id))

    def list_reports(self, kind: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM reports", ()
        if kind:
            sql, args = sql + " WHERE kind = ?", (kind,)
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY id DESC", args)]

    # --- suppressions ---------------------------------------------------
    def suppress(self, address: str, *, reason: str) -> None:
        """Never email this address again. `@domain.tld` suppresses the whole domain."""
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO suppressions (address, reason, added_at) VALUES (?, ?, ?)",
                (address.strip().lower(), reason, _now()),
            )
            if cur.rowcount:
                self._write_audit("system", "suppress", "address", address.strip().lower(), reason)

    def is_suppressed(self, address: str) -> bool:
        address = address.strip().lower()
        domain = "@" + address.rpartition("@")[2]
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM suppressions WHERE address IN (?, ?, ?)", (address, domain, _hashed(address))
            ).fetchone()
        return row is not None

    def is_erased(self, address: str) -> bool:
        with self._lock:
            row = self._db.execute("SELECT 1 FROM suppressions WHERE address = ?", (_hashed(address.strip().lower()),))
            return row.fetchone() is not None

    def erase(self, *, keys: list[str], contact_ids: list[int], prospect_ids: list[int]) -> dict:
        """Delete one person's records (DPDP erasure). `keys` are their suppression keys (an email, `tel:+digits`):
        each stays only as a one-way hash, so they are never contacted again, and is scrubbed from the audit log."""
        with self._lock, self._db:
            self._forget_in_shifts(keys, contact_ids, prospect_ids)
            for cid in contact_ids:
                self._db.execute("DELETE FROM touches WHERE contact_id = ?", (cid,))
                self._db.execute("DELETE FROM contacts WHERE id = ?", (cid,))
            mails = chats = 0
            for key in (k.strip().lower() for k in keys):
                if key.startswith("igchat:"):
                    self._db.execute("DELETE FROM ig_messages WHERE LOWER(chat_id) = ?", (key.removeprefix("igchat:"),))
                    chats += self._db.execute("DELETE FROM ig_chats WHERE LOWER(id) = ?", (key.removeprefix("igchat:"),)).rowcount
                if key.startswith("ig:"):
                    self._db.execute("DELETE FROM reminders WHERE instr(LOWER(text), ?)", ("@" + key.removeprefix("ig:") + " ",))
                if "@" in key:
                    mails += self._db.execute("DELETE FROM outreach WHERE email = ?", (key,)).rowcount
                self._db.execute("DELETE FROM suppressions WHERE address = ?", (key,))
                self._db.execute("INSERT OR IGNORE INTO suppressions (address, reason, added_at) VALUES (?, ?, ?)",
                                 (_hashed(key), "erased on request", _now()))
                for text in {key, key.removeprefix("tel:+"), key.removeprefix("ig:")}:
                    self._db.execute("UPDATE audit_log SET entity_id = '[erased]' WHERE entity_id = ?", (text,))
                    self._db.execute("UPDATE audit_log SET detail = REPLACE(detail, ?, '[erased]') WHERE instr(detail, ?)",
                                     (text, text))
            for pid in prospect_ids:
                self._db.execute("DELETE FROM dms WHERE prospect_id = ?", (pid,))
                self._db.execute("DELETE FROM prospects WHERE id = ?", (pid,))
            counts = {"contacts": len(contact_ids), "mails": mails, "shops": len(prospect_ids), "chats": chats}
            self._write_audit("user", "person.erase", "person", "[erased]", json.dumps(counts))
        return counts

    def _forget_in_shifts(self, keys: list[str], contact_ids: list[int], prospect_ids: list[int]) -> None:
        """The agents' log names shops, so whatever it says about this one goes too."""
        names = {k.strip().lower() for k in keys}
        for sql, ids in (("SELECT company AS name FROM outreach WHERE email = ?", [k.strip().lower() for k in keys]),
                         ("SELECT business AS name FROM contacts WHERE id = ?", contact_ids),
                         ("SELECT name FROM prospects WHERE id = ?", prospect_ids)):
            for one in ids:
                names.update(" ".join(r["name"].split()) for r in self._db.execute(sql, (one,)))
        for name in names:
            if len(name) > 2:   # the log shortens long names, so the start of the name is what it can hold
                start = name[:30]
                self._db.execute("DELETE FROM shifts WHERE instr(doing, ?) OR instr(did, ?)", (start, start))

    def suppressions(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM suppressions ORDER BY added_at, address")]

    # --- audit ----------------------------------------------------------
    def audit(self, actor: str, action: str, entity: str, entity_id: str, detail: str = "") -> None:
        with self._lock, self._db:
            self._write_audit(actor, action, entity, entity_id, detail)

    def audit_log(self, limit: int = 200) -> list[dict]:
        """The latest entries, oldest of them first."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM (SELECT * FROM audit_log ORDER BY id DESC LIMIT ?) ORDER BY id", (limit,))
            return [dict(r) for r in rows]

    def _write_audit(self, actor, action, entity, entity_id, detail="") -> None:
        self._db.execute(
            "INSERT INTO audit_log (ts, actor, action, entity, entity_id, detail) VALUES (?, ?, ?, ?, ?, ?)",
            (_now(), actor, action, entity, entity_id, detail),
        )
