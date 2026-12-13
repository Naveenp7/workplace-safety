"""PPE association (pose-keypoint aware) and temporal smoothing.

* Helmets are matched to the *head* region derived from face/ear keypoints,
  vests to the *torso* region between shoulders and hips. Each item is given
  to at most one worker (best match), so one helmet can't make two people
  compliant.
* ``No-Helmet`` / ``No-Vest`` detections are used as negative evidence.
* Per-track exponential smoothing with hysteresis turns noisy per-frame
  evidence into a stable worn / not-worn decision.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from app.vision.tracker import Track
from app.vision.types import (
    L_EAR, L_EYE, L_HIP, L_SHOULDER, NOSE, R_EAR, R_EYE, R_HIP, R_SHOULDER,
    PersonDet, PPEDet, overlap_ratio,
)

ITEMS = ("helmet", "vest")


def head_region(p: PersonDet, frame_h: int) -> Optional[np.ndarray]:
    x1, y1, x2, y2 = p.bbox
    bw, bh = x2 - x1, y2 - y1
    head_pts = [k for k in (p.kp(NOSE), p.kp(L_EYE), p.kp(R_EYE), p.kp(L_EAR), p.kp(R_EAR)) if k is not None]
    ls, rs = p.kp(L_SHOULDER), p.kp(R_SHOULDER)
    shoulder_w = float(np.linalg.norm(ls - rs)) if ls is not None and rs is not None else 0.0

    if head_pts:
        pts = np.array(head_pts)
        cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
        le, re = p.kp(L_EAR), p.kp(R_EAR)
        ear_w = float(np.linalg.norm(le - re)) if le is not None and re is not None else 0.0
        hw = max(0.5 * shoulder_w, 1.3 * ear_w, 0.2 * bw, 8.0)
        hw = min(hw, 0.9 * bw if bw > 0 else hw)
        return np.array([cx - hw * 0.85, cy - hw * 1.35, cx + hw * 0.85, cy + hw * 0.55], dtype=np.float32)

    if y1 <= 2:  # head cut off by the top of the frame
        return None
    if ls is not None or rs is not None:
        sy = np.mean([k[1] for k in (ls, rs) if k is not None])
        sx = np.mean([k[0] for k in (ls, rs) if k is not None])
        hw = max(0.45 * shoulder_w, 0.22 * bw, 8.0)
        return np.array([sx - hw, max(y1 - 0.08 * bh, sy - hw * 2.6), sx + hw, sy], dtype=np.float32)
    # no keypoints (e.g. person from PPE model): top of the box
    return np.array([x1 + 0.12 * bw, y1 - 0.08 * bh, x2 - 0.12 * bw, y1 + 0.24 * bh], dtype=np.float32)


def torso_region(p: PersonDet, frame_h: int) -> Optional[np.ndarray]:
    x1, y1, x2, y2 = p.bbox
    bw, bh = x2 - x1, y2 - y1
    sh = [k for k in (p.kp(L_SHOULDER), p.kp(R_SHOULDER)) if k is not None]
    hp = [k for k in (p.kp(L_HIP), p.kp(R_HIP)) if k is not None]
    if sh:
        pts = np.array(sh + hp)
        sw = float(np.linalg.norm(sh[0] - sh[1])) if len(sh) == 2 else 0.35 * bw
        pad = max(0.25 * sw, 0.06 * bw)
        top = min(k[1] for k in sh) - 0.15 * sw
        if hp:
            bottom = max(k[1] for k in hp) + 0.15 * sw
        else:
            bottom = min(y2, min(k[1] for k in sh) + max(1.6 * sw, 0.35 * bh))
        return np.array([pts[:, 0].min() - pad, top, pts[:, 0].max() + pad, bottom], dtype=np.float32)
    if bh < 40:
        return None
    return np.array([x1 + 0.1 * bw, y1 + 0.15 * bh, x2 - 0.1 * bw, y1 + 0.62 * bh], dtype=np.float32)


def _match(items: list[PPEDet], regions: list[Optional[np.ndarray]]) -> dict[int, PPEDet]:
    """Greedy one-to-one assignment of items to person regions. Returns {person_index: item}."""
    cands = []
    for ii, item in enumerate(items):
        cx, cy = (item.bbox[0] + item.bbox[2]) / 2, (item.bbox[1] + item.bbox[3]) / 2
        for pi, r in enumerate(regions):
            if r is None:
                continue
            ov = overlap_ratio(item.bbox, r)
            inside = r[0] <= cx <= r[2] and r[1] <= cy <= r[3]
            if inside or ov >= 0.4:
                cands.append(((1.0 if inside else 0.0) + ov + 0.1 * item.conf, ii, pi))
    cands.sort(reverse=True)
    used_items, out = set(), {}
    for _, ii, pi in cands:
        if ii in used_items or pi in out:
            continue
        used_items.add(ii)
        out[pi] = items[ii]
    return out


class PPEAnalyzer:
    ALPHA = 0.35
    ON, OFF = 0.62, 0.38

    def observe(self, tracks: list[Track], ppe: list[PPEDet], frame_h: int, min_height: float) -> dict[int, dict]:
        """Update each track's smoothed PPE state; returns per-track matched boxes for display."""
        persons = [t.det for t in tracks]
        heads = [head_region(p, frame_h) for p in persons]
        torsos = [torso_region(p, frame_h) for p in persons]
        matched: dict[int, dict] = {t.id: {} for t in tracks}

        for item, kinds, regions in (("helmet", ("helmet", "no_helmet"), heads), ("vest", ("vest", "no_vest"), torsos)):
            assignment = _match([d for d in ppe if d.kind in kinds], regions)
            for pi, t in enumerate(tracks):
                st = t.state.setdefault("ppe", {i: {"ema": 0.5, "n": 0, "worn": None, "conf": 0.0} for i in ITEMS})[item]
                too_small = t.height < min_height
                region = regions[pi]
                det = assignment.get(pi)
                if det is not None:
                    obs, weight = (1.0, 0.6 + 0.4 * det.conf) if det.kind == item else (0.0, 0.5 + 0.4 * det.conf)
                    matched[t.id][item] = {"bbox": det.bbox.tolist(), "conf": round(det.conf, 3), "positive": det.kind == item}
                    if det.kind == item:
                        st["conf"] = max(st["conf"] * 0.9, det.conf)
                elif region is not None and not too_small:
                    obs, weight = 0.0, 0.45  # region visible, nothing found
                else:
                    continue  # can't judge this frame
                st["ema"] += self.ALPHA * weight * (obs - st["ema"])
                st["n"] += 1
                strong = det is not None and det.conf >= 0.6
                if st["n"] >= 3 or strong:
                    if st["ema"] >= self.ON or (strong and det.kind == item and st["worn"] is None):
                        st["worn"] = True
                    elif st["ema"] <= self.OFF:
                        st["worn"] = False
        return matched

    @staticmethod
    def status(track: Track, required: list[str]) -> tuple[str, list[str]]:
        st = track.state.get("ppe")
        if not st:
            return "verifying", []
        missing = [i for i in required if st[i]["worn"] is False]
        unknown = [i for i in required if st[i]["worn"] is None]
        if len(missing) >= 2:
            return "violation", missing
        if missing:
            return f"{missing[0]}_missing", missing
        if unknown:
            return "verifying", []
        return "compliant", []
