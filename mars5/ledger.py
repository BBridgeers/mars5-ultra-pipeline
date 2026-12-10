"""Append-only job ledger for the Mars 5 Ultra workflow.

The ledger is deliberately small and dependency-free. It records what happened, not what an
agent thinks happened: every event carries hashes and an evidence status. History is never
updated in place; corrections are new events.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = Path(__file__).with_name("schema.sql")

STATUSES = {
    "intake", "generated", "repaired", "prepared", "sliced", "validated",
    "approved_transfer", "transferred", "approved_start", "printing",
    "done", "failed", "blocked",
}

# Forward-only transitions. A job can always be blocked or failed; a blocked job can return
# to the stage it was blocked at by explicit operator action, which is recorded as an event.
ALLOWED = {
    "intake": {"generated", "blocked", "failed"},
    "generated": {"repaired", "blocked", "failed"},
    "repaired": {"prepared", "blocked", "failed"},
    "prepared": {"sliced", "blocked", "failed"},
    "sliced": {"validated", "blocked", "failed"},
    "validated": {"approved_transfer", "blocked", "failed"},
    "approved_transfer": {"transferred", "blocked", "failed"},
    "transferred": {"approved_start", "printing", "blocked", "failed"},
    "approved_start": {"printing", "blocked", "failed"},
    "printing": {"done", "failed"},
    "done": set(),
    "failed": {"intake"},
    "blocked": set(),
}

EVIDENCE = {
    "verified", "claimed-but-unverified", "inferred", "not-found",
    "contradicted", "not-applicable",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_sha(value: str | None) -> bool:
    if value is None:
        return True
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value.lower())


class LedgerError(RuntimeError):
    pass


class Mars5Ledger:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------ jobs
    def create_job(self, intent: dict[str, Any], operator: str,
                   image_sha256: str | None = None) -> str:
        if not isinstance(intent, dict) or not intent:
            raise LedgerError("intent must be a non-empty object")
        if not _is_sha(image_sha256):
            raise LedgerError("image_sha256 must be a lowercase sha256 hex digest")
        job_id = uuid.uuid4().hex
        self.conn.execute(
            "INSERT INTO jobs (id, created_at, operator, image_sha256, intent_json, status) "
            "VALUES (?, ?, ?, ?, ?, 'intake')",
            (job_id, utc_now(), operator, image_sha256, json.dumps(intent, sort_keys=True)),
        )
        self.conn.commit()
        return job_id

    def job(self, job_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise LedgerError(f"unknown job {job_id}")
        return dict(row)

    def jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def set_status(self, job_id: str, status: str, note: str | None = None) -> None:
        if status not in STATUSES:
            raise LedgerError(f"unknown status {status}")
        current = self.job(job_id)["status"]
        if status != current and status not in ALLOWED[current]:
            raise LedgerError(f"illegal transition {current} -> {status}")
        self.conn.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))
        if note:
            self.add_event(job_id, stage=f"status:{status}", evidence_status="verified",
                           note=note)
        self.conn.commit()

    def set_field(self, job_id: str, field: str, value: str | None) -> None:
        allowed = {"printer_id", "firmware", "resin_id", "profile_sha256",
                   "slice_sha256", "approval_transfer_id", "approval_start_id", "outcome"}
        if field not in allowed:
            raise LedgerError(f"field {field} is not writable")
        if field.endswith("_sha256") and not _is_sha(value):
            raise LedgerError(f"{field} must be a sha256 hex digest or null")
        self.job(job_id)  # existence check
        self.conn.execute(f"UPDATE jobs SET {field} = ? WHERE id = ?", (value, job_id))
        self.conn.commit()

    # ---------------------------------------------------------------- events
    def add_event(self, job_id: str, stage: str, evidence_status: str,
                  tool: str | None = None, tool_version: str | None = None,
                  input_sha256: str | None = None, output_sha256: str | None = None,
                  note: str | None = None) -> int:
        if evidence_status not in EVIDENCE:
            raise LedgerError(f"invalid evidence status {evidence_status}")
        for label, value in (("input_sha256", input_sha256), ("output_sha256", output_sha256)):
            if not _is_sha(value):
                raise LedgerError(f"{label} must be a sha256 hex digest or null")
        self.job(job_id)
        cur = self.conn.execute(
            "INSERT INTO events (job_id, ts, stage, tool, tool_version, input_sha256, "
            "output_sha256, evidence_status, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, utc_now(), stage, tool, tool_version, input_sha256,
             output_sha256, evidence_status, note),
        )
        self.conn.commit()
        if cur.lastrowid is None:
            raise LedgerError("event insert did not return an id")
        return int(cur.lastrowid)

    def events(self, job_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM events WHERE job_id = ? ORDER BY id", (job_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------- approvals
    def record_approval(self, job_id: str, scope: str, artifact_sha256: str,
                        token_sha256: str, issued_at: str, expires_at: str,
                        issued_by: str) -> str:
        if scope not in ("transfer", "start"):
            raise LedgerError("scope must be transfer or start")
        if not _is_sha(artifact_sha256) or not artifact_sha256:
            raise LedgerError("artifact_sha256 required")
        if not _is_sha(token_sha256) or not token_sha256:
            raise LedgerError("token_sha256 required")
        approval_id = uuid.uuid4().hex
        self.conn.execute(
            "INSERT INTO approvals (id, job_id, scope, artifact_sha256, token_sha256, "
            "issued_at, expires_at, issued_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (approval_id, job_id, scope, artifact_sha256, token_sha256,
             issued_at, expires_at, issued_by),
        )
        self.conn.commit()
        return approval_id

    def consume_approval(self, token_sha256: str, scope: str, artifact_sha256: str,
                         now: str | None = None) -> str | None:
        """Atomically consume a matching, unexpired approval; return its job id."""
        now = now or utc_now()
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE token_sha256 = ? AND consumed_at IS NULL",
            (token_sha256,),
        ).fetchone()
        if row is None:
            return None
        if row["scope"] != scope or row["artifact_sha256"] != artifact_sha256:
            return None
        if row["expires_at"] <= now:
            return None
        cur = self.conn.execute(
            "UPDATE approvals SET consumed_at = ? WHERE id = ? AND consumed_at IS NULL",
            (now, row["id"]),
        )
        self.conn.commit()
        if cur.rowcount != 1:
            return None
        return row["job_id"]

    def approvals(self, job_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM approvals WHERE job_id = ? ORDER BY issued_at", (job_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------- outcomes
    def record_outcome(self, job_id: str, result: str, failure_class: str | None = None,
                       operator_note: str | None = None,
                       corrections: dict[str, Any] | None = None) -> None:
        self.job(job_id)
        self.conn.execute(
            "INSERT OR REPLACE INTO outcomes (job_id, result, failure_class, operator_note, "
            "corrections_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (job_id, result, failure_class, operator_note,
             json.dumps(corrections or {}, sort_keys=True), utc_now()),
        )
        self.conn.commit()

    # ------------------------------------------------------------- integrity
    def verify(self) -> dict[str, Any]:
        integrity = self.conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk = self.conn.execute("PRAGMA foreign_key_check").fetchall()
        jobs = self.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        events = self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        approvals = self.conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0]
        return {
            "path": str(self.path),
            "integrity": integrity,
            "foreign_key_errors": len(fk),
            "jobs": jobs,
            "events": events,
            "approvals": approvals,
        }
