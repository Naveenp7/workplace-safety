"""Per-camera analysis: detection -> tracking -> PPE / pose / identity / zones -> incidents + live metadata."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional

import numpy as np

from app.vision.faces import FaceEngine, IdentityVoter
from app.vision.pose import PoseAnalyzer
from app.vision.ppe import PPEAnalyzer, head_region
from app.vision.tracker import Track, Tracker
from app.vision.types import FrameDetections
from app.vision.zones import ObstacleMonitor, ZoneShape

SEVERITY = {
    "ppe_violation": "high",
    "restricted_area": "high",
    "fall_detected": "critical",
    "unsafe_posture": "medium",
    "obstacle_detected": "medium",
}
ITEM_LABEL = {"helmet": "Helmet", "vest": "Safety vest"}
HEAT_W, HEAT_H = 64, 36


@dataclass
class Incident:
    event_type: str
    severity: str
    key: str
    camera_id: int
    camera_name: str
    title: str
    description: str
    track_id: Optional[int] = None
    worker_id: Optional[int] = None
    worker_name: str = ""
    zone_id: Optional[int] = None
    zone_name: str = ""
    confidence: float = 0.0
    bbox: Optional[list] = None
    details: dict = field(default_factory=dict)
    frame: Optional[np.ndarray] = None
    meta: Optional[dict] = None


@dataclass
class StatsBucket:
    minute: int = 0
    frames: int = 0
    workers: int = 0
    compliant: int = 0
    helmet_missing: int = 0
    vest_missing: int = 0
    max_workers: int = 0


class CameraPipeline:
    def __init__(self, camera_id: int, camera_name: str, get_setting: Callable[[str], Any], preset: Callable[[], dict]):
        self.camera_id = camera_id
        self.camera_name = camera_name
        self._get = get_setting
        self._preset = preset
        self.tracker = Tracker()
        self.ppe = PPEAnalyzer()
        self.pose = PoseAnalyzer()
        self.obstacles = ObstacleMonitor()
        self.zones: list[ZoneShape] = []
        self.frame_index = 0
        self.proc_fps = 0.0
        self._fps_n, self._fps_t = 0, time.time()
        self.last_meta: dict = {}
        self.stats: list[StatsBucket] = []
        self._bucket = StatsBucket(minute=int(time.time() // 60))
        self.heat_presence = np.zeros((HEAT_H, HEAT_W), np.float32)
        self.heat_violation = np.zeros((HEAT_H, HEAT_W), np.float32)
        self._last_heat: dict[int, float] = {}

    def set_zones(self, zones: list[ZoneShape]) -> None:
        self.zones = zones

    # ------------------------------------------------------------------
    def process(self, frame: np.ndarray, detector, faces: Optional[FaceEngine]) -> tuple[dict, list[Incident]]:
        now = time.time()
        h, w = frame.shape[:2]
        self.frame_index += 1
        preset = self._preset()
        for z in self.zones:
            z.scale(w, h)

        has_walkway = any(z.zone_type == "walkway" for z in self.zones)
        run_ppe = self.frame_index % max(1, int(preset.get("ppe_every", 1))) == 0
        run_obj = has_walkway and getattr(detector, "objects_available", False) and \
            self.frame_index % max(1, int(self._get("obstacle_interval"))) == 0

        t0 = time.perf_counter()
        det: FrameDetections = detector.detect(frame, run_ppe=run_ppe, run_objects=run_obj)
        tracks, _removed = self.tracker.update(det.persons, now)

        min_h = float(self._get("min_person_height"))
        matched = self.ppe.observe(tracks, det.ppe, h, min_h) if det.ppe_ran else {t.id: {} for t in tracks}

        # identity: a couple of face lookups per frame, prioritising unidentified workers
        if faces is not None and faces.available and faces.gallery_size and self._get("face_recognition"):
            thr = float(self._get("face_match_threshold"))
            due = []
            for t in tracks:
                ident = t.state.get("identity", {})
                wait = 5.0 if ident.get("worker_id") else 0.6
                if now - ident.get("last_try", 0.0) >= wait and t.height >= 60:
                    due.append((ident.get("worker_id") is not None, ident.get("last_try", 0.0), t))
            for _, _, t in sorted(due, key=lambda d: (d[0], d[1]))[:2]:
                region = head_region(t.det, h)
                match = faces.recognize_region(frame, region) if region is not None else None
                IdentityVoter.update(t.state, match, now, thr)

        required = list(self._get("required_ppe") or [])
        enforcement = self._get("ppe_enforcement")
        incidents: list[Incident] = []
        workers_meta = []
        counts = {"workers": 0, "compliant": 0, "violations": 0, "verifying": 0}

        for t in tracks:
            if t.hits < 2 and t.age < 0.3:
                continue  # wait for a second sighting before reporting a new person
            fx, fy = t.foot_point
            in_zones = [z for z in self.zones if z.contains(fx, fy)]
            ppe_zones = [z for z in in_zones if z.zone_type == "ppe_required"]
            req = list(dict.fromkeys(required + [i for z in ppe_zones for i in z.required_ppe]))
            enforced = enforcement == "everywhere" or bool(ppe_zones)
            status, missing = PPEAnalyzer.status(t, req)
            pose = self.pose.update(t, now) if self._get("fall_detection") or self._get("posture_detection") else {}
            ident = t.state.get("identity", {})
            wid, wname = ident.get("worker_id"), ident.get("name")
            label_name = wname if wname and wname != "Unknown" else ""

            ppe_state = t.state.get("ppe", {})
            wm = {
                "id": t.id,
                "bbox": [round(float(v), 1) for v in t.bbox],
                "status": status if enforced or status in ("compliant", "verifying") else "not_required",
                "missing": missing,
                "enforced": enforced,
                "name": label_name,
                "worker_id": wid,
                "face_bbox": ident.get("face_bbox") if now - ident.get("face_at", 0) < 1.5 else None,
                "zones": [z.name for z in in_zones],
                "posture": pose.get("posture"),
                "fallen": pose.get("fallen", False),
                "helmet": {"worn": ppe_state.get("helmet", {}).get("worn"), **matched.get(t.id, {}).get("helmet", {})},
                "vest": {"worn": ppe_state.get("vest", {}).get("worn"), **matched.get(t.id, {}).get("vest", {})},
                "keypoints": t.det.keypoints[:, :3].round(1).tolist() if t.det.keypoints is not None else None,
            }
            workers_meta.append(wm)
            counts["workers"] += 1
            if wm["status"] == "compliant":
                counts["compliant"] += 1
            elif wm["status"] == "verifying":
                counts["verifying"] += 1
            elif wm["status"] in ("violation", "helmet_missing", "vest_missing"):
                counts["violations"] += 1

            self._heat(t.id, fx / w, fy / h, now, violated=bool(missing) and enforced)
            zone = (ppe_zones or in_zones or [None])[0]
            common = dict(camera_id=self.camera_id, camera_name=self.camera_name, track_id=t.id, worker_id=wid,
                          worker_name=label_name, zone_id=zone.id if zone else None, zone_name=zone.name if zone else "",
                          bbox=wm["bbox"])
            who = label_name or f"Unidentified worker (#{t.id})"
            where = f" in {zone.name}" if zone else ""

            # --- PPE violation ---------------------------------------------
            vs = t.state.setdefault("alerts", {})
            if missing and enforced:
                sig = "+".join(sorted(missing))
                if vs.get("ppe_sig") != sig:
                    vs["ppe_sig"], vs["ppe_since"] = sig, now
                if now - vs["ppe_since"] >= float(self._get("violation_seconds")):
                    items = ", ".join(ITEM_LABEL.get(i, i) for i in missing)
                    incidents.append(Incident(
                        "ppe_violation", SEVERITY["ppe_violation"],
                        f"ppe:{self.camera_id}:{wid if wid else 't' + str(t.id)}:{sig}",
                        title=f"PPE violation - missing {items}",
                        description=f"{who}{where} is not wearing: {items}.",
                        confidence=float(np.mean([1 - ppe_state[i]['ema'] for i in missing])) if ppe_state else 0.0,
                        details={"missing": missing, "required": req}, **common))
            else:
                vs.pop("ppe_sig", None)

            # --- restricted area -------------------------------------------
            for z in in_zones:
                if z.zone_type != "restricted":
                    continue
                if wid is not None and wid in z.authorized_workers:
                    continue
                k = f"restricted_since_{z.id}"
                vs.setdefault(k, now)
                if now - vs[k] >= float(self._get("restricted_seconds")):
                    incidents.append(Incident(
                        "restricted_area", SEVERITY["restricted_area"], f"restricted:{self.camera_id}:{z.id}:{wid or 't' + str(t.id)}",
                        title=f"Unauthorized entry - {z.name}", description=f"{who} entered restricted zone {z.name}.",
                        confidence=0.9, details={"zone_type": z.zone_type},
                        **{**common, "zone_id": z.id, "zone_name": z.name}))
            for k in [k for k in vs if k.startswith("restricted_since_")]:
                if int(k.rsplit("_", 1)[1]) not in {z.id for z in in_zones}:
                    vs.pop(k)

            # --- fall / posture --------------------------------------------
            if self._get("fall_detection") and pose.get("fallen") and not vs.get("fall_reported"):
                vs["fall_reported"] = True
                incidents.append(Incident(
                    "fall_detected", SEVERITY["fall_detected"], f"fall:{self.camera_id}:{t.id}",
                    title="Fall detected - worker down", description=f"{who}{where} appears to have fallen and is lying on the ground.",
                    confidence=0.85, details={"posture": pose.get("posture"), "torso_angle": pose.get("torso_angle")}, **common))
            if not pose.get("fallen"):
                vs.pop("fall_reported", None)
            if self._get("posture_detection") and pose.get("posture") == "bending" and \
                    pose.get("posture_seconds", 0) >= float(self._get("unsafe_posture_seconds")):
                incidents.append(Incident(
                    "unsafe_posture", SEVERITY["unsafe_posture"], f"posture:{self.camera_id}:{wid or 't' + str(t.id)}",
                    title="Unsafe posture - prolonged bending",
                    description=f"{who}{where} has been bending for {pose['posture_seconds']:.0f}s (lifting / ergonomic risk).",
                    confidence=0.7, details={"posture": "bending", "seconds": pose["posture_seconds"]}, **common))

        # --- obstacles in walkways -----------------------------------------
        obstacle_meta = []
        zone_by_id = {z.id: z for z in self.zones}
        for ob in self.obstacles.update(det.objects, self.zones, now, det.objects_ran):
            z = zone_by_id.get(ob.zone_id)
            secs = round(ob.last_seen - ob.first_seen, 1)
            obstacle_meta.append({"label": ob.label, "bbox": [round(float(v), 1) for v in ob.bbox],
                                  "zone": z.name if z else "", "seconds": secs, "conf": round(ob.conf, 2)})
            if not ob.alerted and z is not None:
                ob.alerted = True
                incidents.append(Incident(
                    "obstacle_detected", SEVERITY["obstacle_detected"], f"obstacle:{self.camera_id}:{z.id}:{ob.label}",
                    camera_id=self.camera_id, camera_name=self.camera_name, zone_id=z.id, zone_name=z.name,
                    title=f"Walkway blocked - {ob.label}", description=f"A {ob.label} has been blocking {z.name} for {secs:.0f}s.",
                    confidence=ob.conf, bbox=[float(v) for v in ob.bbox], details={"object": ob.label, "seconds": secs}))

        # --- stats -------------------------------------------------------------
        self._stats(counts, workers_meta)
        self._fps_n += 1
        if now - self._fps_t >= 2.0:
            self.proc_fps = self._fps_n / (now - self._fps_t)
            self._fps_n, self._fps_t = 0, now

        meta = {
            "camera_id": self.camera_id,
            "camera_name": self.camera_name,
            "ts": now,
            "time_label": datetime.now().strftime("%d %b %Y %H:%M:%S"),
            "frame_w": w, "frame_h": h,
            "fps": round(self.proc_fps, 1),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "timings": {k: round(v, 1) for k, v in det.timings.items()},
            "workers": workers_meta,
            "obstacles": obstacle_meta,
            "zones": [{"id": z.id, "name": z.name, "type": z.zone_type, "color": z.color, "points": z.points_norm} for z in self.zones],
            "counts": counts,
        }
        self.last_meta = meta
        for inc in incidents:
            inc.meta = meta
        return meta, incidents

    # ------------------------------------------------------------------
    def _heat(self, track_id: int, nx: float, ny: float, now: float, violated: bool) -> None:
        # sample each worker at most 2x per second so slow & fast cameras weigh the same
        if now - self._last_heat.get(track_id, 0) < 0.5:
            return
        self._last_heat[track_id] = now
        gx = int(min(HEAT_W - 1, max(0, nx * HEAT_W)))
        gy = int(min(HEAT_H - 1, max(0, ny * HEAT_H)))
        self.heat_presence[gy, gx] += 1
        if violated:
            self.heat_violation[gy, gx] += 1
        if len(self._last_heat) > 500:
            self._last_heat = {k: v for k, v in self._last_heat.items() if now - v < 10}

    def _stats(self, counts: dict, workers: list) -> None:
        minute = int(time.time() // 60)
        if minute != self._bucket.minute:
            if self._bucket.frames:
                self.stats.append(self._bucket)
            self._bucket = StatsBucket(minute=minute)
        b = self._bucket
        b.frames += 1
        b.workers += counts["workers"]
        b.compliant += counts["compliant"]
        b.helmet_missing += sum(1 for w in workers if "helmet" in w["missing"] and w["enforced"])
        b.vest_missing += sum(1 for w in workers if "vest" in w["missing"] and w["enforced"])
        b.max_workers = max(b.max_workers, counts["workers"])

    def drain_stats(self, include_current: bool = False) -> list[StatsBucket]:
        out, self.stats = self.stats, []
        if include_current and self._bucket.frames:
            out.append(self._bucket)
            self._bucket = StatsBucket(minute=self._bucket.minute)
        return out

    def drain_heat(self) -> tuple[np.ndarray, np.ndarray]:
        p, v = self.heat_presence, self.heat_violation
        self.heat_presence = np.zeros_like(p)
        self.heat_violation = np.zeros_like(v)
        return p, v
