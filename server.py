"""Gnosis session rendezvous and opaque encrypted relay. No page data is decoded here."""
import argparse
import asyncio
import json
import re
import secrets
import time
from dataclasses import dataclass, field
from aiohttp import web, WSMsgType

MAX_MESSAGE = 8 * 1024 * 1024
MAX_PEERS = 8
ROOM = re.compile(r"[a-f0-9]{32}\Z")


@dataclass
class Room:
    host: str
    peers: dict = field(default_factory=dict)
    allowed: set = field(default_factory=set)


def create_app():
    app = web.Application(client_max_size=MAX_MESSAGE)
    rooms, closed = {}, {}
    closing = set()

    async def close_peers(peers):
        await asyncio.gather(*(p.close(code=1001, message=b"Host stopped sharing") for p in peers), return_exceptions=True)

    async def cleanup(_):
        for task in list(closing):
            task.cancel()
        await asyncio.gather(*closing, return_exceptions=True)

    app.on_cleanup.append(cleanup)

    async def health(_):
        return web.json_response({"service": "gnosis-server", "version": 1})

    async def socket(request):
        ws = web.WebSocketResponse(max_msg_size=MAX_MESSAGE, heartbeat=25, compress=False)
        await ws.prepare(request)
        room = None
        peer = secrets.token_hex(16)
        room_id = ""
        try:
            first = await asyncio.wait_for(ws.receive_json(), timeout=10)
            room_id, op = first.get("room", ""), first.get("op")
            if not isinstance(room_id, str) or not ROOM.fullmatch(room_id):
                raise ValueError("Invalid session")
            now = time.monotonic()
            for key, expiry in list(closed.items()):
                if expiry < now:
                    del closed[key]
            if op == "create":
                if room_id in rooms or room_id in closed or len(rooms) >= 128 or len(closed) >= 4096:
                    raise ValueError("Session unavailable")
                room = rooms[room_id] = Room(peer)
            elif op == "join":
                room = rooms.get(room_id)
                if not room or len(room.peers) >= MAX_PEERS:
                    raise ValueError("Session ended or is full")
            else:
                raise ValueError("Invalid session operation")
            room.peers[peer] = ws
            await ws.send_json({"op": "welcome", "id": peer, "host": room.host})
            budget, window = 0, time.monotonic()
            async for message in ws:
                if message.type != WSMsgType.TEXT:
                    break
                if time.monotonic() - window >= 1:
                    budget, window = 0, time.monotonic()
                budget += len(message.data)
                if budget > 32 * 1024 * 1024:
                    raise ValueError("Session traffic limit exceeded")
                value = json.loads(message.data)
                target = value.get("to")
                if target not in room.peers or target == peer:
                    continue
                if value.get("op") == "allow" and peer == room.host:
                    room.allowed.add(target)
                    await room.peers[target].send_json({"op": "allowed"})
                elif value.get("op") == "kick" and peer == room.host:
                    await room.peers[target].close(code=1008, message=b"Removed by host")
                elif value.get("op") == "relay":
                    box = value.get("box")
                    if not isinstance(box, str) or len(box) > MAX_MESSAGE - 256:
                        raise ValueError("Invalid encrypted packet")
                    # Before approval only a small encrypted introduction can reach the host.
                    if peer != room.host and peer not in room.allowed and (target != room.host or len(box) > 4096):
                        raise ValueError("Host approval required")
                    if peer == room.host and target not in room.allowed:
                        raise ValueError("Guest has not been approved")
                    if peer != room.host and target != room.host:
                        raise ValueError("Guests communicate through the host")
                    await room.peers[target].send_json({"op": "relay", "from": peer, "box": box})
        except (ValueError, TypeError, AttributeError, asyncio.TimeoutError):
            await ws.close(code=1008, message=b"Session request rejected")
        finally:
            if room and peer in room.peers:
                del room.peers[peer]
                room.allowed.discard(peer)
                if peer == room.host:
                    rooms.pop(room_id, None)
                    closed[room_id] = time.monotonic() + 8 * 3600
                    # Request handlers can be cancelled on TCP disconnect. Cleanup must survive that request.
                    task = asyncio.create_task(close_peers(tuple(room.peers.values())))
                    closing.add(task)
                    task.add_done_callback(closing.discard)
                elif room.host in room.peers:
                    host_ws = room.peers[room.host]
                    if not host_ws.closed:
                        try:
                            await host_ws.send_json({"op": "left", "id": peer})
                        except ConnectionResetError:
                            pass
        return ws

    app.router.add_get("/health", health)
    app.router.add_get("/session", socket)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    web.run_app(create_app(), host=args.host, port=args.port, access_log=None)
