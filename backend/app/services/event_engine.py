"""Turns incidents from the camera pipelines into logged events: cooldown/de-duplication,
annotated snapshots, DB insert, live broadcast and supervisor notifications."""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime
from typing import Optional

import cv2
import numpy as np

from app.config import settings
from app.db.session import SessionLocal
from app.models import SafetyEvent
from app.services.notifier import notifier
from app.services.settings_service import settings_service
from app.streaming.hub import hub
from app.streaming.pipeline import Incident
from app.vision.annotate import annotate, crop

logger = logging.getLogger(__name__)

COOLDOWN_FACTOR = {"fall_detected": 2.0, "obstacle_detected": 5.0, "unsafe_posture": 2.0}


def event_to_dict(e: SafetyEvent) -> dict:
    return {
        "id": e.id, "event_type": e.event_type, "severity": e.severity, "title": e.title,
        "description": e.description, "camera_id": e.camera_id, "camera_name": e.camera_name,
        "zone_id": e.zone_id, "zone_name": e.zone_name, "worker_id": e.worker_id, "worker_name": e.worker_name,
        "track_id": e.track_id, "confidence": e.confidence, "bbox": e.bbox, "details": e.details,
        "snapshot_path": e.snapshot_path, "crop_path": e.crop_path, "status": e.status, "notes": e.notes,
        "handled_by": e.handled_by,
        "acknowledged_at": e.acknowledged_at.isoformat() if e.acknowledged_at else None,
        "resolved_at": e.resolved_at.isoformat() if e.resolved_at else None,
        "timestamp": e.timestamp.isoformat() if e.timestamp else None,
    }


class EventEngine:
    def __init__(self) -> None:
        self.queue: Optional[asyncio.Queue] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self._last: dict[str, float] = {}
        self._task: Optional[asyncio.Task] = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.queue = asyncio.Queue(maxsize=500)
        self._task = loop.create_task(self._worker())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    # called from the inference thread
    def submit(self, incidents: list[Incident], frame: np.ndarray) -> None:
        if self.loop is None or self.queue is None:
            return
        fresh = [i for i in incidents if self._allowed(i, peek=True)]
        if not fresh:
            return
        self.loop.call_soon_threadsafe(self._put, (fresh, frame))

    def _put(self, item) -> None:
        try:
            self.queue.put_nowait(item)
        except asyncio.QueueFull:
            logger.warning("Event queue full - dropping incidents")

    def _keys(self, inc: Incident) -> list[str]:
        keys = [inc.key]
        if inc.track_id is not None:
            keys.append(f"{inc.event_type}:{inc.camera_id}:track{inc.track_id}:{inc.details.get('missing', '')}")
        return keys

    def _allowed(self, inc: Incident, peek: bool = False) -> bool:
        cooldown = float(settings_service.get("event_cooldown_seconds")) * COOLDOWN_FACTOR.get(inc.event_type, 1.0)
        now = time.time()
        keys = self._keys(inc)
        if any(now - self._last.get(k, 0) < cooldown for k in keys):
            return False
        if not peek:
            for k in keys:
                self._last[k] = now
            if len(self._last) > 5000:
                self._last = {k: v for k, v in self._last.items() if now - v < cooldown * 2}
        return True

    async def _worker(self) -> None:
        while True:
            incidents, frame = await self.queue.get()
            for inc in incidents:
                if not self._allowed(inc):
                    continue
                try:
                    await self.record(inc, frame)
                except Exception:
                    logger.exception("Failed to record incident %s", inc.key)

    async def record(self, inc: Incident, frame: Optional[np.ndarray]) -> SafetyEvent:
        snap, crop_rel = None, None
        if frame is not None:
            snap, crop_rel = await asyncio.to_thread(self._save_images, inc, frame)
        async with SessionLocal() as db:
            ev = SafetyEvent(
                event_type=inc.event_type, severity=inc.severity, title=inc.title, description=inc.description,
                camera_id=inc.camera_id if inc.camera_id and inc.camera_id > 0 else None, camera_name=inc.camera_name,
                zone_id=inc.zone_id, zone_name=inc.zone_name, worker_id=inc.worker_id, worker_name=inc.worker_name,
                track_id=inc.track_id, confidence=round(float(inc.confidence), 3), bbox=inc.bbox, details=inc.details,
                snapshot_path=snap, crop_path=crop_rel,
            )
            db.add(ev)
            await db.commit()
            await db.refresh(ev)
        logger.info("EVENT #%s %s [%s] cam=%s zone=%s worker=%s", ev.id, ev.event_type, ev.severity,
                    ev.camera_name, ev.zone_name or "-", ev.worker_name or "-")
        hub.broadcast({"type": "event", "event": event_to_dict(ev)})
        asyncio.create_task(notifier.dispatch(ev.id))
        return ev

    @staticmethod
    def _save_images(inc: Incident, frame: np.ndarray) -> tuple[str, Optional[str]]:
        day = datetime.now().strftime("%Y%m%d")
        folder = settings.SNAPSHOT_DIR / day
        folder.mkdir(parents=True, exist_ok=True)
        uid = uuid.uuid4().hex[:16]
        img = annotate(frame, inc.meta or {}, highlight_track=inc.track_id)
        cv2.imwrite(str(folder / f"{uid}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        crop_rel = None
        if inc.bbox:
            c = crop(img, inc.bbox, pad=0.25)
            if c.size:
                if c.shape[0] < 360:
                    s = 360 / c.shape[0]
                    c = cv2.resize(c, None, fx=s, fy=s)
                cv2.imwrite(str(folder / f"{uid}_crop.jpg"), c, [cv2.IMWRITE_JPEG_QUALITY, 88])
                crop_rel = f"/snapshots/{day}/{uid}_crop.jpg"
        return f"/snapshots/{day}/{uid}.jpg", crop_rel


event_engine = EventEngine()
