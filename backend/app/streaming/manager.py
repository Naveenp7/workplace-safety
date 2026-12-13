"""Owns all running cameras and the single inference thread that serves them round-robin."""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

import cv2
import numpy as np

from app.config import settings
from app.services.settings_service import settings_service
from app.streaming.capture import FrameSource, PushSource, make_source
from app.streaming.hub import hub
from app.streaming.pipeline import CameraPipeline, Incident
from app.vision.detector import Detector, ScriptedDetector, torch_threads_setup
from app.vision.faces import FaceEngine
from app.vision.zones import build_zones

logger = logging.getLogger(__name__)


class CameraManager:
    def __init__(self) -> None:
        self.sources: dict[int, FrameSource] = {}
        self.pipelines: dict[int, CameraPipeline] = {}
        self.fps_limits: dict[int, float] = {}
        self._last_seq: dict[int, int] = {}
        self._last_proc: dict[int, float] = {}
        self._lock = threading.RLock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self.detector = None
        self.faces: Optional[FaceEngine] = None
        self.model_status = "not_loaded"   # loading | ready | error
        self.model_error = ""
        self.on_incidents: Callable[[list[Incident], np.ndarray], None] = lambda incs, frame: None
        self._errors: dict[int, float] = {}

    # -- lifecycle ------------------------------------------------------------
    def start(self, detector=None) -> None:
        self.faces = FaceEngine()
        if detector is not None:
            self.detector, self.model_status = detector, "ready"
        else:
            threading.Thread(target=self._load_models, name="model-loader", daemon=True).start()
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="inference", daemon=True)
        self._thread.start()

    def _load_models(self) -> None:
        self.model_status = "loading"
        try:
            torch_threads_setup()
            if settings.MOCK_DETECTOR:
                det = ScriptedDetector()
            else:
                det = Detector(settings_service.get, settings_service.preset)
            det.load_all()
            self.detector = det
            self.model_status = "ready"
            hub.broadcast_threadsafe({"type": "system", "model_status": "ready"})
        except Exception as exc:
            logger.exception("Model loading failed")
            self.model_status, self.model_error = "error", str(exc)

    def reload_models(self) -> None:
        """Called when the performance mode changes (input sizes change)."""
        if isinstance(self.detector, Detector):
            threading.Thread(target=self.detector.load_all, daemon=True).start()

    def shutdown(self) -> None:
        self._running = False
        for cam_id in list(self.sources):
            self.stop_camera(cam_id)
        if self._thread:
            self._thread.join(timeout=3)

    # -- cameras --------------------------------------------------------------
    def start_camera(self, cam, zones: list) -> None:
        with self._lock:
            if cam.id in self.sources:
                self.stop_camera(cam.id)
            src = make_source(cam.id, cam.name, cam.source_type, cam.source_uri, cam.loop_video)
            src.start()
            pipe = CameraPipeline(cam.id, cam.name, settings_service.get, settings_service.preset)
            pipe.set_zones(build_zones(zones))
            self.sources[cam.id] = src
            self.pipelines[cam.id] = pipe
            self.fps_limits[cam.id] = max(1.0, float(cam.fps_limit or 10))
            self._last_seq[cam.id] = 0
            self._last_proc[cam.id] = 0.0
        logger.info("Camera %s (%s) started: %s %s", cam.id, cam.name, cam.source_type, cam.source_uri)

    def stop_camera(self, camera_id: int) -> Optional[CameraPipeline]:
        with self._lock:
            src = self.sources.pop(camera_id, None)
            pipe = self.pipelines.pop(camera_id, None)
            self.fps_limits.pop(camera_id, None)
        if src:
            src.stop()
            logger.info("Camera %s stopped", camera_id)
        return pipe

    def update_camera_meta(self, cam) -> None:
        with self._lock:
            if cam.id in self.pipelines:
                self.pipelines[cam.id].camera_name = cam.name
                self.fps_limits[cam.id] = max(1.0, float(cam.fps_limit or 10))

    def set_zones(self, camera_id: int, zones: list) -> None:
        with self._lock:
            pipe = self.pipelines.get(camera_id)
            if pipe:
                pipe.set_zones(build_zones(zones))

    def is_running(self, camera_id: int) -> bool:
        return camera_id in self.sources

    def push_frame(self, camera_id: int, jpeg: bytes) -> bool:
        src = self.sources.get(camera_id)
        return isinstance(src, PushSource) and src.push_jpeg(jpeg)

    def latest_frame(self, camera_id: int) -> Optional[np.ndarray]:
        src = self.sources.get(camera_id)
        if not src:
            return None
        _, frame, _ = src.latest()
        return frame

    def status(self) -> dict[int, dict]:
        out = {}
        with self._lock:
            for cam_id, src in self.sources.items():
                pipe = self.pipelines.get(cam_id)
                meta = pipe.last_meta if pipe else {}
                out[cam_id] = {
                    "running": True,
                    "status": src.status,
                    "error": src.error,
                    "capture_fps": round(src.fps, 1),
                    "process_fps": meta.get("fps", 0.0),
                    "latency_ms": meta.get("latency_ms", 0.0),
                    "resolution": list(src.resolution),
                    "counts": meta.get("counts", {}),
                }
        return out

    # -- inference loop -----------------------------------------------------------
    def _loop(self) -> None:
        rr = 0
        while self._running:
            with self._lock:
                cams = list(self.sources.keys())
            if not cams:
                time.sleep(0.05)
                continue
            rr = (rr + 1) % len(cams)
            did = False
            for cam_id in cams[rr:] + cams[:rr]:
                src = self.sources.get(cam_id)
                pipe = self.pipelines.get(cam_id)
                if src is None or pipe is None:
                    continue
                if isinstance(src, PushSource):
                    src.check_timeout()
                seq, frame, _ = src.latest()
                now = time.time()
                if frame is None or seq == self._last_seq.get(cam_id):
                    continue
                if now - self._last_proc.get(cam_id, 0) < 1.0 / self.fps_limits.get(cam_id, 10):
                    continue
                self._last_seq[cam_id] = seq
                self._last_proc[cam_id] = now
                did = True
                try:
                    self._process(cam_id, pipe, frame)
                except Exception:
                    if time.time() - self._errors.get(cam_id, 0) > 10:
                        self._errors[cam_id] = time.time()
                        logger.exception("Processing failed on camera %s", cam_id)
            if not did:
                time.sleep(0.004)

    def _process(self, cam_id: int, pipe: CameraPipeline, frame: np.ndarray) -> None:
        if self.model_status == "ready" and self.detector is not None:
            meta, incidents = pipe.process(frame, self.detector, self.faces)
        else:
            h, w = frame.shape[:2]
            meta = {"camera_id": cam_id, "camera_name": pipe.camera_name, "ts": time.time(), "frame_w": w, "frame_h": h,
                    "fps": 0, "latency_ms": 0, "workers": [], "obstacles": [], "counts": {},
                    "zones": [{"id": z.id, "name": z.name, "type": z.zone_type, "color": z.color, "points": z.points_norm} for z in pipe.zones],
                    "notice": "AI models are loading..." if self.model_status == "loading" else f"AI unavailable: {self.model_error}"}
            incidents = []
        jpeg = None
        if hub.wants_video(cam_id):
            jpeg = self._encode(frame)
        hub.publish_frame_threadsafe(cam_id, meta, jpeg)
        if incidents:
            self.on_incidents(incidents, frame)

    @staticmethod
    def _encode(frame: np.ndarray) -> bytes:
        max_w = int(settings_service.get("stream_max_width") or 960)
        h, w = frame.shape[:2]
        if w > max_w:
            frame = cv2.resize(frame, (max_w, int(h * max_w / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, int(settings_service.get("stream_quality") or 72)])
        return buf.tobytes() if ok else b""


camera_manager = CameraManager()
