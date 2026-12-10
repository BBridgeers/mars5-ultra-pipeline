"""SDCP wire helpers for the Mars 5 Ultra. Read-only commands only.

Protocol evidence: cbd-tech SDCP v3.0.0 and nakomis/cthulhu's real Mars 5 Ultra captures
(firmware V1.5.0). This module intentionally has no upload, file-delete, or start-print
function.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

DISCOVERY_PORT = 3000
DISCOVERY_PAYLOAD = b"M99999"
WEBSOCKET_PORT = 3030
WEBSOCKET_PATHS = ("/websocket", "/ws", "/", "/api/websocket", "/sdcp")
CMD_REFRESH_STATUS = 0


def new_request(mainboard_id: str, cmd: int = CMD_REFRESH_STATUS) -> dict[str, Any]:
    """Build the SDCP request envelope observed on the Mars 5 Ultra."""
    return {
        "Id": uuid.uuid4().hex,
        "Topic": f"sdcp/request/{mainboard_id}",
        "Data": {
            "Cmd": cmd,
            "Data": {},
            "RequestID": uuid.uuid4().hex,
            "MainboardID": mainboard_id,
            "TimeStamp": int(time.time()),
            "From": 0,
        },
    }


def parse_discovery(raw: bytes | str) -> dict[str, Any] | None:
    try:
        obj = json.loads(raw)
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    data = obj.get("Data")
    if not isinstance(data, dict):
        return None
    ip = data.get("MainboardIP")
    mainboard = data.get("MainboardID")
    if not isinstance(ip, str) or not isinstance(mainboard, str):
        return None
    return {
        "id": obj.get("Id"),
        "address": ip,
        "mainboard_id": mainboard,
        "name": data.get("Name", ""),
        "machine_name": data.get("MachineName", ""),
        "brand_name": data.get("BrandName", ""),
        "protocol_version": data.get("ProtocolVersion", ""),
        "firmware_version": data.get("FirmwareVersion", ""),
    }


def status_from_frame(frame: dict[str, Any]) -> dict[str, Any] | None:
    """Return the inner status object when the frame answers a refresh."""
    if frame.get("Topic", "").startswith("sdcp/notice/"):
        return None
    data = frame.get("Data")
    if not isinstance(data, dict):
        return None
    inner = data.get("Data")
    if not isinstance(inner, dict):
        return None
    if data.get("Cmd") != CMD_REFRESH_STATUS:
        return None
    return inner
