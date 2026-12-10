PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS jobs (
    id                TEXT PRIMARY KEY,
    created_at        TEXT NOT NULL,
    operator          TEXT,
    image_sha256      TEXT,
    intent_json       TEXT NOT NULL,
    status            TEXT NOT NULL,
    printer_id        TEXT,
    firmware          TEXT,
    resin_id          TEXT,
    profile_sha256    TEXT,
    slice_sha256      TEXT,
    approval_transfer_id TEXT,
    approval_start_id TEXT,
    outcome           TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          TEXT NOT NULL REFERENCES jobs(id),
    ts              TEXT NOT NULL,
    stage           TEXT NOT NULL,
    tool            TEXT,
    tool_version    TEXT,
    input_sha256    TEXT,
    output_sha256   TEXT,
    evidence_status TEXT NOT NULL CHECK (evidence_status IN
        ('verified','claimed-but-unverified','inferred','not-found','contradicted','not-applicable')),
    note            TEXT
);

CREATE TABLE IF NOT EXISTS approvals (
    id              TEXT PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES jobs(id),
    scope           TEXT NOT NULL CHECK (scope IN ('transfer','start')),
    artifact_sha256 TEXT NOT NULL,
    token_sha256    TEXT NOT NULL UNIQUE,
    issued_at       TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    consumed_at     TEXT,
    issued_by       TEXT
);

CREATE TABLE IF NOT EXISTS outcomes (
    job_id          TEXT PRIMARY KEY REFERENCES jobs(id),
    result          TEXT NOT NULL,
    failure_class   TEXT,
    operator_note   TEXT,
    corrections_json TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge (
    id              TEXT PRIMARY KEY,
    claim           TEXT NOT NULL,
    source_id       TEXT NOT NULL,
    location        TEXT,
    applies_to      TEXT,
    confidence      TEXT NOT NULL CHECK (confidence IN
        ('verified','claimed-but-unverified','inferred','not-found','contradicted')),
    checked_at      TEXT NOT NULL,
    expires_at      TEXT,
    supersedes      TEXT,
    reviewer        TEXT
);

CREATE TABLE IF NOT EXISTS learning_proposals (
    id              TEXT PRIMARY KEY,
    job_id          TEXT,
    observation     TEXT NOT NULL,
    proposed_rule   TEXT NOT NULL,
    evidence_json   TEXT,
    status          TEXT NOT NULL DEFAULT 'proposed'
                    CHECK (status IN ('proposed','accepted','rejected','superseded')),
    created_at      TEXT NOT NULL,
    decided_at      TEXT,
    decided_by      TEXT
);

CREATE INDEX IF NOT EXISTS idx_events_job ON events(job_id, id);
CREATE INDEX IF NOT EXISTS idx_approvals_job ON approvals(job_id, scope);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, created_at);
