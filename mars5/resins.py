"""Persistent resin-profile registry for the Mars 5 Ultra pipeline.

The printer is fixed to the Elegoo Mars 5 Ultra in this release. Resin is intentionally not fixed:
the operator can keep several profile TOMLs, name them, record the bottle metadata, and switch the
default without editing code.

Commands:
    mars5-resin init
    mars5-resin list
    mars5-resin show <name>
    mars5-resin add <name> --profile path/to/resin.toml --label "..." --brand Elegoo ...
    mars5-resin use <name>

The registry lives at <MARS5_HOME>/config.json and profiles are copied to
<MARS5_HOME>/profiles/resins/<name>.toml. All paths are per-user and platform-native.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

from .paths import (data_root, default_resin, ensure_user_dirs, package_root,
                    profiles_root)

SUPPORTED_PRINTER = "elegoo-mars-5-ultra"
CONFIG_SCHEMA = 1
DEFAULT_PROFILE_NAME = "bench-rock"


class ResinError(ValueError):
    pass


def config_path() -> Path:
    return data_root() / "config.json"


def _bundled_profile() -> Path:
    candidates = [
        package_root() / "profiles" / "bench_resin.toml",
        Path(__file__).resolve().parent / "data" / "bench_resin.toml",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise ResinError("bundled bench resin profile is missing from the package")


def _default_config() -> dict[str, Any]:
    return {
        "schema": CONFIG_SCHEMA,
        "printer": SUPPORTED_PRINTER,
        "default_resin": DEFAULT_PROFILE_NAME,
        "resins": {
            DEFAULT_PROFILE_NAME: {
                "profile": "bench_resin.toml",
                "label": "Bench ROCK profile — not a production resin",
                "brand": "Elegoo",
                "type": "bench-only profile",
                "color": "Grey",
                "lot": None,
                "opened": None,
                "expiry": None,
                "notes": "Imported from Elegoo ROCK.goo for offline bench work only.",
            }
        },
    }


def ensure_config() -> dict[str, Any]:
    ensure_user_dirs()
    path = config_path()
    if not path.exists():
        profile_dir = profiles_root()
        profile_dir.mkdir(parents=True, exist_ok=True)
        target = profile_dir / "bench_resin.toml"
        if not target.exists():
            shutil.copy2(_bundled_profile(), target)
        path.write_text(json.dumps(_default_config(), indent=2), encoding="utf-8")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ResinError(f"config is not a JSON object: {path}")
    if data.get("printer") != SUPPORTED_PRINTER:
        raise ResinError(
            f"this release supports only {SUPPORTED_PRINTER}; config says {data.get('printer')!r}. "
            "Other printers are on the roadmap."
        )
    return data


def save_config(data: dict[str, Any]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _profile_path(entry: dict[str, Any]) -> Path:
    raw = Path(str(entry["profile"]))
    if raw.is_absolute():
        return raw
    candidate = profiles_root() / raw
    if candidate.exists():
        return candidate
    # A bundled profile may be referenced by basename before the installer copies it.
    return profiles_root() / raw


def list_resins(data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    data = data or ensure_config()
    rows = []
    for name, entry in sorted((data.get("resins") or {}).items()):
        rows.append({
            "name": name,
            "profile": str(_profile_path(entry)),
            "exists": _profile_path(entry).is_file(),
            "default": name == data.get("default_resin"),
            **{k: entry.get(k) for k in ("label", "brand", "type", "color", "lot",
                                        "opened", "expiry", "notes")},
        })
    return rows


def resolve_resin(value: str | None = None) -> dict[str, Any]:
    """Resolve a profile name, path, or MARS5_RESIN override to a concrete TOML."""
    data = ensure_config()
    raw = value or os.environ.get("MARS5_RESIN") or data.get("default_resin")
    if not raw:
        raise ResinError("no resin selected; run `mars5-resin use <name>` or pass --resin")
    candidate = Path(str(raw)).expanduser()
    if candidate.is_file():
        return {
            "name": candidate.stem,
            "profile": candidate.resolve(),
            "label": candidate.name,
            "source": "path",
            "metadata": {},
        }
    entry = (data.get("resins") or {}).get(str(raw))
    if not entry:
        available = ", ".join(sorted((data.get("resins") or {}).keys())) or "none"
        raise ResinError(f"unknown resin {raw!r}; available: {available}")
    profile = _profile_path(entry)
    if not profile.is_file():
        raise ResinError(f"resin profile for {raw!r} does not exist: {profile}")
    return {
        "name": str(raw),
        "profile": profile.resolve(),
        "label": entry.get("label") or str(raw),
        "source": "registry",
        "metadata": {k: entry.get(k) for k in
                     ("brand", "type", "color", "lot", "opened", "expiry", "notes")},
    }


def add_resin(
    name: str,
    profile: str | Path,
    *,
    label: str | None = None,
    brand: str | None = None,
    resin_type: str | None = None,
    color: str | None = None,
    lot: str | None = None,
    opened: str | None = None,
    expiry: str | None = None,
    notes: str | None = None,
    make_default: bool = False,
) -> dict[str, Any]:
    name = name.strip().lower().replace(" ", "-")
    if not name or "/" in name or "\\" in name:
        raise ResinError("resin name must be a simple slug")
    source = Path(profile).expanduser()
    if not source.is_file():
        raise ResinError(f"profile does not exist: {source}")
    try:
        parsed = tomllib.loads(source.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ResinError(f"profile is not valid TOML: {exc}") from exc
    if not isinstance(parsed, dict) or not parsed:
        raise ResinError("profile TOML is empty")
    data = ensure_config()
    target_dir = profiles_root() / "resins"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{name}.toml"
    shutil.copy2(source, target)
    data.setdefault("resins", {})[name] = {
        "profile": f"resins/{name}.toml",
        "label": label or name,
        "brand": brand,
        "type": resin_type,
        "color": color,
        "lot": lot,
        "opened": opened,
        "expiry": expiry,
        "notes": notes,
        "profile_sha256": __import__("hashlib").sha256(target.read_bytes()).hexdigest(),
    }
    if make_default:
        data["default_resin"] = name
    save_config(data)
    return resolve_resin(name)


def set_default(name: str) -> dict[str, Any]:
    data = ensure_config()
    if name not in (data.get("resins") or {}):
        raise ResinError(f"unknown resin {name!r}")
    data["default_resin"] = name
    save_config(data)
    return resolve_resin(name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mars5-resin", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create the per-user config if missing")
    sub.add_parser("list", help="list named resin profiles")
    p = sub.add_parser("show", help="show one resin profile")
    p.add_argument("name")
    p = sub.add_parser("use", help="set the default resin")
    p.add_argument("name")
    p = sub.add_parser("add", help="add or replace a named resin profile")
    p.add_argument("name")
    p.add_argument("--profile", required=True)
    p.add_argument("--label")
    p.add_argument("--brand")
    p.add_argument("--type", dest="resin_type")
    p.add_argument("--color")
    p.add_argument("--lot")
    p.add_argument("--opened")
    p.add_argument("--expiry")
    p.add_argument("--notes")
    p.add_argument("--default", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            data = ensure_config()
            print(json.dumps({"config": str(config_path()), "printer": data["printer"]}, indent=2))
        elif args.command == "list":
            print(json.dumps(list_resins(), indent=2))
        elif args.command == "show":
            print(json.dumps(resolve_resin(args.name), indent=2, default=str))
        elif args.command == "use":
            print(json.dumps(set_default(args.name), indent=2, default=str))
        elif args.command == "add":
            print(json.dumps(add_resin(
                args.name, args.profile, label=args.label, brand=args.brand,
                resin_type=args.resin_type, color=args.color, lot=args.lot,
                opened=args.opened, expiry=args.expiry, notes=args.notes,
                make_default=args.default,
            ), indent=2, default=str))
        else:
            parser.error("unknown command")
    except (OSError, ResinError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
