"""Server-side drawing used for incident snapshots (the live view draws vector overlays in the browser)."""
from __future__ import annotations

import cv2
import numpy as np

STATUS_COLORS = {  # BGR
    "compliant": (94, 197, 34),
    "verifying": (184, 163, 148),
    "helmet_missing": (11, 158, 245),
    "vest_missing": (11, 158, 245),
    "violation": (68, 68, 239),
}
RED = (68, 68, 239)
AMBER = (11, 158, 245)


def _hex_to_bgr(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return b, g, r
    except Exception:
        return 248, 189, 56


def _label(img, text, x, y, color):
    font = cv2.FONT_HERSHEY_SIMPLEX
    k = max(0.6, img.shape[1] / 1280)          # readable on small and large frames
    scale, stroke, pad = 0.5 * k, max(1, round(1.2 * k)), round(4 * k)
    (tw, text_h), base = cv2.getTextSize(text, font, scale, stroke)
    x = int(min(max(0, x), img.shape[1] - tw - 2 * pad))
    y = int(max(text_h + 2 * pad, y))
    cv2.rectangle(img, (x, y - text_h - 2 * pad), (x + tw + 2 * pad, y), color, -1)
    # dark text on light badges, white text on dark ones
    fg = (20, 20, 20) if (0.114 * color[0] + 0.587 * color[1] + 0.299 * color[2]) > 150 else (255, 255, 255)
    cv2.putText(img, text, (x + pad, y - pad), font, scale, fg, stroke, cv2.LINE_AA)


def annotate(frame: np.ndarray, meta: dict, highlight_track: int | None = None) -> np.ndarray:
    img = frame.copy()
    h, w = img.shape[:2]
    overlay = img.copy()
    for z in meta.get("zones", []):
        pts = np.array([[p["x"] * w, p["y"] * h] for p in z["points"]], np.int32)
        if len(pts) >= 3:
            cv2.fillPoly(overlay, [pts], _hex_to_bgr(z["color"]))
    cv2.addWeighted(overlay, 0.18, img, 0.82, 0, img)
    for z in meta.get("zones", []):
        pts = np.array([[p["x"] * w, p["y"] * h] for p in z["points"]], np.int32)
        if len(pts) >= 3:
            cv2.polylines(img, [pts], True, _hex_to_bgr(z["color"]), 2, cv2.LINE_AA)
            _label(img, z["name"], int(pts[:, 0].min()), int(pts[:, 1].min()) + 2, _hex_to_bgr(z["color"]))

    for o in meta.get("obstacles", []):
        x1, y1, x2, y2 = map(int, o["bbox"])
        cv2.rectangle(img, (x1, y1), (x2, y2), AMBER, 2, cv2.LINE_AA)
        _label(img, f"Obstacle: {o['label']}", x1, y1 - 2, AMBER)

    for wk in meta.get("workers", []):
        x1, y1, x2, y2 = map(int, wk["bbox"])
        color = RED if wk.get("fallen") else STATUS_COLORS.get(wk["status"], (184, 163, 148))
        thick = 3 if wk["id"] == highlight_track else 2
        cv2.rectangle(img, (x1, y1), (x2, y2), color, thick, cv2.LINE_AA)
        for item in ("helmet", "vest"):
            box = wk.get(item, {}).get("bbox")
            if box:
                bx1, by1, bx2, by2 = map(int, box)
                ok = wk[item].get("positive", True)
                cv2.rectangle(img, (bx1, by1), (bx2, by2), (94, 197, 34) if ok else RED, 1, cv2.LINE_AA)
        name = wk.get("name") or f"Worker #{wk['id']}"
        status = wk["status"].replace("_", " ").upper()
        if wk.get("fallen"):
            status = "FALL DETECTED"
        _label(img, f"{name} | {status}", x1, y1 - 2, color)
    ts = meta.get("time_label", "")
    if ts:
        _label(img, f"{meta.get('camera_name', '')}  {ts}", 8, h - 8, (40, 40, 40))
    return img


def crop(frame: np.ndarray, bbox: list[float], pad: float = 0.15) -> np.ndarray:
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = bbox
    bw, bh = x2 - x1, y2 - y1
    x1, y1 = int(max(0, x1 - pad * bw)), int(max(0, y1 - pad * bh))
    x2, y2 = int(min(w, x2 + pad * bw)), int(min(h, y2 + pad * bh))
    if x2 <= x1 or y2 <= y1:
        return frame
    return frame[y1:y2, x1:x2]
