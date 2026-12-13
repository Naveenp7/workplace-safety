from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_user, staff
from app.db.session import get_db
from app.models import Notification, SafetyEvent, Supervisor, User
from app.services.notifier import notifier

router = APIRouter(tags=["Supervisors & Notifications"])

CHANNELS = ("in_app", "whatsapp")


class SupervisorIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    title: str = "Supervisor"
    phone: str = ""
    whatsapp_apikey: str = ""
    channels: list[str] = ["in_app"]
    receive_all: bool = False
    zone_ids: list[int] = []
    camera_ids: list[int] = []
    min_severity: str = "medium"
    event_types: list[str] = []
    is_active: bool = True


class SupervisorPatch(BaseModel):
    name: Optional[str] = None
    title: Optional[str] = None
    phone: Optional[str] = None
    whatsapp_apikey: Optional[str] = None
    channels: Optional[list[str]] = None
    receive_all: Optional[bool] = None
    zone_ids: Optional[list[int]] = None
    camera_ids: Optional[list[int]] = None
    min_severity: Optional[str] = None
    event_types: Optional[list[str]] = None
    is_active: Optional[bool] = None


HIDDEN = {"email", "telegram_chat_id"}  # columns of removed alert channels (kept so old databases still load)


def sup_out(s: Supervisor) -> dict:
    out = {c.name: getattr(s, c.name) for c in Supervisor.__table__.columns if c.name not in HIDDEN}
    out["channels"] = [c for c in (s.channels or []) if c in CHANNELS]
    return out


def _check(data: dict) -> None:
    bad = [c for c in data.get("channels") or [] if c not in CHANNELS]
    if bad:
        raise HTTPException(400, f"Unknown channel(s): {bad}")
    if data.get("min_severity") and data["min_severity"] not in ("low", "medium", "high", "critical"):
        raise HTTPException(400, "Invalid min_severity")


@router.get("/supervisors")
async def list_supervisors(_: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    return [sup_out(s) for s in (await db.execute(select(Supervisor).order_by(Supervisor.name))).scalars().all()]


@router.post("/supervisors")
async def create_supervisor(body: SupervisorIn, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    data = body.model_dump()
    _check(data)
    s = Supervisor(**data)
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return sup_out(s)


@router.put("/supervisors/{sup_id}")
async def update_supervisor(sup_id: int, body: SupervisorPatch, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    s = await db.get(Supervisor, sup_id)
    if s is None:
        raise HTTPException(404, "Supervisor not found")
    data = body.model_dump(exclude_unset=True)
    _check(data)
    for k, v in data.items():
        setattr(s, k, v)
    await db.commit()
    await db.refresh(s)
    return sup_out(s)


@router.delete("/supervisors/{sup_id}")
async def delete_supervisor(sup_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    s = await db.get(Supervisor, sup_id)
    if s is None:
        raise HTTPException(404, "Supervisor not found")
    await db.delete(s)
    await db.commit()
    return {"message": "Supervisor deleted"}


@router.post("/supervisors/{sup_id}/test")
async def test_supervisor(sup_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    s = await db.get(Supervisor, sup_id)
    if s is None:
        raise HTTPException(404, "Supervisor not found")
    return {"results": await notifier.send_test(s)}


@router.get("/notifications")
async def list_notifications(
    channel: Optional[str] = None, status: Optional[str] = None,
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500),
    _: User = Depends(any_user), db: AsyncSession = Depends(get_db),
):
    q = select(Notification, SafetyEvent.title, SafetyEvent.severity).outerjoin(
        SafetyEvent, SafetyEvent.id == Notification.event_id)
    if channel:
        q = q.where(Notification.channel == channel)
    if status:
        q = q.where(Notification.status == status)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(q.order_by(Notification.created_at.desc()).offset(skip).limit(limit))).all()
    return {"total": total, "items": [{
        "id": n.id, "event_id": n.event_id, "event_title": title, "severity": sev, "recipient": n.recipient,
        "channel": n.channel, "status": n.status, "error": n.error, "created_at": n.created_at,
    } for n, title, sev in rows]}
