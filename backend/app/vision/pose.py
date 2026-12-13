"""Posture classification and fall detection from YOLOv8-pose keypoints."""
from __future__ import annotations

import math
from collections import deque
from typing import Optional

import numpy as np

from app.vision.tracker import Track
from app.vision.types import L_ANKLE, L_HIP, L_KNEE, L_SHOULDER, R_ANKLE, R_HIP, R_KNEE, R_SHOULDER


def _mid(a, b):
    if a is not None and b is not None:
        return (a + b) / 2
    return a if a is not None else b


def torso_angle(track: Track) -> Optional[float]:
    """Angle of the hip->shoulder vector from vertical, in degrees (0 = upright, 90 = horizontal)."""
    p = track.det
    sh = _mid(p.kp(L_SHOULDER), p.kp(R_SHOULDER))
    hp = _mid(p.kp(L_HIP), p.kp(R_HIP))
    if sh is None or hp is None:
        return None
    dx, dy = sh[0] - hp[0], sh[1] - hp[1]
    if abs(dx) + abs(dy) < 4:
        return None
    return math.degrees(math.atan2(abs(dx), -dy)) if dy < 0 else 180 - math.degrees(math.atan2(abs(dx), dy))


def classify(track: Track) -> str:
    p = track.det
    w, h = track.bbox[2] - track.bbox[0], track.bbox[3] - track.bbox[1]
    aspect = w / max(h, 1)
    ang = torso_angle(track)
    if ang is None:
        return "lying" if aspect > 1.6 else "unknown"
    if ang >= 60 and aspect > 0.9:
        return "lying"
    hp = _mid(p.kp(L_HIP), p.kp(R_HIP))
    kn = _mid(p.kp(L_KNEE), p.kp(R_KNEE))
    an = _mid(p.kp(L_ANKLE), p.kp(R_ANKLE))
    if ang >= 40:
        return "bending"
    if hp is not None and kn is not None and an is not None:
        thigh = abs(kn[1] - hp[1])
        shin = abs(an[1] - kn[1])
        if shin > 0 and thigh < 0.45 * shin:
            return "crouching" if aspect > 0.75 else "sitting"
    return "standing"


class PoseAnalyzer:
    """Keeps a short per-track history to detect falls and prolonged unsafe postures."""

    def update(self, track: Track, now: float) -> dict:
        st = track.state.setdefault("pose", {
            "hist": deque(maxlen=40), "posture": "unknown", "since": now,
            "upright_at": None, "standing_h": None, "fall_flag": False, "fall_at": None,
        })
        posture = classify(track)
        if posture != st["posture"]:
            st["posture"], st["since"] = posture, now
        x1, y1, x2, y2 = track.bbox
        cy = (y1 + y2) / 2
        h = y2 - y1
        st["hist"].append((now, cy, h, posture))
        if posture == "standing":
            st["upright_at"] = now
            st["standing_h"] = h if st["standing_h"] is None else 0.8 * st["standing_h"] + 0.2 * h

        fall = False
        if posture == "lying":
            lying_for = now - st["since"]
            recent_upright = st["upright_at"] is not None and (st["since"] - st["upright_at"]) < 2.0
            drop = self._drop_speed(st, now)
            if recent_upright and lying_for >= 1.0 and drop > 0.25:
                fall = True
            elif lying_for >= 4.0:
                fall = True  # person down for a long time (fall may not have been seen)
        else:
            st["fall_flag"] = False
        if fall and not st["fall_flag"]:
            st["fall_flag"], st["fall_at"] = True, now

        return {
            "posture": posture,
            "posture_seconds": round(now - st["since"], 1),
            "fallen": st["fall_flag"],
            "torso_angle": None if (a := torso_angle(track)) is None else round(a, 1),
        }

    @staticmethod
    def _drop_speed(st: dict, now: float) -> float:
        """Max downward movement of the box centre within the last 1.5 s, in standing heights."""
        ref_h = st["standing_h"] or max((h for _, _, h, _ in st["hist"]), default=1)
        pts = [(t, cy) for t, cy, _, _ in st["hist"] if now - t <= 2.5]
        if len(pts) < 2 or ref_h <= 0:
            return 0.0
        start_cy = min(cy for _, cy in pts[: max(1, len(pts) // 2)])
        end_cy = max(cy for _, cy in pts[len(pts) // 2:])
        return float((end_cy - start_cy) / ref_h)
