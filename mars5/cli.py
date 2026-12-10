"""Command line for the Mars 5 Ultra ledger and approval gate."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .approvals import ApprovalError, issue_token, verify_token
from .artifacts import sha256_file
from .ledger import LedgerError, Mars5Ledger
from .paths import default_db

DEFAULT_DB = default_db()


def db_path(value: str | None) -> Path:
    return Path(value or os.environ.get("MARS5_DB") or DEFAULT_DB).expanduser()


def load_intent(value: str) -> dict:
    if value.startswith("@"):
        value = Path(value[1:]).read_text(encoding="utf-8")
    data = json.loads(value)
    if not isinstance(data, dict):
        raise SystemExit("intent must be a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mars5")
    parser.add_argument("--db", help="ledger path (default: <MARS5_HOME>/workspace/ledger.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new-job", help="create a job from an intent JSON object")
    p.add_argument("--intent", required=True, help="JSON object or @file")
    p.add_argument("--operator", required=True)
    p.add_argument("--image", help="source image path; hashed into the job")

    p = sub.add_parser("list", help="list recent jobs")
    p.add_argument("--limit", type=int, default=20)

    p = sub.add_parser("status", help="show one job, its events and approvals")
    p.add_argument("job_id")

    p = sub.add_parser("event", help="append an event")
    p.add_argument("job_id")
    p.add_argument("--stage", required=True)
    p.add_argument("--tool")
    p.add_argument("--tool-version")
    p.add_argument("--input-sha")
    p.add_argument("--output-sha")
    p.add_argument("--evidence", required=True,
                   choices=["verified", "claimed-but-unverified", "inferred",
                            "not-found", "contradicted", "not-applicable"])
    p.add_argument("--note")

    p = sub.add_parser("set-status", help="advance a job status")
    p.add_argument("job_id")
    p.add_argument("status")
    p.add_argument("--note")

    p = sub.add_parser("set-field", help="write a job field")
    p.add_argument("job_id")
    p.add_argument("field")
    p.add_argument("value")

    p = sub.add_parser("issue-approval", help="issue a transfer or start token")
    p.add_argument("job_id")
    p.add_argument("--scope", required=True, choices=["transfer", "start"])
    p.add_argument("--artifact", required=True, help="exact slice sha256")
    p.add_argument("--ttl", type=int, default=900, help="seconds; default 900")
    p.add_argument("--issued-by", default="operator")

    p = sub.add_parser("verify-approval", help="verify and consume a token")
    p.add_argument("--token", required=True)
    p.add_argument("--scope", required=True, choices=["transfer", "start"])
    p.add_argument("--artifact", required=True)

    p = sub.add_parser("verify", help="integrity check the ledger")

    args = parser.parse_args(argv)
    ledger = Mars5Ledger(db_path(args.db))
    try:
        if args.command == "new-job":
            image_sha = sha256_file(args.image) if args.image else None
            print(ledger.create_job(load_intent(args.intent), args.operator, image_sha))
            return 0
        if args.command == "list":
            for job in ledger.jobs(args.limit):
                print(f"{job['id']}  {job['status']:18s}  {job['created_at']}  "
                      f"{job['operator']}  {job['intent_json'][:80]}")
            return 0
        if args.command == "status":
            job = ledger.job(args.job_id)
            print(json.dumps(job, indent=2))
            print("\nEVENTS")
            for e in ledger.events(args.job_id):
                print(f"  {e['id']:>4}  {e['ts']}  {e['stage']:24s}  {e['evidence_status']}"
                      f"  {(e['note'] or '')[:100]}")
            print("\nAPPROVALS")
            for a in ledger.approvals(args.job_id):
                print(f"  {a['scope']:8s}  {a['issued_at']}  expires {a['expires_at']}  "
                      f"consumed={a['consumed_at']}")
            return 0
        if args.command == "event":
            event_id = ledger.add_event(
                args.job_id, args.stage, args.evidence, args.tool, args.tool_version,
                args.input_sha, args.output_sha, args.note)
            print(event_id)
            return 0
        if args.command == "set-status":
            ledger.set_status(args.job_id, args.status, args.note)
            print(f"{args.job_id} -> {args.status}")
            return 0
        if args.command == "set-field":
            ledger.set_field(args.job_id, args.field, args.value)
            print(f"{args.job_id} {args.field}={args.value}")
            return 0
        if args.command == "issue-approval":
            print(json.dumps(issue_token(
                ledger, args.job_id, args.scope, args.artifact, args.ttl,
                args.issued_by), indent=2))
            return 0
        if args.command == "verify-approval":
            try:
                job_id = verify_token(ledger, args.token, args.scope, args.artifact)
            except ApprovalError as exc:
                print(f"DENIED: {exc}", file=sys.stderr)
                return 1
            print(job_id)
            return 0
        if args.command == "verify":
            print(json.dumps(ledger.verify(), indent=2))
            return 0
        parser.error("unknown command")
    except (LedgerError, ApprovalError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        ledger.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
