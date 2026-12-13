"""Face detection + recognition with OpenCV YuNet and SFace (fast on CPU, no dlib).

The gallery holds L2-normalised 128-d SFace embeddings for every enrolled
worker. Recognition is done on the head region of a tracked person and the
identity is confirmed by voting over several sightings.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class FaceMatch:
    bbox: list[float]
    worker_id: Optional[int]
    name: str
    score: float
    det_score: float


class FaceEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.available = False
        self.error = ""
        det_path = settings.model_path(settings.FACE_DETECT_MODEL)
        rec_path = settings.model_path(settings.FACE_RECOG_MODEL)
        try:
            self._det = cv2.FaceDetectorYN.create(str(det_path), "", (320, 320), 0.7, 0.3, 50)
            self._rec = cv2.FaceRecognizerSF.create(str(rec_path), "")
            self.available = True
        except Exception as exc:  # missing model file / old OpenCV
            self.error = str(exc)
            logger.error("Face models unavailable (%s): %s", det_path.name, exc)
        self._gallery = np.zeros((0, 128), dtype=np.float32)
        self._ids: list[int] = []
        self._names: dict[int, str] = {}

    # -- gallery ---------------------------------------------------------
    def set_gallery(self, entries: list[tuple[int, str, bytes]]) -> None:
        embs, ids, names = [], [], {}
        for wid, name, blob in entries:
            v = np.frombuffer(blob, dtype=np.float32)
            if v.shape[0] != 128:
                continue
            embs.append(v / (np.linalg.norm(v) + 1e-9))
            ids.append(wid)
            names[wid] = name
        with self._lock:
            self._gallery = np.array(embs, dtype=np.float32).reshape(-1, 128)
            self._ids = ids
            self._names = names
        logger.info("Face gallery: %d embeddings for %d workers", len(ids), len(names))

    @property
    def gallery_size(self) -> int:
        return len(self._ids)

    # -- primitives ------------------------------------------------------
    def detect(self, img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        with self._lock:
            self._det.setInputSize((w, h))
            _, faces = self._det.detect(img)
        return faces if faces is not None else np.zeros((0, 15), dtype=np.float32)

    def embed(self, img: np.ndarray, face: np.ndarray) -> np.ndarray:
        with self._lock:
            aligned = self._rec.alignCrop(img, face)
            feat = self._rec.feature(aligned)
        v = feat.reshape(-1).astype(np.float32)
        return v / (np.linalg.norm(v) + 1e-9)

    def identify(self, emb: np.ndarray) -> tuple[Optional[int], str, float]:
        with self._lock:
            gallery, ids, names = self._gallery, self._ids, self._names
        if len(ids) == 0:
            return None, "Unknown", 0.0
        sims = gallery @ emb
        best: dict[int, float] = {}
        for wid, s in zip(ids, sims):
            if s > best.get(wid, -1):
                best[wid] = float(s)
        wid, score = max(best.items(), key=lambda kv: kv[1])
        return wid, names.get(wid, "Unknown"), score

    # -- high level ------------------------------------------------------
    def recognize_region(self, frame: np.ndarray, region: np.ndarray) -> Optional[FaceMatch]:
        """Find the main face inside ``region`` (head area of a person) and identify it."""
        if not self.available:
            return None
        fh, fw = frame.shape[:2]
        x1, y1, x2, y2 = region
        w, h = x2 - x1, y2 - y1
        x1, y1 = int(max(0, x1 - 0.3 * w)), int(max(0, y1 - 0.2 * h))
        x2, y2 = int(min(fw, x2 + 0.3 * w)), int(min(fh, y2 + 0.4 * h))
        if x2 - x1 < 16 or y2 - y1 < 16:
            return None
        crop = frame[y1:y2, x1:x2]
        scale = 1.0
        if crop.shape[0] < 160:
            scale = 160.0 / crop.shape[0]
            crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
        faces = self.detect(crop)
        if len(faces) == 0:
            return None
        face = faces[np.argmax(faces[:, 2] * faces[:, 3])]
        if face[2] < 28 or face[14] < 0.75:
            return None
        emb = self.embed(crop, face)
        wid, name, score = self.identify(emb)
        fx, fy, fw_, fh_ = face[:4] / scale
        bbox = [float(x1 + fx), float(y1 + fy), float(x1 + fx + fw_), float(y1 + fy + fh_)]
        return FaceMatch(bbox, wid, name, score, float(face[14]))

    def enroll_image(self, img: np.ndarray) -> tuple[Optional[np.ndarray], Optional[np.ndarray], float, str]:
        """Returns (embedding, aligned face crop, quality, error)."""
        if not self.available:
            return None, None, 0.0, f"Face models unavailable: {self.error}"
        h, w = img.shape[:2]
        if max(h, w) > 1280:
            s = 1280 / max(h, w)
            img = cv2.resize(img, None, fx=s, fy=s)
        faces = self.detect(img)
        if len(faces) == 0 and min(img.shape[:2]) < 400:
            img = cv2.resize(img, None, fx=2, fy=2)
            faces = self.detect(img)
        if len(faces) == 0:
            return None, None, 0.0, "No face found - use a clear, front-facing photo"
        face = faces[np.argmax(faces[:, 2] * faces[:, 3])]
        if face[2] < 40:
            return None, None, 0.0, "Face too small - move closer to the camera"
        with self._lock:
            aligned = self._rec.alignCrop(img, face)
        emb = self.embed(img, face)
        blur = cv2.Laplacian(cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        quality = float(min(1.0, face[14]) * min(1.0, blur / 120.0))
        return emb, aligned, round(quality, 3), ""

    def name_of(self, worker_id: Optional[int]) -> str:
        return self._names.get(worker_id, "Unknown") if worker_id is not None else "Unknown"


class IdentityVoter:
    """Accumulates face sightings for a track and confirms an identity."""

    @staticmethod
    def update(track_state: dict, match: Optional[FaceMatch], now: float, threshold: float) -> None:
        st = track_state.setdefault("identity", {"votes": {}, "unknown": 0, "worker_id": None, "name": None,
                                                 "score": 0.0, "last_try": 0.0, "face_bbox": None, "face_at": 0.0})
        st["last_try"] = now
        if match is None:
            return
        st["face_bbox"], st["face_at"] = match.bbox, now
        if match.worker_id is not None and match.score >= threshold:
            st["votes"][match.worker_id] = st["votes"].get(match.worker_id, 0.0) + match.score
            best_id, best_v = max(st["votes"].items(), key=lambda kv: kv[1])
            hits_needed = 0.0 if match.score >= threshold + 0.15 else threshold * 1.8
            if best_v >= hits_needed:
                if st["worker_id"] != best_id:
                    st["worker_id"], st["name"] = best_id, match.name
                st["score"] = max(st["score"] * 0.8, match.score)
        else:
            st["unknown"] += 1
            if st["worker_id"] is None and st["unknown"] >= 3:
                st["name"] = "Unknown"
