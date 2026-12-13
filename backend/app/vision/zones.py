"""Zone geometry: worker membership, restricted-area intrusion and obstacle persistence."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from shapely.geometry import Point, Polygon, box
from shapely.prepared import prep

from app.vision.types import ObjectDet, iou


@dataclass
class ZoneShape:
    id: int
    name: str
    zone_type: str
    color: str
    threshold: float
    persistence_seconds: float
    authorized_workers: list[int]
    required_ppe: list[str]
    points_norm: list[dict]
    poly: Optional[Polygon] = None
    prepared: object = None
    size: tuple[int, int] = (0, 0)

    def scale(self, w: int, h: int) -> None:
        if self.size == (w, h) and self.poly is not None:
            return
        pts = [(p["x"] * w, p["y"] * h) for p in self.points_norm]
        poly = Polygon(pts) if len(pts) >= 3 else None
        if poly is not None and not poly.is_valid:
            poly = poly.buffer(0)
        self.poly = poly
        self.prepared = prep(poly) if poly is not None and not poly.is_empty else None
        self.size = (w, h)

    def contains(self, x: float, y: float) -> bool:
        return self.prepared is not None and self.prepared.contains(Point(x, y))


def build_zones(rows: list) -> list[ZoneShape]:
    out = []
    for z in rows:
        if not z.is_active or not z.points or len(z.points) < 3:
            continue
        out.append(ZoneShape(
            id=z.id, name=z.name, zone_type=z.zone_type, color=z.color,
            threshold=z.detection_threshold or 0.3, persistence_seconds=z.persistence_seconds or 5.0,
            authorized_workers=list(z.authorized_workers or []), required_ppe=list(z.required_ppe or []),
            points_norm=list(z.points),
        ))
    return out


@dataclass
class ObstacleTrack:
    label: str
    bbox: np.ndarray
    conf: float
    zone_id: int
    first_seen: float
    last_seen: float
    alerted: bool = False


@dataclass
class ObstacleMonitor:
    """Keeps obstacle detections inside walkway zones and reports ones that stay put."""

    tracks: list[ObstacleTrack] = field(default_factory=list)

    def update(self, objects: list[ObjectDet], zones: list[ZoneShape], now: float, ran: bool) -> list[ObstacleTrack]:
        walkways = [z for z in zones if z.zone_type == "walkway" and z.poly is not None]
        if ran:
            for obj in objects:
                ob = box(*obj.bbox)
                if ob.area <= 0:
                    continue
                for z in walkways:
                    if ob.intersection(z.poly).area / ob.area >= z.threshold:
                        match = next((t for t in self.tracks if t.zone_id == z.id and t.label == obj.label
                                      and iou(t.bbox, obj.bbox) > 0.3), None)
                        if match:
                            match.bbox, match.conf, match.last_seen = obj.bbox, max(match.conf, obj.conf), now
                        else:
                            self.tracks.append(ObstacleTrack(obj.label, obj.bbox, obj.conf, z.id, now, now))
                        break
            # objects missing for a while are gone (object model runs every few frames)
            self.tracks = [t for t in self.tracks if now - t.last_seen < 6.0]
        persist = {z.id: z.persistence_seconds for z in walkways}
        return [t for t in self.tracks if t.zone_id in persist and t.last_seen - t.first_seen >= persist[t.zone_id]]
