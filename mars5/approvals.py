"""Hash-bound, expiring, single-use operator approvals.

The approval secret is never stored in the repository. It is read from
MARS5_APPROVAL_SECRET, or from MARS5_APPROVAL_SECRET_FILE, or generated once under the
per-user data root (see ``mars5.paths``).

A token is bound to the job, the scope (transfer or start) and the exact sha256 of the
artifact being approved. Changing the slice invalidates the token. Consumption is atomic in
the ledger, so a token cannot be replayed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .ledger import Mars5Ledger, utc_now
from .paths import data_root

DEFAULT_SECRET_FILE = data_root() / ".mars5_approval_secret"
SCOPES = {"transfer", "start"}


class ApprovalError(RuntimeError):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def load_secret(path: str | Path | None = None) -> bytes:
    env = os.environ.get("MARS5_APPROVAL_SECRET")
    if env:
        return env.encode("utf-8")
    secret_path = Path(
        path
        or os.environ.get("MARS5_APPROVAL_SECRET_FILE")
        or DEFAULT_SECRET_FILE
    ).expanduser()
    if not secret_path.exists():
        secret_path.parent.mkdir(parents=True, exist_ok=True)
        secret_path.write_text(secrets.token_hex(32), encoding="utf-8")
        try:
            secret_path.chmod(0o600)
        except OSError:
            pass
    return secret_path.read_text(encoding="utf-8").strip().encode("utf-8")


def _sign(secret: bytes, body: str) -> str:
    return _b64(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())


def issue_token(ledger: Mars5Ledger, job_id: str, scope: str, artifact_sha256: str,
                ttl_seconds: int = 900, issued_by: str = "operator",
                secret: bytes | None = None) -> dict[str, Any]:
    if scope not in SCOPES:
        raise ApprovalError("scope must be transfer or start")
    if len(artifact_sha256) != 64 or not all(c in "0123456789abcdef" for c in artifact_sha256):
        raise ApprovalError("artifact_sha256 must be lowercase sha256 hex")
    job = ledger.job(job_id)
    required = "validated" if scope == "transfer" else "transferred"
    if job["status"] != required:
        raise ApprovalError(f"{scope} approval requires job status {required}, got {job['status']}")
    expires = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    payload = {
        "v": 1,
        "job_id": job_id,
        "scope": scope,
        "artifact_sha256": artifact_sha256,
        "expires_at": expires.isoformat(timespec="seconds"),
        "nonce": uuid.uuid4().hex,
    }
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    token = f"{body}.{_sign(secret or load_secret(), body)}"
    token_sha = hashlib.sha256(token.encode("ascii")).hexdigest()
    approval_id = ledger.record_approval(
        job_id=job_id, scope=scope, artifact_sha256=artifact_sha256,
        token_sha256=token_sha, issued_at=utc_now(),
        expires_at=expires.isoformat(timespec="seconds"), issued_by=issued_by,
    )
    return {"token": token, "approval_id": approval_id,
            "expires_at": expires.isoformat(timespec="seconds"), "scope": scope}


def verify_token(ledger: Mars5Ledger, token: str, scope: str, artifact_sha256: str,
                 secret: bytes | None = None, now: str | None = None) -> str:
    if scope not in SCOPES:
        raise ApprovalError("scope must be transfer or start")
    try:
        body, signature = token.split(".", 1)
    except ValueError as exc:
        raise ApprovalError("malformed token") from exc
    expected = _sign(secret or load_secret(), body)
    if not hmac.compare_digest(signature, expected):
        raise ApprovalError("bad signature")
    try:
        payload = json.loads(_unb64(body))
    except Exception as exc:
        raise ApprovalError("malformed payload") from exc
    if payload.get("v") != 1:
        raise ApprovalError("unsupported token version")
    if payload.get("scope") != scope:
        raise ApprovalError("scope mismatch")
    if payload.get("artifact_sha256") != artifact_sha256:
        raise ApprovalError("artifact hash mismatch")
    current = now or utc_now()
    if payload.get("expires_at", "") <= current:
        raise ApprovalError("token expired")
    token_sha = hashlib.sha256(token.encode("ascii")).hexdigest()
    job_id = ledger.consume_approval(token_sha, scope, artifact_sha256, now=current)
    if job_id is None:
        raise ApprovalError("token not found, already used, or does not match the ledger")
    return job_id
