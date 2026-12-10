"""Cross-platform locations for Mars 5 Ultra pipeline data and tools.

The package never assumes the current working directory, a Windows ``Scripts`` folder, or a
repository checkout. Everything mutable lives under a per-user data root; the installer places
the pinned tool binaries there.

Environment overrides:
    MARS5_HOME          data root (default: platform user data directory + /mars5)
    MARS5_WORKSPACE     job workspace (default: <MARS5_HOME>/workspace)
    MARS5_TOOLS         tool directory (default: <MARS5_HOME>/tools)
    MARS5_PROFILES      profiles directory (default: <MARS5_HOME>/profiles)
    MARS5_DB            ledger path (default: <workspace>/ledger.db)
    MARS5_RESIN         default resin profile path
    MARS5_ENCRUST       Encrust executable override
    MARS5_UVTOOLS       UVtoolsCmd executable override
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _env(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else None


def package_root() -> Path:
    """Directory containing the installed package (or the repository root in a checkout)."""
    return Path(__file__).resolve().parents[1]


def data_root() -> Path:
    override = _env("MARS5_HOME")
    if override:
        return override
    home = Path.home()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        return base / "mars5"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "mars5"
    base = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    return base / "mars5"


def workspace_root() -> Path:
    return _env("MARS5_WORKSPACE") or data_root() / "workspace"


def tools_root() -> Path:
    return _env("MARS5_TOOLS") or data_root() / "tools"


def profiles_root() -> Path:
    return _env("MARS5_PROFILES") or data_root() / "profiles"


def default_db() -> Path:
    return _env("MARS5_DB") or workspace_root() / "ledger.db"


def default_resin() -> Path:
    override = _env("MARS5_RESIN")
    if override:
        return override
    candidates = [
        profiles_root() / "bench_resin.toml",
        package_root() / "profiles" / "bench_resin.toml",
        package_root() / "mars5" / "data" / "bench_resin.toml",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def _tool_names(name: str) -> tuple[str, ...]:
    if name == "encrust":
        return ("encrust.exe", "encrust")
    if name == "uvtools":
        return ("UVtoolsCmd.exe", "UVtoolsCmd")
    return (name, f"{name}.exe")


def find_tool(name: str) -> Path | None:
    """Find an installed tool without assuming an OS or checkout layout."""
    env_name = {"encrust": "MARS5_ENCRUST", "uvtools": "MARS5_UVTOOLS"}.get(name)
    if env_name:
        override = _env(env_name)
        if override and override.is_file():
            return override
    root = tools_root()
    for filename in _tool_names(name):
        direct = root / filename
        if direct.is_file():
            return direct
        for candidate in root.rglob(filename):
            if candidate.is_file():
                return candidate
        found = shutil.which(filename)
        if found:
            return Path(found)
    return None


def ensure_user_dirs() -> None:
    for path in (data_root(), workspace_root(), tools_root(), profiles_root()):
        path.mkdir(parents=True, exist_ok=True)
