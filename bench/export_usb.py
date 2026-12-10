#!/usr/bin/env python3
"""Export a validated job to a USB directory for manual printing.

This is the active execution path while WiFi is tabled. It does not contact a printer.
It refuses unless the job is `validated` and the slice on disk matches the ledger hash.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.artifacts import sha256_file  # noqa: E402
from mars5.ledger import Mars5Ledger  # noqa: E402
from mars5.paths import default_db, workspace_root  # noqa: E402

SLICE_SUFFIXES = {".goo", ".ctb"}


def find_slice(job_dir: Path, expected_sha: str) -> Path:
    candidates = [p for p in (job_dir / "slice").glob("*")
                  if p.is_file() and p.suffix.lower() in SLICE_SUFFIXES]
    for path in candidates:
        if sha256_file(path) == expected_sha:
            return path
    raise SystemExit(
        f"no slice in {job_dir / 'slice'} matches ledger sha256 {expected_sha}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    parser.add_argument("--dest", required=True, help="USB mount directory; must already exist")
    parser.add_argument("--db", default=str(default_db()))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    dest = Path(args.dest).expanduser().resolve()
    if not args.dry_run and (not dest.exists() or not dest.is_dir()):
        raise SystemExit(f"destination directory does not exist: {dest}")

    ledger = Mars5Ledger(args.db)
    job = ledger.job(args.job)
    if job["status"] != "validated":
        raise SystemExit(f"job status is {job['status']}, not validated; refusing export")
    expected = job["slice_sha256"]
    if not expected:
        raise SystemExit("job has no slice_sha256; refusing export")

    job_dir = workspace_root() / "jobs" / args.job
    signoff_path = job_dir / "report" / "signoff.json"
    if not signoff_path.is_file():
        raise SystemExit("no print-signoff.json; run mars5-signoff before USB export")
    try:
        signoff = json.loads(signoff_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"invalid signoff: {exc}") from exc
    if signoff.get("job_id") != args.job or signoff.get("slice_sha256") != expected:
        raise SystemExit("signoff does not match this job and slice; refusing export")
    if not signoff.get("acknowledged_offline_only"):
        raise SystemExit("signoff does not acknowledge the offline-only boundary")
    slice_path = find_slice(job_dir, expected)
    manifest = {
        "schema": 1,
        "job_id": args.job,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "printer": job["printer_id"],
        "resin_id": job["resin_id"],
        "profile_sha256": job["profile_sha256"],
        "slice_file": slice_path.name,
        "slice_sha256": expected,
        "slice_bytes": slice_path.stat().st_size,
        "manual_usb": True,
        "wifi_execution": False,
        "operator_must_start_on_touchscreen": True,
        "note": "Validated offline artifact. No printer contact, no transfer/start approval.",
    }
    summary = {"job_id": args.job, "source": str(slice_path), "dest": str(dest),
               "slice_sha256": expected, "dry_run": args.dry_run,
               "manifest": manifest}
    if args.dry_run:
        print(json.dumps(summary, indent=2))
        ledger.close()
        return 0

    target_name = f"MARS5_{args.job}_{slice_path.name}"
    target = dest / target_name
    shutil.copy2(slice_path, target)
    copied_sha = sha256_file(target)
    if copied_sha != expected:
        target.unlink(missing_ok=True)
        raise SystemExit("copied file hash mismatch; export aborted")
    manifest["slice_file"] = target.name
    manifest_path = dest / f"MARS5_{args.job}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest_sha = sha256_file(manifest_path)

    ledger.add_event(args.job, "usb-export", "verified", tool="bench/export_usb.py",
                     input_sha256=expected, output_sha256=copied_sha,
                     note=f"manual USB export to {target}; manifest sha256={manifest_sha}")
    ledger.close()
    summary.update({"copied_to": str(target), "manifest": str(manifest_path),
                    "manifest_sha256": manifest_sha})
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
