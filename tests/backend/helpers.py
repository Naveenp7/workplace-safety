from __future__ import annotations

import numpy as np

from app.vision.types import PersonDet


def standing_person(cx: float, top: float, height: float = 500, conf: float = 0.9) -> PersonDet:
    """Synthetic upright person with COCO keypoints, ``height`` px tall, head at ``top``."""
    s = height / 500.0
    rel = [
        (0, 40), (-10, 35), (10, 35), (-20, 40), (20, 40),       # nose, eyes, ears
        (-40, 100), (40, 100), (-50, 180), (50, 180),            # shoulders, elbows
        (-55, 250), (55, 250), (-25, 270), (25, 270),            # wrists, hips
        (-25, 370), (25, 370), (-25, 480), (25, 480),            # knees, ankles
    ]
    kps = np.array([[cx + dx * s, top + dy * s, 0.9] for dx, dy in rel], np.float32)
    bbox = np.array([cx - 70 * s, top, cx + 70 * s, top + height], np.float32)
    return PersonDet(bbox, conf, kps)


def lying_person(cx: float, cy: float, length: float = 480, conf: float = 0.9) -> PersonDet:
    """Synthetic person lying horizontally (head on the left)."""
    s = length / 480.0
    rel = [
        (-220, -5), (-225, -10), (-225, 0), (-215, -12), (-215, 8),
        (-160, -30), (-160, 30), (-100, -40), (-100, 40),
        (-60, -45), (-60, 45), (-10, -20), (-10, 20),
        (100, -20), (100, 20), (220, -20), (220, 20),
    ]
    kps = np.array([[cx + dx * s, cy + dy * s, 0.9] for dx, dy in rel], np.float32)
    bbox = np.array([cx - 240 * s, cy - 50 * s, cx + 240 * s, cy + 50 * s], np.float32)
    return PersonDet(bbox, conf, kps)
