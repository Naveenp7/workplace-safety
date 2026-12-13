from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.deps import user_from_token
from app.api.routes import auth, cameras, events, supervisors, system, workers, zones
from app.config import settings
from app.core.logging import setup_logging
from app.core.security import hash_password
from app.db.session import Base, SessionLocal, engine
from app.models import User
from app.services import camera_service, worker_service
from app.services.analytics import flush_pipeline
from app.services.event_engine import event_engine
from app.services.notifier import notifier
from app.services.settings_service import settings_service
from app.streaming.hub import hub
from app.streaming.manager import camera_manager

setup_logging(settings.LOG_LEVEL)
logger = logging.getLogger("safetyai")


async def init_database() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        if (await db.execute(select(User.id).limit(1))).first() is None:
            db.add(User(username=settings.ADMIN_USERNAME, full_name="Administrator", role="admin",
                        password_hash=hash_password(settings.ADMIN_PASSWORD), must_change_password=True))
            await db.commit()
            logger.warning("Created default admin account '%s' / '%s' - change the password after logging in",
                           settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)
        await settings_service.load(db)


async def periodic_flush() -> None:
    while True:
        await asyncio.sleep(60)
        for pipe in list(camera_manager.pipelines.values()):
            await flush_pipeline(pipe, include_current=False)


def create_app(detector=None, autostart: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        loop = asyncio.get_running_loop()
        hub.loop = loop
        await init_database()
        event_engine.start(loop)
        camera_manager.on_incidents = event_engine.submit
        camera_manager.start(detector)
        async with SessionLocal() as db:
            await worker_service.migrate_legacy(db)
            await worker_service.reload_gallery(db)
            if autostart:
                await camera_service.autostart(db)
        flusher = asyncio.create_task(periodic_flush())
        logger.info("SafetyAI backend ready")
        yield
        flusher.cancel()
        for pipe in list(camera_manager.pipelines.values()):
            await flush_pipeline(pipe)
        camera_manager.shutdown()
        await event_engine.stop()
        await notifier.close()

    app = FastAPI(title=settings.APP_NAME, version=settings.VERSION, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"],
                       expose_headers=["X-Frame-Size", "X-Captured-At", "Content-Disposition"])
    app.add_middleware(GZipMiddleware, minimum_size=2048)
    app.mount("/snapshots", StaticFiles(directory=settings.SNAPSHOT_DIR), name="snapshots")

    for r in (auth.router, cameras.router, zones.router, events.router, workers.router, supervisors.router, system.router):
        app.include_router(r, prefix="/api")

    @app.websocket("/ws/live")
    async def ws_live(ws: WebSocket, token: str = ""):
        user = await user_from_token(token)
        if user is None:
            await ws.close(code=4401)
            return
        await ws.accept()
        await hub.serve(ws, user)

    @app.websocket("/ws/ingest/{camera_id}")
    async def ws_ingest(ws: WebSocket, camera_id: int, token: str = ""):
        """Phone-browser camera: receives JPEG frames as binary messages."""
        from app.core.security import ingest_token_camera

        allowed = ingest_token_camera(token) == camera_id
        if not allowed:
            user = await user_from_token(token)
            allowed = user is not None and user["role"] in ("admin", "supervisor")
        if not allowed:
            await ws.close(code=4401)
            return
        await ws.accept()
        try:
            while True:
                data = await ws.receive_bytes()
                if not camera_manager.push_frame(camera_id, data):
                    await ws.send_json({"type": "error", "message": "Camera is not started or not a phone camera"})
        except Exception:
            pass

    _serve_dashboard(app)
    return app


def _serve_dashboard(app: FastAPI) -> None:
    """Serve the built React dashboard (frontend/dist) so one process runs everything - no Node.js needed."""
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    dist = settings.FRONTEND_DIST
    if not (dist / "index.html").exists():
        return
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith(("api/", "ws/", "snapshots/")):
            raise HTTPException(404)
        f = (root / path).resolve()
        if path and f.is_file() and root in f.parents:
            return FileResponse(f)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000)
