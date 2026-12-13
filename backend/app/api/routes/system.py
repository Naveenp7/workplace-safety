"""Analytics, runtime settings and system status endpoints."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Optional

import psutil
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import admin_only, any_user
from app.config import settings
from app.db.session import get_db
from app.models import Camera, SafetyEvent, Supervisor, User, Worker, Zone
from app.services import analytics
from app.services.settings_service import PERFORMANCE_PRESETS, settings_service
from app.streaming.manager import camera_manager

router = APIRouter(tags=["System"])
STARTED = time.time()


@router.get("/health")
async def health():
    return {"status": "ok", "version": settings.VERSION, "models": camera_manager.model_status}


@router.get("/system/status")
async def system_status(_: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    det = camera_manager.detector
    faces = camera_manager.faces
    proc = psutil.Process()
    counts = {}
    for name, model in (("cameras", Camera), ("zones", Zone), ("workers", Worker), ("supervisors", Supervisor)):
        counts[name] = (await db.execute(select(func.count()).select_from(model))).scalar_one()
    counts["open_events"] = (await db.execute(select(func.count()).select_from(SafetyEvent)
                                              .where(SafetyEvent.status == "open"))).scalar_one()
    live = camera_manager.status()
    return {
        "version": settings.VERSION,
        "uptime_seconds": int(time.time() - STARTED),
        "model_status": camera_manager.model_status,
        "model_error": camera_manager.model_error,
        "models": det.info() if det else {},
        "ppe_model": bool(det and det.ppe_available),
        "object_model": bool(det and det.objects_available),
        "face_engine": {"available": bool(faces and faces.available), "embeddings": faces.gallery_size if faces else 0},
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory_percent": psutil.virtual_memory().percent,
        "process_memory_mb": round(proc.memory_info().rss / 1e6),
        "cpu_count": psutil.cpu_count(),
        "running_cameras": len(live),
        "cameras_live": live,
        "counts": counts,
        "performance_mode": settings_service.get("performance_mode"),
    }


@router.get("/settings")
async def get_settings(user: User = Depends(any_user)):
    return {"values": settings_service.all(), "presets": PERFORMANCE_PRESETS, "editable": user.role == "admin"}


@router.put("/settings")
async def update_settings(body: dict[str, Any], _: User = Depends(admin_only), db: AsyncSession = Depends(get_db)):
    before = settings_service.get("performance_mode")
    values = await settings_service.update(db, body)
    if settings_service.get("performance_mode") != before:
        camera_manager.reload_models()
    return {"values": values}


@router.get("/analytics/overview")
async def analytics_overview(days: int = Query(7, ge=1, le=365), camera_id: Optional[int] = None,
                             _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    return await analytics.overview(db, days, camera_id)


@router.get("/analytics/compliance")
async def analytics_compliance(hours: int = Query(24, ge=1, le=24 * 90), camera_id: Optional[int] = None,
                               _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    await _flush_live()
    return await analytics.compliance_series(db, hours, camera_id)


@router.get("/analytics/heatmap")
async def analytics_heatmap(camera_id: int, days: int = Query(7, ge=1, le=90), kind: str = "presence",
                            _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    await _flush_live()
    return await analytics.heatmap(db, camera_id, days, kind)


@router.get("/analytics/risk")
async def analytics_risk(days: int = Query(28, ge=7, le=365), _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    return await analytics.risk(db, days)


@router.get("/analytics/report")
async def analytics_report(days: int = Query(7, ge=1, le=365), _: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    await _flush_live()
    ov = await analytics.overview(db, days)
    rk = await analytics.risk(db, max(days, 28))
    comp = await analytics.compliance_series(db, days * 24)
    return {"overview": ov, "risk": rk, "compliance": comp, "insights": analytics.insights(ov, rk),
            "site_name": settings_service.get("site_name"), "generated_at": datetime.now(timezone.utc).isoformat()}


async def _flush_live() -> None:
    for pipe in list(camera_manager.pipelines.values()):
        await analytics.flush_pipeline(pipe)
