#!/usr/bin/env python3
"""Final human sign-off for a validated Mars 5 Ultra job.

This is the last gate before manual USB export. It does not print. It records the operator's
acceptance of the exact suggested settings and the slice hash. If any required field is unknown,
the operator must either supply it or explicitly accept the unknown with --accept-unknown.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.artifacts import sha256_file  # noqa: E402
from mars5.ledger import Mars5Ledger  # noqa: E402
from mars5.paths import data_root, default_db  # noqa: E402
from mars5.settings import write_settings  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mars5-signoff", description=__doc__)
    parser.add_argument("--job", required=True)
    parser.add_argument("--operator", required=True)
    parser.add_argument("--ack", action="store_true",
                        help="acknowledge that this is an offline file review, not a physical print")
    parser.add_argument("--accept-unknown", action="store_true",
                        help="accept remaining UNKNOWN fields after checking them")
    parser.add_argument("--tweaks", default="", help="settings changed manually before print")
    parser.add_argument("--notes", default="")
    parser.add_argument("--db", type=Path, default=default_db())
    args = parser.parse_args(argv)
    if not args.ack:
        print("ERROR: --ack is required; this is not a physical print validation.", file=sys.stderr)
        return 2
    ledger = Mars5Ledger(args.db)
    try:
        job = ledger.job(args.job)
        if job.get("status") != "validated":
            print(f"ERROR: job status is {job.get('status')}, not validated", file=sys.stderr)
            return 2
        slice_sha = job.get("slice_sha256")
        if not slice_sha:
            print("ERROR: job has no slice hash", file=sys.stderr)
            return 2
        written = write_settings(args.job, db=args.db, agent_root=data_root())
        unknown = written["unknown"]
        if unknown and not args.accept_unknown:
            print("ERROR: unknown settings must be supplied or explicitly accepted:", file=sys.stderr)
            for item in unknown:
                print(f"  - {item}", file=sys.stderr)
            print(f"Settings sheet: {written['print_settings_md']}", file=sys.stderr)
            return 2
        report_dir = data_root() / "workspace/jobs" / args.job / "report"
        signoff = {
            "schema": 1,
            "job_id": args.job,
            "operator": args.operator,
            "signed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "slice_sha256": slice_sha,
            "settings_sha256": written["settings_sha256"],
            "unknown_accepted": bool(unknown),
            "unknown_fields": unknown,
            "tweaks": args.tweaks,
            "notes": args.notes,
            "acknowledged_offline_only": True,
            "physical_validation": "NOT PERFORMED — offline file review only",
        }
        signoff_path = report_dir / "signoff.json"
        signoff_path.write_text(json.dumps(signoff, indent=2, sort_keys=True), encoding="utf-8")
        ledger.add_event(
            args.job, "print-signoff", "verified", tool="mars5-signoff",
            input_sha256=slice_sha,
            output_sha256=sha256_file(signoff_path),
            note=f"operator={args.operator}; unknown_accepted={bool(unknown)}; "
                 f"settings={written['settings_sha256']}",
        )
        ledger.set_field(args.job, "outcome", "signed_off_manual")
        print(json.dumps({
            "job_id": args.job,
            "signoff": str(signoff_path.resolve()),
            "settings": written["print_settings_md"],
            "slice_sha256": slice_sha,
            "unknown_accepted": bool(unknown),
        }, indent=2))
    finally:
        ledger.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
