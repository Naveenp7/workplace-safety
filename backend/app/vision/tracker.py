"""Lightweight multi-person tracker (IoU + centre distance, greedy matching).

Gives every worker a stable ``track_id`` so PPE state can be smoothed over
time and one person produces one alert, not one per frame.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

from app.vision.types import PersonDet, iou_matrix


@dataclass
class Track:
    id: int
    bbox: np.ndarray
    det: PersonDet
    first_seen: float
    last_seen: float
    hits: int = 1
    missed: int = 0
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(4, dtype=np.float32))
    # free-form per-analyzer state (ppe, pose, identity, zones...)
    state: dict[str, Any] = field(default_factory=dict)

    @property
    def age(self) -> float:
        return self.last_seen - self.first_seen

    @property
    def height(self) -> float:
        return float(self.bbox[3] - self.bbox[1])

    @property
    def foot_point(self) -> tuple[float, float]:
        ankles = [self.det.kp(15), self.det.kp(16)] if self.det.keypoints is not None else []
        ankles = [a for a in ankles if a is not None]
        if ankles:
            return float(np.mean([a[0] for a in ankles])), float(np.mean([a[1] for a in ankles]))
        return float((self.bbox[0] + self.bbox[2]) / 2), float(self.bbox[3])


class Tracker:
    def __init__(self, max_age_s: float = 1.5, iou_threshold: float = 0.25):
        self.max_age_s = max_age_s
        self.iou_threshold = iou_threshold
        self.tracks: list[Track] = []
        self._ids = itertools.count(1)

    def update(self, persons: list[PersonDet], now: float) -> tuple[list[Track], list[Track]]:
        """Returns (active tracks matched this frame, tracks removed this frame)."""
        dets = np.array([p.bbox for p in persons], dtype=np.float32).reshape(-1, 4)
        predicted = np.array([t.bbox + t.velocity for t in self.tracks], dtype=np.float32).reshape(-1, 4)
        last = np.array([t.bbox for t in self.tracks], dtype=np.float32).reshape(-1, 4)

        matches: list[tuple[int, int]] = []
        unmatched_t = set(range(len(self.tracks)))
        unmatched_d = set(range(len(persons)))

        if len(self.tracks) and len(persons):
            scores = np.maximum(iou_matrix(predicted, dets), iou_matrix(last, dets))
            # centre-distance fallback for fast motion / low fps / posture changes (normalised by box size)
            dc = (dets[None, :, :2] + dets[None, :, 2:]) / 2
            size = np.maximum(np.maximum(last[:, None, 3] - last[:, None, 1], last[:, None, 2] - last[:, None, 0]), 1)
            dist = np.minimum(
                np.linalg.norm((predicted[:, None, :2] + predicted[:, None, 2:]) / 2 - dc, axis=2),
                np.linalg.norm((last[:, None, :2] + last[:, None, 2:]) / 2 - dc, axis=2),
            ) / size
            combined = np.where(scores >= self.iou_threshold, scores + 1.0, np.where(dist < 0.6, 0.5 - dist / 2, 0.0))
            for _ in range(min(len(self.tracks), len(persons))):
                ti, di = np.unravel_index(np.argmax(combined), combined.shape)
                if combined[ti, di] <= 0:
                    break
                matches.append((int(ti), int(di)))
                unmatched_t.discard(int(ti))
                unmatched_d.discard(int(di))
                combined[ti, :] = -1
                combined[:, di] = -1

        for ti, di in matches:
            t = self.tracks[ti]
            new_box = dets[di]
            delta = new_box - t.bbox
            limit = 0.25 * max(float(t.bbox[2] - t.bbox[0]), float(t.bbox[3] - t.bbox[1]), 1.0)
            # sudden shape changes (falls, bending) are not motion - don't extrapolate them
            t.velocity = np.zeros(4, np.float32) if np.abs(delta).max() > limit else 0.6 * t.velocity + 0.4 * delta
            t.bbox = new_box
            t.det = persons[di]
            t.last_seen = now
            t.hits += 1
            t.missed = 0

        for ti in unmatched_t:
            self.tracks[ti].missed += 1

        for di in unmatched_d:
            self.tracks.append(Track(next(self._ids), dets[di], persons[di], now, now))

        removed = [t for t in self.tracks if now - t.last_seen > self.max_age_s]
        self.tracks = [t for t in self.tracks if now - t.last_seen <= self.max_age_s]
        active = [t for t in self.tracks if t.last_seen == now]
        return active, removed

    def get(self, track_id: int) -> Optional[Track]:
        return next((t for t in self.tracks if t.id == track_id), None)
