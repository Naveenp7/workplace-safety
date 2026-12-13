from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_user, staff
from app.db.session import get_db
from app.models import SafetyEvent, User, Worker, WorkerFace
from app.services import worker_service
from app.streaming.manager import camera_manager

router = APIRouter(prefix="/workers", tags=["Workers & Faces"])


class WorkerPatch(BaseModel):
    name: Optional[str] = None
    employee_code: Optional[str] = None
    department: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class FromCamera(BaseModel):
    camera_id: int


async def worker_out(db: AsyncSession, w: Worker) -> dict:
    faces = (await db.execute(select(WorkerFace).where(WorkerFace.worker_id == w.id).order_by(WorkerFace.id))).scalars().all()
    violations = (await db.execute(select(func.count()).select_from(SafetyEvent).where(
        SafetyEvent.worker_id == w.id, SafetyEvent.event_type == "ppe_violation"))).scalar_one()
    return {
        "id": w.id, "name": w.name, "employee_code": w.employee_code, "department": w.department, "phone": w.phone,
        "email": w.email, "notes": w.notes, "is_active": w.is_active, "created_at": w.created_at,
        "faces": [{"id": f.id, "quality": f.quality} for f in faces], "violations": violations,
    }


@router.get("")
async def list_workers(_: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Worker).order_by(Worker.name))).scalars().all()
    return [await worker_out(db, w) for w in rows]


@router.get("/status")
async def face_status(_: User = Depends(any_user)):
    fe = camera_manager.faces
    return {"available": bool(fe and fe.available), "error": fe.error if fe else "not started",
            "embeddings": fe.gallery_size if fe else 0}


@router.post("")
async def create_worker(
    name: str = Form(...), employee_code: str = Form(""), department: str = Form(""), phone: str = Form(""),
    email: str = Form(""), notes: str = Form(""), images: list[UploadFile] = File(default=[]),
    _: User = Depends(staff), db: AsyncSession = Depends(get_db),
):
    if not name.strip():
        raise HTTPException(400, "Name is required")
    decoded = [worker_service.decode_image(await f.read()) for f in images]
    w = Worker(name=name.strip(), employee_code=employee_code, department=department, phone=phone, email=email, notes=notes)
    db.add(w)
    await db.commit()
    await db.refresh(w)
    added, errors = 0, []
    valid = [img for img in decoded if img is not None]
    errors += [f"Photo {i + 1}: could not read image" for i, img in enumerate(decoded) if img is None]
    if valid:
        added, errs = await worker_service.enroll(db, w, valid)
        errors += errs
    return {"worker": await worker_out(db, w), "faces_added": added, "errors": errors}


@router.put("/{worker_id}")
async def update_worker(worker_id: int, body: WorkerPatch, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    w = await db.get(Worker, worker_id)
    if w is None:
        raise HTTPException(404, "Worker not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(w, k, v)
    await db.commit()
    await worker_service.reload_gallery(db)
    return await worker_out(db, w)


@router.delete("/{worker_id}")
async def delete_worker(worker_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    w = await db.get(Worker, worker_id)
    if w is None:
        raise HTTPException(404, "Worker not found")
    faces = (await db.execute(select(WorkerFace).where(WorkerFace.worker_id == worker_id))).scalars().all()
    for f in faces:
        try:
            os.remove(f.image_path)
        except OSError:
            pass
    await db.delete(w)
    await db.commit()
    await worker_service.reload_gallery(db)
    return {"message": "Worker deleted"}


@router.post("/{worker_id}/faces")
async def add_faces(worker_id: int, images: list[UploadFile] = File(...), _: User = Depends(staff),
                    db: AsyncSession = Depends(get_db)):
    w = await db.get(Worker, worker_id)
    if w is None:
        raise HTTPException(404, "Worker not found")
    decoded = [worker_service.decode_image(await f.read()) for f in images]
    errors = [f"Photo {i + 1}: could not read image" for i, img in enumerate(decoded) if img is None]
    added, errs = await worker_service.enroll(db, w, [i for i in decoded if i is not None])
    return {"worker": await worker_out(db, w), "faces_added": added, "errors": errors + errs}


@router.post("/{worker_id}/faces/from-camera")
async def add_face_from_camera(worker_id: int, body: FromCamera, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    w = await db.get(Worker, worker_id)
    if w is None:
        raise HTTPException(404, "Worker not found")
    frame = camera_manager.latest_frame(body.camera_id)
    if frame is None:
        raise HTTPException(409, "That camera is not running")
    added, errors = await worker_service.enroll(db, w, [frame.copy()])
    return {"worker": await worker_out(db, w), "faces_added": added, "errors": errors}


@router.delete("/faces/{face_id}")
async def delete_face(face_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    f = await db.get(WorkerFace, face_id)
    if f is None:
        raise HTTPException(404, "Face not found")
    try:
        os.remove(f.image_path)
    except OSError:
        pass
    await db.delete(f)
    await db.commit()
    await worker_service.reload_gallery(db)
    return {"message": "Face removed"}


@router.get("/faces/{face_id}/image")
async def face_image(face_id: int, _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    f = await db.get(WorkerFace, face_id)
    if f is None or not os.path.exists(f.image_path):
        raise HTTPException(404, "Face image not found")
    return FileResponse(f.image_path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
