"""Threaded frame capture for webcams, IP/phone cameras (HTTP/RTSP), video files and browser-pushed frames.

Each source runs its own reader thread and only keeps the *latest* frame, so a
slow detector never builds up latency - it simply skips stale frames.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import urllib.request
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")


def normalize_uri(source_type: str, uri: str) -> str:
    uri = (uri or "").strip()
    if source_type == "ip" and uri:
        if "://" not in uri:
            uri = "http://" + uri
        scheme, rest = uri.split("://", 1)
        if "/" not in rest:  # bare host:port -> MJPEG path used by IP Webcam / DroidCam apps
            uri = f"{scheme}://{rest}/video"
    if source_type == "rtsp" and uri and "://" not in uri:
        uri = "rtsp://" + uri
    return uri


class FrameSource:
    """Common state for all sources: latest frame, sequence number, status and measured fps."""

    def __init__(self, camera_id: int, name: str):
        self.camera_id = camera_id
        self.name = name
        self.status = "starting"  # starting | live | reconnecting | error | ended | stopped
        self.error = ""
        self.fps = 0.0
        self.resolution: tuple[int, int] = (0, 0)
        self._frame: Optional[np.ndarray] = None
        self._seq = 0
        self._ts = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._fps_count = 0
        self._fps_t0 = time.time()

    def _publish(self, frame: np.ndarray) -> None:
        with self._lock:
            self._frame = frame
            self._seq += 1
            self._ts = time.time()
        self.resolution = (frame.shape[1], frame.shape[0])
        self.status, self.error = "live", ""
        self._fps_count += 1
        dt = time.time() - self._fps_t0
        if dt >= 2.0:
            self.fps = self._fps_count / dt
            self._fps_count, self._fps_t0 = 0, time.time()

    def latest(self) -> tuple[int, Optional[np.ndarray], float]:
        with self._lock:
            return self._seq, self._frame, self._ts

    def start(self) -> None:
        pass

    def stop(self) -> None:
        self._stop.set()
        self.status = "stopped"


class OpenCVSource(FrameSource):
    def __init__(self, camera_id: int, name: str, source_type: str, uri: str, loop_video: bool = True):
        super().__init__(camera_id, name)
        self.source_type = source_type
        self.uri = normalize_uri(source_type, uri)
        self.loop_video = loop_video
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name=f"capture-{self.camera_id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        super().stop()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

    # -- opening ---------------------------------------------------------
    def _open(self) -> Optional[cv2.VideoCapture]:
        if self.source_type == "webcam":
            index = int(self.uri or 0)
            backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_V4L2, cv2.CAP_ANY]
            for be in backends:
                cap = cv2.VideoCapture(index, be)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    ok, _ = cap.read()
                    if ok:
                        return cap
                cap.release()
            return None
        cap = cv2.VideoCapture(self.uri, cv2.CAP_FFMPEG) if self.source_type != "file" else cv2.VideoCapture(self.uri)
        if not cap.isOpened():
            cap.release()
            return None
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _run(self) -> None:
        if self.source_type == "ip" and self.uri.lower().split("?")[0].endswith((".jpg", ".jpeg")):
            return self._run_snapshot_poll()
        backoff = 1.0
        while not self._stop.is_set():
            self.status = "starting" if self._seq == 0 else "reconnecting"
            cap = self._open()
            if cap is None:
                self.status = "error"
                self.error = f"Cannot open {self.source_type} source '{self.uri}'"
                logger.warning("[cam %s] %s - retrying in %.0fs", self.camera_id, self.error, backoff)
                if self._stop.wait(backoff):
                    break
                backoff = min(backoff * 2, 15.0)
                continue
            backoff = 1.0
            file_fps = cap.get(cv2.CAP_PROP_FPS) if self.source_type == "file" else 0
            frame_period = 1.0 / file_fps if 1 <= file_fps <= 120 else (1 / 25 if self.source_type == "file" else 0)
            next_t = time.time()
            failures = 0
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    if self.source_type == "file":
                        if self.loop_video:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            continue
                        self.status = "ended"
                        cap.release()
                        return
                    failures += 1
                    if failures > 25:
                        break
                    time.sleep(0.04)
                    continue
                failures = 0
                self._publish(frame)
                if frame_period:  # play files in real time
                    next_t += frame_period
                    delay = next_t - time.time()
                    if delay > 0:
                        time.sleep(delay)
                    else:
                        next_t = time.time()
            cap.release()
            if not self._stop.is_set():
                self.status, self.error = "reconnecting", "Stream interrupted"
                logger.warning("[cam %s] stream lost, reconnecting", self.camera_id)
                self._stop.wait(1.0)

    def _run_snapshot_poll(self) -> None:
        while not self._stop.is_set():
            try:
                with urllib.request.urlopen(self.uri, timeout=5) as r:
                    data = np.frombuffer(r.read(), np.uint8)
                frame = cv2.imdecode(data, cv2.IMREAD_COLOR)
                if frame is not None:
                    self._publish(frame)
                self._stop.wait(0.08)
            except Exception as exc:
                self.status, self.error = "reconnecting", str(exc)
                self._stop.wait(2.0)


class PushSource(FrameSource):
    """Frames pushed over WebSocket by the phone-camera web page."""

    def __init__(self, camera_id: int, name: str):
        super().__init__(camera_id, name)
        self.status = "waiting"
        self.last_push = 0.0

    def push_jpeg(self, data: bytes) -> bool:
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return False
        self.last_push = time.time()
        self._publish(frame)
        return True

    def check_timeout(self) -> None:
        if self.status == "live" and time.time() - self.last_push > 5:
            self.status, self.error = "waiting", "Phone disconnected"


def make_source(camera_id: int, name: str, source_type: str, uri: str, loop_video: bool = True) -> FrameSource:
    if source_type == "browser":
        return PushSource(camera_id, name)
    return OpenCVSource(camera_id, name, source_type, uri, loop_video)


def grab_single_frame(source_type: str, uri: str, timeout: float = 10.0) -> tuple[Optional[np.ndarray], str]:
    """Open a source briefly and return one frame (used by 'Test connection')."""
    src = OpenCVSource(-1, "test", source_type, uri, loop_video=True)
    src.start()
    deadline = time.time() + timeout
    frame = None
    while time.time() < deadline:
        seq, f, _ = src.latest()
        if f is not None:
            frame = f
            break
        if src.status == "error" and time.time() > deadline - timeout + 4:
            break
        time.sleep(0.1)
    err = src.error
    src.stop()
    return frame, ("" if frame is not None else (err or "No frames received"))
