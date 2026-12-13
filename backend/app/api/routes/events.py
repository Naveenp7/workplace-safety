from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import admin_only, any_user, staff
from app.db.session import get_db
from app.models import Notification, SafetyEvent, User
from app.services.event_engine import event_to_dict
from app.streaming.hub import hub

router = APIRouter(prefix="/events", tags=["Events"])

STATUSES = ("open", "acknowledged", "resolved", "false_alarm")


class EventUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None


class BulkUpdate(BaseModel):
    ids: list[int]
    status: str


def _filtered(type: Optional[str], severity: Optional[str], status: Optional[str], camera_id: Optional[int],
              zone_id: Optional[int], worker_id: Optional[int], q: Optional[str],
              date_from: Optional[datetime], date_to: Optional[datetime]):
    query = select(SafetyEvent)
    if type:
        query = query.where(SafetyEvent.event_type.in_(type.split(",")))
    if severity:
        query = query.where(SafetyEvent.severity.in_(severity.split(",")))
    if status:
        query = query.where(SafetyEvent.status.in_(status.split(",")))
    if camera_id:
        query = query.where(SafetyEvent.camera_id == camera_id)
    if zone_id:
        query = query.where(SafetyEvent.zone_id == zone_id)
    if worker_id:
        query = query.where(SafetyEvent.worker_id == worker_id)
    if q:
        like = f"%{q}%"
        query = query.where(or_(SafetyEvent.title.ilike(like), SafetyEvent.worker_name.ilike(like),
                                SafetyEvent.zone_name.ilike(like), SafetyEvent.camera_name.ilike(like)))
    if date_from:
        query = query.where(SafetyEvent.timestamp >= date_from)
    if date_to:
        query = query.where(SafetyEvent.timestamp <= date_to)
    return query


@router.get("")
async def list_events(
    type: Optional[str] = None, severity: Optional[str] = None, status: Optional[str] = None,
    camera_id: Optional[int] = None, zone_id: Optional[int] = None, worker_id: Optional[int] = None,
    q: Optional[str] = None, date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500),
    _: User = Depends(any_user), db: AsyncSession = Depends(get_db),
):
    base = _filtered(type, severity, status, camera_id, zone_id, worker_id, q, date_from, date_to)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (await db.execute(base.order_by(SafetyEvent.timestamp.desc()).offset(skip).limit(limit))).scalars().all()
    return {"items": [event_to_dict(e) for e in rows], "total": total}


@router.get("/summary")
async def summary(_: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    start_today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    rows = (await db.execute(select(SafetyEvent.event_type, SafetyEvent.status, SafetyEvent.severity,
                                    SafetyEvent.timestamp))).all()
    today = [r for r in rows if r.timestamp >= start_today]
    by_type: dict[str, int] = {}
    for r in rows:
        by_type[r.event_type] = by_type.get(r.event_type, 0) + 1
    return {
        "total": len(rows),
        "open": sum(1 for r in rows if r.status == "open"),
        "critical_open": sum(1 for r in rows if r.status == "open" and r.severity in ("high", "critical")),
        "today": len(today),
        "today_by_type": {t: sum(1 for r in today if r.event_type == t) for t in {r.event_type for r in today}},
        "by_type": by_type,
    }


@router.get("/export.csv")
async def export_csv(
    type: Optional[str] = None, severity: Optional[str] = None, status: Optional[str] = None,
    camera_id: Optional[int] = None, q: Optional[str] = None,
    date_from: Optional[datetime] = None, date_to: Optional[datetime] = None,
    _: User = Depends(any_user), db: AsyncSession = Depends(get_db),
):
    base = _filtered(type, severity, status, camera_id, None, None, q, date_from, date_to)
    rows = (await db.execute(base.order_by(SafetyEvent.timestamp.desc()).limit(50000))).scalars().all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "Time", "Type", "Severity", "Title", "Worker", "Zone", "Camera", "Status", "Handled by", "Notes", "Snapshot"])
    for e in rows:
        w.writerow([e.id, e.timestamp.astimezone().strftime("%Y-%m-%d %H:%M:%S"), e.event_type, e.severity, e.title,
                    e.worker_name, e.zone_name, e.camera_name, e.status, e.handled_by, e.notes, e.snapshot_path or ""])
    buf.seek(0)
    name = f"safety_events_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/{event_id}")
async def get_event(event_id: int, _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    e = await db.get(SafetyEvent, event_id)
    if e is None:
        raise HTTPException(404, "Event not found")
    notes = (await db.execute(select(Notification).where(Notification.event_id == event_id)
                              .order_by(Notification.created_at))).scalars().all()
    return {**event_to_dict(e), "notifications": [
        {"id": n.id, "channel": n.channel, "recipient": n.recipient, "status": n.status, "error": n.error,
         "created_at": n.created_at} for n in notes]}


def _apply_status(e: SafetyEvent, status: str, user: User) -> None:
    if status not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    now = datetime.now(timezone.utc)
    e.status = status
    e.handled_by = user.full_name or user.username
    if status in ("acknowledged", "resolved", "false_alarm") and e.acknowledged_at is None:
        e.acknowledged_at = now
    if status in ("resolved", "false_alarm"):
        e.resolved_at = now
    if status == "open":
        e.acknowledged_at = e.resolved_at = None


@router.patch("/{event_id}")
async def update_event(event_id: int, body: EventUpdate, user: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    e = await db.get(SafetyEvent, event_id)
    if e is None:
        raise HTTPException(404, "Event not found")
    if body.status:
        _apply_status(e, body.status, user)
    if body.notes is not None:
        e.notes = body.notes
    await db.commit()
    await db.refresh(e)
    data = event_to_dict(e)
    hub.broadcast({"type": "event_updated", "event": data})
    return data


@router.post("/bulk")
async def bulk_update(body: BulkUpdate, user: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(SafetyEvent).where(SafetyEvent.id.in_(body.ids)))).scalars().all()
    for e in rows:
        _apply_status(e, body.status, user)
    await db.commit()
    hub.broadcast({"type": "events_bulk_updated", "ids": body.ids, "status": body.status})
    return {"updated": len(rows)}


@router.delete("/{event_id}")
async def delete_event(event_id: int, _: User = Depends(admin_only), db: AsyncSession = Depends(get_db)):
    e = await db.get(SafetyEvent, event_id)
    if e is None:
        raise HTTPException(404, "Event not found")
    await db.delete(e)
    await db.commit()
    return {"message": "Event deleted"}
