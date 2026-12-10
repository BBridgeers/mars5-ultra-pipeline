"""Preflight doctor for first-run users.

Checks Python, the pinned tool binaries, config/profile, writable storage, disk space, the intake
assets and the optional image backend. It never prints secrets and never contacts a printer.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from .paths import data_root, default_db, default_resin, find_tool, profiles_root, workspace_root


def _version_ok() -> bool:
    return sys.version_info >= (3, 11)


def check() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, remediation: str | None = None) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail,
                       "remediation": remediation})

    add("python", _version_ok(), platform.python_version(),
        "Install Python 3.11 or newer." if not _version_ok() else None)
    add("platform", True, f"{platform.system()} {platform.machine()}")

    for name in ("encrust", "uvtools"):
        path = find_tool(name)
        add(name, path is not None and Path(path).is_file(),
            str(path) if path else "not found",
            f"Run the installer or set MARS5_{name.upper()}.")
    config = data_root() / "config.json"
    add("config", config.is_file(), str(config),
        "Run `mars5-resin init`.")
    resin = default_resin()
    add("default_resin", resin.is_file(), str(resin),
        "Run `mars5-resin init` or add a resin profile.")
    try:
        base = data_root()
        base.mkdir(parents=True, exist_ok=True)
        probe = base / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        writable = True
    except OSError:
        writable = False
    add("writable", writable, str(data_root()),
        "Check permissions on MARS5_HOME.")
    try:
        free = shutil.disk_usage(workspace_root().parent).free
        add("disk", free > 512 * 1024 * 1024, f"{free / (1024**3):.1f} GiB free",
            "Free at least 1 GiB for slices and workspaces.")
    except OSError:
        add("disk", False, "unavailable", "Check the filesystem.")
    ui = Path(__file__).resolve().parent / "ui" / "index.html"
    add("intake_ui", ui.is_file(), str(ui), "Reinstall the package.")
    add("image_extra", importlib.util.find_spec("gradio_client") is not None,
        "gradio_client installed" if importlib.util.find_spec("gradio_client") else "not installed",
        "Install the image extra: python -m pip install 'mars5-ultra-pipeline[image]'.")
    return {
        "ok": all(c["ok"] for c in checks),
        "checks": checks,
        "python": sys.version,
        "data_root": str(data_root()),
        "workspace": str(workspace_root()),
        "db": str(default_db()),
        "printer": "elegoo-mars-5-ultra (only supported printer)",
        "printer_contact": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mars5-doctor", description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = check()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Mars 5 Ultra doctor — {'OK' if report['ok'] else 'ATTENTION REQUIRED'}")
        for item in report["checks"]:
            mark = "OK  " if item["ok"] else "FAIL"
            print(f"[{mark}] {item['name']}: {item['detail']}")
            if not item["ok"] and item.get("remediation"):
                print(f"       -> {item['remediation']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
