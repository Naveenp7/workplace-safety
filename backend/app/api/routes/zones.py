from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_user, staff
from app.db.session import get_db
from app.models import Camera, User, Zone
from app.services import camera_service

router = APIRouter(prefix="/zones", tags=["Zones"])

ZONE_TYPES = ("walkway", "restricted", "ppe_required", "work_area")


class Point(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class ZoneIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    zone_type: str
    camera_id: int
    points: list[Point]
    is_active: bool = True
    color: str = "#38bdf8"
    detection_threshold: float = Field(default=0.3, ge=0.05, le=1)
    persistence_seconds: float = Field(default=5.0, ge=0, le=3600)
    authorized_workers: list[int] = []
    required_ppe: list[str] = []

    @field_validator("zone_type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in ZONE_TYPES:
            raise ValueError(f"zone_type must be one of {ZONE_TYPES}")
        return v

    @field_validator("points")
    @classmethod
    def _pts(cls, v: list[Point]) -> list[Point]:
        if len(v) < 3:
            raise ValueError("A zone needs at least 3 points")
        return v


class ZonePatch(BaseModel):
    name: Optional[str] = None
    zone_type: Optional[str] = None
    points: Optional[list[Point]] = None
    is_active: Optional[bool] = None
    color: Optional[str] = None
    detection_threshold: Optional[float] = None
    persistence_seconds: Optional[float] = None
    authorized_workers: Optional[list[int]] = None
    required_ppe: Optional[list[str]] = None


def zone_out(z: Zone) -> dict:
    return {
        "id": z.id, "name": z.name, "zone_type": z.zone_type, "camera_id": z.camera_id, "points": z.points,
        "is_active": z.is_active, "color": z.color, "detection_threshold": z.detection_threshold,
        "persistence_seconds": z.persistence_seconds, "authorized_workers": z.authorized_workers or [],
        "required_ppe": z.required_ppe or [], "created_at": z.created_at,
    }


@router.get("")
async def list_zones(camera_id: Optional[int] = None, _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    q = select(Zone).order_by(Zone.id)
    if camera_id is not None:
        q = q.where(Zone.camera_id == camera_id)
    return [zone_out(z) for z in (await db.execute(q)).scalars().all()]


@router.post("")
async def create_zone(body: ZoneIn, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    if await db.get(Camera, body.camera_id) is None:
        raise HTTPException(400, "Camera not found")
    data = body.model_dump()
    data["points"] = [p.model_dump() for p in body.points]
    z = Zone(**data)
    db.add(z)
    await db.commit()
    await db.refresh(z)
    await camera_service.refresh_zones(db, z.camera_id)
    return zone_out(z)


@router.put("/{zone_id}")
async def update_zone(zone_id: int, body: ZonePatch, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    z = await db.get(Zone, zone_id)
    if z is None:
        raise HTTPException(404, "Zone not found")
    data = body.model_dump(exclude_unset=True)
    if "zone_type" in data and data["zone_type"] not in ZONE_TYPES:
        raise HTTPException(400, f"zone_type must be one of {ZONE_TYPES}")
    if "points" in data:
        if len(data["points"]) < 3:
            raise HTTPException(400, "A zone needs at least 3 points")
        data["points"] = [{"x": p["x"], "y": p["y"]} for p in data["points"]]
    for k, v in data.items():
        setattr(z, k, v)
    await db.commit()
    await db.refresh(z)
    await camera_service.refresh_zones(db, z.camera_id)
    return zone_out(z)


@router.delete("/{zone_id}")
async def delete_zone(zone_id: int, _: User = Depends(staff), db: AsyncSession = Depends(get_db)):
    z = await db.get(Zone, zone_id)
    if z is None:
        raise HTTPException(404, "Zone not found")
    cam_id = z.camera_id
    await db.delete(z)
    await db.commit()
    await camera_service.refresh_zones(db, cam_id)
    return {"message": "Zone deleted"}
