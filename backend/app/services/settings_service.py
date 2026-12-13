"""Runtime settings stored in the database, cached in memory.

Every key has a default here; the DB only stores overrides. Reads are
synchronous (from the cache) so the vision threads can use them cheaply.
"""
from __future__ import annotations

import copy
import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SystemConfig

DEFAULTS: dict[str, Any] = {
    # --- detection ---
    "performance_mode": "balanced",      # speed | balanced | accuracy
    "person_confidence": 0.40,
    "ppe_confidence": 0.35,
    "required_ppe": ["helmet", "vest"],
    "ppe_enforcement": "everywhere",     # everywhere | ppe_zones_only
    "min_person_height": 70,             # px; smaller people are too far to judge PPE
    "violation_seconds": 3.0,            # PPE missing must persist this long before an event
    "event_cooldown_seconds": 60.0,      # same worker + same violation won't re-alert within this
    "obstacle_interval": 5,              # run object model every N processed frames per camera
    "restricted_seconds": 1.5,
    "fall_detection": True,
    "posture_detection": True,
    "unsafe_posture_seconds": 6.0,
    "face_recognition": True,
    "face_match_threshold": 0.42,        # SFace cosine similarity
    # --- streaming ---
    "stream_max_width": 960,
    "stream_quality": 72,
    # --- notifications ---
    "notify_in_app": True,
    "telegram_bot_token": "",
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_password": "",
    "smtp_from": "",
    "webhook_url": "",
    "public_base_url": "",               # e.g. http://192.168.1.10:3000 (links in messages)
    "site_name": "Main Site",
}

SECRET_KEYS = {"telegram_bot_token", "smtp_password"}

PERFORMANCE_PRESETS = {
    "speed": {"pose_imgsz": 416, "ppe_imgsz": 480, "object_imgsz": 416, "ppe_every": 2},
    "balanced": {"pose_imgsz": 480, "ppe_imgsz": 640, "object_imgsz": 480, "ppe_every": 1},
    "accuracy": {"pose_imgsz": 640, "ppe_imgsz": 800, "object_imgsz": 640, "ppe_every": 1},
}


class SettingsService:
    def __init__(self) -> None:
        self._values: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self._lock = threading.Lock()

    async def load(self, db: AsyncSession) -> None:
        rows = (await db.execute(select(SystemConfig))).scalars().all()
        with self._lock:
            for row in rows:
                if row.key in DEFAULTS:
                    self._values[row.key] = row.value

    def get(self, key: str) -> Any:
        with self._lock:
            return self._values.get(key, DEFAULTS.get(key))

    def all(self, include_secrets: bool = False) -> dict[str, Any]:
        with self._lock:
            data = copy.deepcopy(self._values)
        if not include_secrets:
            for k in SECRET_KEYS:
                data[k] = "********" if data.get(k) else ""
        return data

    def preset(self) -> dict[str, int]:
        return PERFORMANCE_PRESETS.get(self.get("performance_mode"), PERFORMANCE_PRESETS["balanced"])

    async def update(self, db: AsyncSession, updates: dict[str, Any]) -> dict[str, Any]:
        for key, value in updates.items():
            if key not in DEFAULTS:
                continue
            if key in SECRET_KEYS and value == "********":
                continue  # unchanged masked secret
            default = DEFAULTS[key]
            if isinstance(default, bool):
                value = bool(value)
            elif isinstance(default, int) and not isinstance(default, bool):
                value = int(value)
            elif isinstance(default, float):
                value = float(value)
            row = await db.get(SystemConfig, key)
            if row is None:
                db.add(SystemConfig(key=key, value=value))
            else:
                row.value = value
            with self._lock:
                self._values[key] = value
        await db.commit()
        return self.all()


settings_service = SettingsService()
