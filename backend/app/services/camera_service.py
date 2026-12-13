from __future__ import annotations

import logging
import socket

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Camera, Zone
from app.services.analytics import flush_pipeline
from app.streaming.manager import camera_manager

logger = logging.getLogger(__name__)


async def zones_for(db: AsyncSession, camera_id: int) -> list[Zone]:
    return list((await db.execute(select(Zone).where(Zone.camera_id == camera_id))).scalars().all())


async def start(db: AsyncSession, cam: Camera) -> None:
    camera_manager.start_camera(cam, await zones_for(db, cam.id))


async def stop(camera_id: int) -> None:
    pipe = camera_manager.stop_camera(camera_id)
    if pipe is not None:
        await flush_pipeline(pipe)


async def refresh_zones(db: AsyncSession, camera_id: int | None) -> None:
    if camera_id is not None and camera_manager.is_running(camera_id):
        camera_manager.set_zones(camera_id, await zones_for(db, camera_id))


async def autostart(db: AsyncSession) -> None:
    cams = (await db.execute(select(Camera).where(Camera.enabled == True))).scalars().all()  # noqa: E712
    for cam in cams:
        try:
            await start(db, cam)
        except Exception:
            logger.exception("Autostart failed for camera %s", cam.id)


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"
