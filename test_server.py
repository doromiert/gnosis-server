import asyncio
import unittest
from aiohttp.test_utils import TestServer, TestClient
from server import create_app


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = TestClient(TestServer(create_app()))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def connect(self, op, room="a" * 32):
        ws = await self.client.ws_connect("/session")
        await ws.send_json({"op": op, "room": room})
        welcome = await ws.receive_json()
        return ws, welcome

    async def test_approval_relay_and_host_shutdown(self):
        host, h = await self.connect("create")
        guest, g = await self.connect("join")
        self.assertEqual(g["host"], h["id"])
        await guest.send_json({"op": "relay", "to": h["id"], "box": "opaque"})
        self.assertEqual(await host.receive_json(), {"op": "relay", "from": g["id"], "box": "opaque"})
        await host.send_json({"op": "allow", "to": g["id"]})
        self.assertEqual(await guest.receive_json(), {"op": "allowed"})
        await host.send_json({"op": "relay", "to": g["id"], "box": "encrypted page"})
        self.assertEqual((await guest.receive_json())["box"], "encrypted page")
        await host.close()
        message = await asyncio.wait_for(guest.receive(), 1)
        self.assertEqual(message.data, 1001)

    async def test_guest_cannot_authorize_or_send_page_before_approval(self):
        host, h = await self.connect("create")
        guest, g = await self.connect("join")
        await guest.send_json({"op": "allow", "to": h["id"]})
        await guest.send_json({"op": "relay", "to": h["id"], "box": "x" * 5000})
        message = await asyncio.wait_for(guest.receive(), 1)
        self.assertEqual(message.data, 1008)
        await host.close()

    async def test_bad_room_and_absent_room(self):
        for room in ["../bad", "b" * 32]:
            ws = await self.client.ws_connect("/session")
            await ws.send_json({"op": "join", "room": room})
            self.assertEqual((await ws.receive()).data, 1008)
