from __future__ import annotations

import asyncio
import base64
import os
import uuid
from datetime import datetime
from typing import Optional

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_user, staff
from app.config import settings
from app.db.session import get_db
from app.models import Camera, User
from app.services import camera_service
from app.streaming.capture import grab_single_frame, normalize_uri
from app.streaming.manager import camera_manager

router = APIRouter(prefix="/cameras", tags=["Cameras"])

SOURCE_TYPES = ("webcam", "ip", "rtsp", "file", "browser")
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv"}


TEST_HINTS = {
    "webcam": "Check no other app (Zoom, Teams, Camera) is using the webcam, or try index 1.",
    "ip": "Check the phone app's server is started, the phone is on the same Wi-Fi, and the address matches the app.",
    "rtsp": "Check the IP, username/password and stream path; try the camera's sub-stream path.",
}


class CameraIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    source_type: str
    source_uri: str = ""
    location: str = ""
    enabled: bool = True
    loop_video: bool = True
    fps_limit: float = Field(default=10.0, ge=1, le=30)


class CameraPatch(BaseModel):
    name: Optional[str] = None
    source_type: Optional[str] = None
    source_uri: Optional[str] = None
    location: Optional[str] = None
    enabled: Optional[bool] = None
    loop_video: Optional[bool] = None
    fps_limit: Optional[float] = Field(default=None, ge=1, le=30)


class TestIn(BaseModel):
    source_type: str
    source_uri: str = ""


def camera_out(cam: Camera) -> dict:
    live = camera_manager.status().get(cam.id, {"running": False, "status": "stopped"})
    return {
        "id": cam.id, "name": cam.name, "source_type": cam.source_type, "source_uri": cam.source_uri,
        "location": cam.location, "enabled": cam.enabled, "loop_video": cam.loop_video, "fps_limit": cam.fps_limit,
        "created_at": cam.created_at, "live": live,
    }


def _validate(source_type: str, uri: str) -> str:
    if source_type not in SOURCE_TYPES:
        raise HTTPException(400, f"source_type must be one of {SOURCE_TYPES}")
    if source_type == "webcam":
        uri = (uri or "0").strip()
        if not uri.isdigit():
            raise HTTPException(400, "Webcam source must be a device index like 0 or 1")
    elif source_type in ("ip", "rtsp"):
        if not uri.strip():
            raise HTTPException(400, "Enter the camera stream URL")
        uri = normalize_uri(source_type, uri)
    elif source_type == "file":
        if not os.path.exists(uri):
            raise HTTPException(400, "Video file not found on the server")
    return uri


