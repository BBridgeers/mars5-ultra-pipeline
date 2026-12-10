"""Read-only SDCP status for the Mars 5 Ultra.

Connects to ws://<host>:3030/websocket, sends Cmd 0 (refresh status), prints the response.
There is no upload or start-print path in this module, by design.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import websockets

from .protocol import WEBSOCKET_PATHS, WEBSOCKET_PORT, new_request, status_from_frame


async def fetch_status(host: str, mainboard_id: str, timeout: float = 10.0,
                       path: str | None = None, port: int = WEBSOCKET_PORT) -> dict:
    paths = (path,) if path else WEBSOCKET_PATHS
    last_error: Exception | None = None
    for candidate in paths:
        uri = f"ws://{host}:{port}{candidate}"
        try:
            async with websockets.connect(uri, open_timeout=timeout) as ws:
                request = new_request(mainboard_id)
                request_id = request["Data"]["RequestID"]
                await ws.send(json.dumps(request))
                deadline = asyncio.get_running_loop().time() + timeout
                while True:
                    remaining = deadline - asyncio.get_running_loop().time()
                    if remaining <= 0:
                        raise TimeoutError("no matching status response")
                    message = await asyncio.wait_for(ws.recv(), timeout=remaining)
                    if message == "pong":
                        continue
                    try:
                        frame = json.loads(message)
                    except Exception:
                        continue
                    data = frame.get("Data")
                    if isinstance(data, dict) and data.get("RequestID") == request_id:
                        return {"uri": uri, "frame": frame,
                                "status": status_from_frame(frame)}
        except Exception as exc:  # try the next known path
            last_error = exc
            continue
    raise RuntimeError(f"no SDCP status path answered: {last_error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only SDCP status")
    parser.add_argument("--host", required=True)
    parser.add_argument("--mainboard", required=True)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--path", choices=WEBSOCKET_PATHS)
    parser.add_argument("--port", type=int, default=WEBSOCKET_PORT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        result = asyncio.run(fetch_status(args.host, args.mainboard, args.timeout,
                                          args.path, args.port))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
