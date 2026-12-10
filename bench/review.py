#!/usr/bin/env python3
"""Build a rotatable review page and print handoff for an existing job."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.paths import data_root, default_db  # noqa: E402
from mars5.review import build_review  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument("--db", type=Path, default=default_db())
    parser.add_argument("--out-dir", type=Path, help="default: job report directory")
    args = parser.parse_args(argv)
    try:
        result = build_review(args.job_id, db=args.db, agent_root=data_root(),
                              out_dir=args.out_dir)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
