"""WebSocket fan-out: live video frames (binary) + JSON messages (alerts, status, notifications).

Binary frame packet: 4-byte big-endian JSON length | JSON metadata | JPEG bytes.
Slow clients only ever get the newest frame per camera (older ones are dropped).
"""
from __future__ import annotations

import asyncio
import json
import logging
import struct
from typing import Any, Optional

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class Client:
    def __init__(self, ws: WebSocket, user: dict):
        self.ws = ws
        self.user = user
        self.cameras: set[int] = set()
        self.video = True
        self.messages: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.frames: dict[int, bytes] = {}
        self.wake = asyncio.Event()
        self.closed = False

    async def sender(self) -> None:
        try:
            while not self.closed:
                await self.wake.wait()
                self.wake.clear()
                while not self.messages.empty():
                    await self.ws.send_text(self.messages.get_nowait())
                frames, self.frames = self.frames, {}
                for packet in frames.values():
                    await self.ws.send_bytes(packet)
        except Exception:
            self.closed = True


class Hub:
    def __init__(self) -> None:
        self.clients: list[Client] = []
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    def wants_video(self, camera_id: int) -> bool:
        return any(c.video and camera_id in c.cameras for c in self.clients if not c.closed)

    async def serve(self, ws: WebSocket, user: dict) -> None:
        client = Client(ws, user)
        self.clients.append(client)
        sender = asyncio.create_task(client.sender())
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                if msg.get("type") == "subscribe":
                    client.cameras = {int(c) for c in msg.get("cameras", [])}
                    client.video = bool(msg.get("video", True))
                elif msg.get("type") == "ping":
                    self._queue(client, {"type": "pong"})
        except Exception:
            pass
        finally:
            client.closed = True
            client.wake.set()
            sender.cancel()
            if client in self.clients:
                self.clients.remove(client)

    def _queue(self, client: Client, payload: dict) -> None:
        try:
            client.messages.put_nowait(json.dumps(payload, default=str))
        except asyncio.QueueFull:
            pass
        client.wake.set()

    # -- called on the event loop ------------------------------------------
    def broadcast(self, payload: dict, roles: Optional[set[str]] = None) -> None:
        for c in list(self.clients):
            if not c.closed and (roles is None or c.user.get("role") in roles):
                self._queue(c, payload)

    def publish_frame(self, camera_id: int, meta: dict, jpeg: Optional[bytes]) -> None:
        header = json.dumps(meta, separators=(",", ":"), default=str).encode()
        packet = struct.pack(">I", len(header)) + header + (jpeg or b"")
        meta_only = struct.pack(">I", len(header)) + header
        for c in list(self.clients):
            if c.closed or camera_id not in c.cameras:
                continue
            c.frames[camera_id] = packet if c.video and jpeg else meta_only
            c.wake.set()

    # -- thread-safe entry points (from capture / inference threads) -----------
    def publish_frame_threadsafe(self, camera_id: int, meta: dict, jpeg: Optional[bytes]) -> None:
        if self.loop:
            self.loop.call_soon_threadsafe(self.publish_frame, camera_id, meta, jpeg)

    def broadcast_threadsafe(self, payload: dict) -> None:
        if self.loop:
            self.loop.call_soon_threadsafe(self.broadcast, payload)


hub = Hub()
