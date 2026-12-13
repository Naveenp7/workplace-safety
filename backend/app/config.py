"""Static (process-level) configuration loaded from environment / .env.

Runtime-tunable options (thresholds, notification channels, ...) live in the
database and are managed by ``app.services.settings_service``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    APP_NAME: str = "SafetyAI - Workplace Safety Intelligence"
    VERSION: str = "2.0.0"
    DEBUG: bool = False

    DATABASE_URL: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'data' / 'safety.db').as_posix()}"

    MODELS_DIR: Path = BACKEND_DIR / "models"
    DATA_DIR: Path = BACKEND_DIR / "data"
    SNAPSHOT_DIR: Path = BACKEND_DIR / "snapshots"
    UPLOAD_DIR: Path = BACKEND_DIR / "uploads"
    FACE_DIR: Path = BACKEND_DIR / "face_data"
    FRONTEND_DIST: Path = BACKEND_DIR.parent / "frontend" / "dist"  # built dashboard, served by the backend
    HTTP_PORT: int = 8000          # dashboard on this computer: http://localhost:8000
    PHONE_HTTPS_PORT: int = 0      # set by run.py (8443): HTTPS for phone cameras; 0 = not running

    # Model files (resolved inside MODELS_DIR when relative)
    POSE_MODEL: str = "yolov8n-pose.pt"
    PPE_MODEL: str = "construction_ppe_model.pt"
    OBJECT_MODEL: str = "yolov8n.pt"
    FACE_DETECT_MODEL: str = "face_detection_yunet_2023mar.onnx"
    FACE_RECOG_MODEL: str = "face_recognition_sface_2021dec.onnx"

    # auto | openvino | onnx | torch
    ACCELERATION: str = "auto"
    DEVICE: str = "auto"  # auto (Intel iGPU via OpenVINO if present, else CPU) | cpu | gpu | cuda

    # Auth
    SECRET_KEY: str = ""
    ACCESS_TOKEN_HOURS: int = 24 * 7
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin123"

    MAX_UPLOAD_SIZE_MB: int = 1024
    CORS_ORIGINS: Any = ["*"]
    LOG_LEVEL: str = "INFO"

    # Use a synthetic detector instead of YOLO models (tests / demo without weights)
    MOCK_DETECTOR: bool = False

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def ensure_async_sqlite(cls, v: str) -> str:
        if isinstance(v, str) and v.startswith("sqlite:///"):
            return v.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
        return v

    @field_validator("CORS_ORIGINS", mode="after")
    @classmethod
    def split_origins(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json
                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()] or ["*"]
        if isinstance(v, (list, tuple)):
            return [str(i) for i in v]
        return ["*"]

    def model_path(self, name: str) -> Path:
        p = Path(name)
        return p if p.is_absolute() else self.MODELS_DIR / p

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()

for _d in (settings.DATA_DIR, settings.SNAPSHOT_DIR, settings.UPLOAD_DIR, settings.FACE_DIR):
    _d.mkdir(parents=True, exist_ok=True)
