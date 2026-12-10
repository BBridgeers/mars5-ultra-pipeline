"""Read-only SDCP discovery for the Mars 5 Ultra.

Broadcasts M99999 on UDP 3000 and prints every printer that answers. No control commands.
"""

from __future__ import annotations

import argparse
import json
import socket
import time

from .protocol import DISCOVERY_PAYLOAD, DISCOVERY_PORT, parse_discovery


def discover(timeout: float = 2.0, broadcast: str = "255.255.255.255") -> list[dict]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.2)
    found: dict[str, dict] = {}
    try:
        sock.bind(("", 0))
        sock.sendto(DISCOVERY_PAYLOAD, (broadcast, DISCOVERY_PORT))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                payload, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            parsed = parse_discovery(payload)
            if parsed:
                parsed.setdefault("source_address", addr[0])
                found[parsed["mainboard_id"]] = parsed
    finally:
        sock.close()
    return list(found.values())


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only SDCP discovery")
    parser.add_argument("--timeout", type=float, default=2.0)
    parser.add_argument("--broadcast", default="255.255.255.255")
    args = parser.parse_args()
    print(json.dumps(discover(args.timeout, args.broadcast), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
