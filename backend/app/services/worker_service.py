"""Worker registry + face gallery management (enrolment, migration from the old dlib store)."""
from __future__ import annotations

import asyncio
import logging
import pickle
import uuid
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Worker, WorkerFace
from app.streaming.manager import camera_manager

logger = logging.getLogger(__name__)

WORKER_FACE_DIR = settings.FACE_DIR / "workers"


async def reload_gallery(db: AsyncSession) -> None:
    faces = camera_manager.faces
    if faces is None:
        return
    rows = (await db.execute(
        select(WorkerFace.worker_id, Worker.name, WorkerFace.embedding)
        .join(Worker, Worker.id == WorkerFace.worker_id).where(Worker.is_active == True)  # noqa: E712
    )).all()
    faces.set_gallery([(r[0], r[1], r[2]) for r in rows])


def decode_image(data: bytes) -> np.ndarray | None:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        try:  # HEIC/WebP/odd PNGs via Pillow, honouring EXIF rotation
            import io

            from PIL import Image, ImageOps
            pil = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
            img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        except Exception:
            return None
    return img


async def enroll(db: AsyncSession, worker: Worker, images: list[np.ndarray]) -> tuple[int, list[str]]:
    faces = camera_manager.faces
    if faces is None or not faces.available:
        return 0, ["Face recognition models are not available on the server"]
    folder = WORKER_FACE_DIR / str(worker.id)
    folder.mkdir(parents=True, exist_ok=True)
    added, errors = 0, []
    for i, img in enumerate(images, 1):
        emb, aligned, quality, err = await asyncio.to_thread(faces.enroll_image, img)
        if emb is None:
            errors.append(f"Photo {i}: {err}")
            continue
        path = folder / f"{uuid.uuid4().hex[:12]}.jpg"
        cv2.imwrite(str(path), aligned, [cv2.IMWRITE_JPEG_QUALITY, 92])
        db.add(WorkerFace(worker_id=worker.id, image_path=str(path), embedding=emb.astype(np.float32).tobytes(),
                          quality=quality))
        added += 1
    await db.commit()
    await reload_gallery(db)
    return added, errors


async def migrate_legacy(db: AsyncSession) -> None:
    """Import people registered with the old dlib-based system (face_data/encodings.pkl + images)."""
    legacy = settings.FACE_DIR / "encodings.pkl"
    if not legacy.exists():
        return
    if (await db.execute(select(Worker.id).limit(1))).first() is not None:
        return
    try:
        with open(legacy, "rb") as fh:
            persons = pickle.load(fh).get("persons", [])
    except Exception as exc:
        logger.warning("Legacy face data unreadable: %s", exc)
        return
    imported = 0
    for p in persons:
        paths = [Path(x) if Path(x).is_absolute() else settings.FACE_DIR.parent / x for x in p.get("image_paths", [])]
        images = [img for img in (cv2.imread(str(x)) for x in paths if x.exists()) if img is not None]
        worker = Worker(name=p.get("name", "Unknown"))
        db.add(worker)
        await db.commit()
        await db.refresh(worker)
        if images:
            await enroll(db, worker, images)
        imported += 1
    legacy.rename(legacy.with_suffix(".pkl.migrated"))
    logger.info("Migrated %d people from the legacy face database", imported)
