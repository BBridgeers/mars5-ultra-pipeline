import asyncio
import json
import unittest

import websockets

from adapters.mars5_link.protocol import new_request, parse_discovery, status_from_frame
from adapters.mars5_link.status import fetch_status


class ProtocolTests(unittest.TestCase):
    def test_request_is_status_only(self):
        req = new_request("mb-123")
        self.assertEqual(req["Topic"], "sdcp/request/mb-123")
        self.assertEqual(req["Data"]["Cmd"], 0)
        self.assertEqual(req["Data"]["MainboardID"], "mb-123")
        self.assertEqual(req["Data"]["From"], 0)
        self.assertNotIn("File", json.dumps(req))

    def test_discovery_parser(self):
        raw = json.dumps({
            "Id": "outer",
            "Data": {
                "MainboardIP": "192.168.1.50",
                "MainboardID": "mb-123",
                "Name": "Mars",
                "MachineName": "ELEGOO Mars 5 Ultra",
                "BrandName": "ELEGOO",
                "ProtocolVersion": "3.0.0",
                "FirmwareVersion": "V1.5.0",
            },
        })
        parsed = parse_discovery(raw)
        self.assertEqual(parsed["address"], "192.168.1.50")
        self.assertEqual(parsed["mainboard_id"], "mb-123")
        self.assertEqual(parsed["machine_name"], "ELEGOO Mars 5 Ultra")

    def test_bad_discovery_is_none(self):
        self.assertIsNone(parse_discovery(b"not-json"))
        self.assertIsNone(parse_discovery(json.dumps({"Data": {}})))

    def test_status_frame_extraction(self):
        frame = {"Data": {"Cmd": 0, "RequestID": "r", "Data": {"PrintInfo": {"Status": 0}}}}
        self.assertEqual(status_from_frame(frame)["PrintInfo"]["Status"], 0)


class FakePrinterTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetch_status_against_fake_printer(self):
        async def handler(ws):
            async for message in ws:
                if message == "ping":
                    await ws.send("pong")
                    continue
                frame = json.loads(message)
                request_id = frame["Data"]["RequestID"]
                mainboard = frame["Data"]["MainboardID"]
                await ws.send(json.dumps({
                    "Id": "resp",
                    "Topic": f"sdcp/response/{mainboard}",
                    "Data": {
                        "Cmd": 0,
                        "RequestID": request_id,
                        "MainboardID": mainboard,
                        "Data": {"PrintInfo": {"Status": 0, "Filename": "rook.goo"}},
                    },
                }))

        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            result = await fetch_status("127.0.0.1", "mb-123", timeout=3, port=port)
            self.assertEqual(result["status"]["PrintInfo"]["Filename"], "rook.goo")


if __name__ == "__main__":
    unittest.main()
