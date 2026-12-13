from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

# COCO keypoint indices
NOSE, L_EYE, R_EYE, L_EAR, R_EAR = 0, 1, 2, 3, 4
L_SHOULDER, R_SHOULDER, L_ELBOW, R_ELBOW, L_WRIST, R_WRIST = 5, 6, 7, 8, 9, 10
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE = 11, 12, 13, 14, 15, 16
KP_CONF = 0.35


@dataclass
class PersonDet:
    bbox: np.ndarray                      # x1, y1, x2, y2
    conf: float
    keypoints: Optional[np.ndarray] = None  # (17, 3): x, y, conf

    def kp(self, idx: int) -> Optional[np.ndarray]:
        if self.keypoints is None:
            return None
        k = self.keypoints[idx]
        return k[:2] if k[2] >= KP_CONF else None


@dataclass
class PPEDet:
    kind: str           # helmet | vest | no_helmet | no_vest
    bbox: np.ndarray
    conf: float


@dataclass
class ObjectDet:
    label: str
    bbox: np.ndarray
    conf: float


@dataclass
class FrameDetections:
    persons: list[PersonDet] = field(default_factory=list)
    ppe: list[PPEDet] = field(default_factory=list)
    objects: list[ObjectDet] = field(default_factory=list)
    ppe_ran: bool = False
    objects_ran: bool = False
    timings: dict[str, float] = field(default_factory=dict)


def iou(a: np.ndarray, b: np.ndarray) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0:
        return 0.0
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return float(inter / ua) if ua > 0 else 0.0


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Vectorised IoU between (N,4) and (M,4) boxes."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)), dtype=np.float32)
    a = a[:, None, :]
    b = b[None, :, :]
    x1 = np.maximum(a[..., 0], b[..., 0])
    y1 = np.maximum(a[..., 1], b[..., 1])
    x2 = np.minimum(a[..., 2], b[..., 2])
    y2 = np.minimum(a[..., 3], b[..., 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[..., 2] - a[..., 0]) * (a[..., 3] - a[..., 1])
    area_b = (b[..., 2] - b[..., 0]) * (b[..., 3] - b[..., 1])
    return (inter / np.maximum(area_a + area_b - inter, 1e-6)).astype(np.float32)


def overlap_ratio(item: np.ndarray, region: np.ndarray) -> float:
    """Fraction of ``item`` box area that lies inside ``region``."""
    x1, y1 = max(item[0], region[0]), max(item[1], region[1])
    x2, y2 = min(item[2], region[2]), min(item[3], region[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area = max(1e-6, (item[2] - item[0]) * (item[3] - item[1]))
    return float(inter / area)
