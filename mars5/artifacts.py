"""Content-addressed artifact storage for one job."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

SUBDIRS = ("source", "model", "repaired", "preview", "slice", "report")


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class JobWorkspace:
    def __init__(self, root: str | Path, job_id: str):
        self.root = Path(root).expanduser().resolve() / job_id
        for sub in SUBDIRS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    def path(self, subdir: str, name: str) -> Path:
        if subdir not in SUBDIRS:
            raise ValueError(f"unknown subdir {subdir}")
        target = (self.root / subdir / name).resolve()
        if self.root not in target.parents and target != self.root:
            raise ValueError("path escapes job workspace")
        return target

    def ingest(self, source: str | Path, subdir: str = "source",
               name: str | None = None) -> dict[str, Any]:
        source = Path(source)
        target = self.path(subdir, name or source.name)
        if source.resolve() != target:
            shutil.copy2(source, target)
        return {"path": str(target), "sha256": sha256_file(target),
                "bytes": target.stat().st_size}

    def write_json(self, name: str, data: Any, subdir: str = "report") -> dict[str, Any]:
        target = self.path(subdir, name)
        target.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        return {"path": str(target), "sha256": sha256_file(target),
                "bytes": target.stat().st_size}

    def manifest(self) -> list[dict[str, Any]]:
        out = []
        for sub in SUBDIRS:
            for p in sorted((self.root / sub).glob("*")):
                if p.is_file():
                    out.append({"subdir": sub, "name": p.name,
                                "sha256": sha256_file(p), "bytes": p.stat().st_size})
        return out