@router.get("")
async def list_cameras(_: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    cams = (await db.execute(select(Camera).order_by(Camera.id))).scalars().all()
    return [camera_out(c) for c in cams]


@router.post("")
async def create_camera(body: CameraIn, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    uri = _validate(body.source_type, body.source_uri)
    cam = Camera(**{**body.model_dump(), "source_uri": uri})
    db.add(cam)
    await db.commit()
    await db.refresh(cam)
    if cam.enabled:
        await camera_service.start(db, cam)
    return camera_out(cam)


@router.post("/upload")
async def upload_video(file: UploadFile = File(...), name: str = Form(""), _: User = Depends(staff),
                       db: AsyncSession = Depends(get_db)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(400, f"Unsupported video type {ext or '?'}")
    path = settings.UPLOAD_DIR / f"{uuid.uuid4().hex[:12]}{ext}"
    size = 0
    with open(path, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
                out.close()
                path.unlink(missing_ok=True)
                raise HTTPException(413, "File too large")
            out.write(chunk)
    cap = cv2.VideoCapture(str(path))
    ok = cap.isOpened() and cap.read()[0]
    cap.release()
    if not ok:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "Could not read this video file")
    cam = Camera(name=name or f"Video: {file.filename}", source_type="file", source_uri=str(path), enabled=True)
    db.add(cam)
    await db.commit()
    await db.refresh(cam)
    await camera_service.start(db, cam)
    return camera_out(cam)


@router.post("/test")
async def test_source(body: TestIn, _: User = Depends(staff)):
    uri = _validate(body.source_type, body.source_uri) if body.source_type != "browser" else ""
    if body.source_type == "browser":
        return {"ok": True, "message": "Phone browser cameras connect from the phone page"}
    if body.source_type == "webcam":
        running = [c for c, s in camera_manager.sources.items()
                   if getattr(s, "source_type", "") == "webcam" and getattr(s, "uri", "") == uri]
        if running:
            frame = camera_manager.latest_frame(running[0])
            if frame is not None:
                return _test_ok(frame, "Webcam already in use by a running camera")
    frame, err = await asyncio.to_thread(grab_single_frame, body.source_type, uri, 12.0)
    if frame is None:
        return {"ok": False, "message": f"{err}. {TEST_HINTS.get(body.source_type, '')}".strip(), "normalized_uri": uri}
    return _test_ok(frame, "Connected", uri)


def _test_ok(frame, message: str, uri: str = "") -> dict:
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (480, int(h * 480 / w))) if w > 480 else frame
    _, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return {"ok": True, "message": message, "resolution": [w, h], "normalized_uri": uri,
            "preview": "data:image/jpeg;base64," + base64.b64encode(buf).decode()}


@router.get("/network-info")
async def network_info(_: User = Depends(any_user)):
    ip = camera_service.lan_ip()
    https_port = settings.PHONE_HTTPS_PORT
    return {"lan_ip": ip, "frontend_port": 3000, "backend_port": settings.HTTP_PORT,
            "phone_port": https_port or 3000, "phone_https": bool(https_port)}


@router.get("/qr")
async def qr_code(text: str, _: User = Depends(any_user)):
    import io

    import qrcode
    import qrcode.image.svg

    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@router.post("/{camera_id}/ingest-token")
async def ingest_token(camera_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    """Short-lived token for the phone page link / QR code - it can only stream into this camera."""
    from app.core.security import create_ingest_token

    cam = await db.get(Camera, camera_id)
    if cam is None or cam.source_type != "browser":
        raise HTTPException(400, "Only phone-browser cameras use ingest links")
    return {"token": create_ingest_token(camera_id), "camera_name": cam.name}


@router.put("/{camera_id}")
async def update_camera(camera_id: int, body: CameraPatch, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(404, "Camera not found")
    data = body.model_dump(exclude_unset=True)
    source_changed = any(k in data and data[k] != getattr(cam, k) for k in ("source_type", "source_uri", "loop_video"))
    if "source_type" in data or "source_uri" in data:
        data["source_uri"] = _validate(data.get("source_type", cam.source_type), data.get("source_uri", cam.source_uri))
    for k, v in data.items():
        setattr(cam, k, v)
    await db.commit()
    await db.refresh(cam)
    if camera_manager.is_running(cam.id):
        if source_changed:
            await camera_service.stop(cam.id)
            await camera_service.start(db, cam)
        else:
            camera_manager.update_camera_meta(cam)
    return camera_out(cam)


@router.delete("/{camera_id}")
async def delete_camera(camera_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(404, "Camera not found")
    await camera_service.stop(camera_id)
    if cam.source_type == "file" and str(settings.UPLOAD_DIR) in cam.source_uri:
        try:
            os.remove(cam.source_uri)
        except OSError:
            pass
    await db.delete(cam)
    await db.commit()
    return {"message": "Camera deleted"}


@router.post("/{camera_id}/start")
async def start_camera(camera_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(404, "Camera not found")
    cam.enabled = True
    await db.commit()
    await camera_service.start(db, cam)
    return camera_out(cam)


@router.post("/{camera_id}/stop")
async def stop_camera(camera_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(404, "Camera not found")
    cam.enabled = False
    await db.commit()
    await camera_service.stop(camera_id)
    return camera_out(cam)


@router.get("/{camera_id}/snapshot")
async def snapshot(camera_id: int, _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    frame = camera_manager.latest_frame(camera_id)
    if frame is None:
        cam = await db.get(Camera, camera_id)
        if cam is None:
            raise HTTPException(404, "Camera not found")
        if cam.source_type == "browser":
            raise HTTPException(409, "Phone camera is not streaming yet")
        frame, err = await asyncio.to_thread(grab_single_frame, cam.source_type, cam.source_uri, 10.0)
        if frame is None:
            raise HTTPException(409, f"Camera unavailable: {err}")
    _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return Response(buf.tobytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "no-store", "X-Frame-Size": f"{frame.shape[1]}x{frame.shape[0]}",
                             "X-Captured-At": datetime.now().isoformat()})
