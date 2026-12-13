"""Persistence of live statistics (compliance minutes, heatmaps) and analytics / predictive reports."""
from __future__ import annotations

import asyncio
import logging
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.models import ComplianceSample, Heatmap, SafetyEvent
from app.streaming.pipeline import HEAT_H, HEAT_W, CameraPipeline

logger = logging.getLogger(__name__)

SEV_WEIGHT = {"low": 1, "medium": 2, "high": 3, "critical": 5}


# --------------------------------------------------------------------------- persistence
_flush_lock: "asyncio.Lock | None" = None


async def flush_pipeline(pipe: CameraPipeline, include_current: bool = True) -> None:
    """Upsert drained per-minute stats + heatmaps. Serialised: the periodic flush and report requests
    can run at the same moment and would otherwise both insert the same minute row."""
    global _flush_lock
    if _flush_lock is None:
        _flush_lock = asyncio.Lock()
    async with _flush_lock:
        await _flush(pipe, include_current)


async def _flush(pipe: CameraPipeline, include_current: bool) -> None:
    buckets = pipe.drain_stats(include_current=include_current)
    presence, violation = pipe.drain_heat()
    if not buckets and presence.sum() == 0:
        return
    try:
        async with SessionLocal() as db:
            for b in buckets:
                ts = datetime.fromtimestamp(b.minute * 60, tz=timezone.utc)
                row = (await db.execute(select(ComplianceSample).where(
                    ComplianceSample.camera_id == pipe.camera_id, ComplianceSample.bucket == ts))).scalar_one_or_none()
                if row is None:
                    row = ComplianceSample(camera_id=pipe.camera_id, bucket=ts, frames=0, workers=0, compliant=0,
                                           helmet_missing=0, vest_missing=0, max_workers=0)
                    db.add(row)
                row.frames += b.frames
                row.workers += b.workers
                row.compliant += b.compliant
                row.helmet_missing += b.helmet_missing
                row.vest_missing += b.vest_missing
                row.max_workers = max(row.max_workers, b.max_workers)
            day = datetime.now().strftime("%Y-%m-%d")
            for kind, grid in (("presence", presence), ("violation", violation)):
                if grid.sum() == 0:
                    continue
                row = (await db.execute(select(Heatmap).where(Heatmap.camera_id == pipe.camera_id, Heatmap.day == day,
                                                              Heatmap.kind == kind))).scalar_one_or_none()
                if row is None:
                    db.add(Heatmap(camera_id=pipe.camera_id, day=day, kind=kind, width=HEAT_W, height=HEAT_H,
                                   data=grid.astype(np.float32).tobytes()))
                else:
                    cur = np.frombuffer(row.data, np.float32).reshape(row.height, row.width)
                    row.data = (cur + grid).astype(np.float32).tobytes()
            await db.commit()
    except Exception:
        logger.exception("Failed to persist stats for camera %s", pipe.camera_id)


# --------------------------------------------------------------------------- queries
def _local(dt: datetime) -> datetime:
    return dt.astimezone() if dt.tzinfo else dt.replace(tzinfo=timezone.utc).astimezone()


async def _events_since(db: AsyncSession, since: datetime, camera_id: int | None = None) -> list[SafetyEvent]:
    q = select(SafetyEvent).where(SafetyEvent.timestamp >= since)
    if camera_id:
        q = q.where(SafetyEvent.camera_id == camera_id)
    return list((await db.execute(q)).scalars().all())


async def overview(db: AsyncSession, days: int = 7, camera_id: int | None = None) -> dict:
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    events = await _events_since(db, since, camera_id)
    prev = await _events_since(db, since - timedelta(days=days), camera_id)
    prev = [e for e in prev if e.timestamp < since]

    q = select(ComplianceSample).where(ComplianceSample.bucket >= since)
    if camera_id:
        q = q.where(ComplianceSample.camera_id == camera_id)
    samples = list((await db.execute(q)).scalars().all())
    worker_frames = sum(s.workers for s in samples)
    compliant = sum(s.compliant for s in samples)

    ack_times = [(e.acknowledged_at - e.timestamp).total_seconds() for e in events if e.acknowledged_at]
    res_times = [(e.resolved_at - e.timestamp).total_seconds() for e in events if e.resolved_at]

    by_day: dict[str, Counter] = defaultdict(Counter)
    for e in events:
        by_day[_local(e.timestamp).strftime("%Y-%m-%d")][e.event_type] += 1
    day_list = [(_local(now) - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]

    missing = Counter()
    for e in events:
        if e.event_type == "ppe_violation":
            for m in (e.details or {}).get("missing", []):
                missing[m] += 1

    worker_counts = Counter(e.worker_name for e in events if e.worker_name)
    return {
        "days": days,
        "total_events": len(events),
        "previous_total": len(prev),
        "change_pct": None if not prev else round((len(events) - len(prev)) / len(prev) * 100, 1),
        "open_events": sum(1 for e in events if e.status == "open"),
        "by_type": dict(Counter(e.event_type for e in events)),
        "by_severity": dict(Counter(e.severity for e in events)),
        "by_status": dict(Counter(e.status for e in events)),
        "by_camera": [{"name": k or "Unknown", "count": v} for k, v in Counter(e.camera_name for e in events).most_common(10)],
        "by_zone": [{"name": k, "count": v} for k, v in Counter(e.zone_name for e in events if e.zone_name).most_common(10)],
        "missing_items": dict(missing),
        "top_workers": [{"name": k, "count": v} for k, v in worker_counts.most_common(8)],
        "compliance_rate": round(compliant / worker_frames * 100, 1) if worker_frames else None,
        "avg_ack_minutes": round(sum(ack_times) / len(ack_times) / 60, 1) if ack_times else None,
        "avg_resolve_minutes": round(sum(res_times) / len(res_times) / 60, 1) if res_times else None,
        "daily": [{"date": d, **{k: by_day[d].get(k, 0) for k in
                                 ("ppe_violation", "restricted_area", "fall_detected", "unsafe_posture", "obstacle_detected")},
                   "total": sum(by_day[d].values())} for d in day_list],
    }


async def compliance_series(db: AsyncSession, hours: int = 24, camera_id: int | None = None) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    q = select(ComplianceSample).where(ComplianceSample.bucket >= since)
    if camera_id:
        q = q.where(ComplianceSample.camera_id == camera_id)
    samples = list((await db.execute(q)).scalars().all())
    step = 60 if hours <= 6 else (3600 if hours <= 72 else 86400)
    agg: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for s in samples:
        key = int(s.bucket.timestamp() // step * step)
        a = agg[key]
        a[0] += s.workers
        a[1] += s.compliant
        a[2] += s.helmet_missing
        a[3] += s.vest_missing
        a[4] += s.frames
        a[5] = max(a[5], s.max_workers)
    out = []
    for key in sorted(agg):
        w, c, hm, vm, f, mx = agg[key]
        out.append({
            "t": datetime.fromtimestamp(key, tz=timezone.utc).isoformat(),
            "compliance": round(c / w * 100, 1) if w else None,
            "helmet_missing_pct": round(hm / w * 100, 1) if w else None,
            "vest_missing_pct": round(vm / w * 100, 1) if w else None,
            "avg_workers": round(w / f, 2) if f else 0,
            "max_workers": mx,
        })
    return out


async def heatmap(db: AsyncSession, camera_id: int, days: int = 7, kind: str = "presence") -> dict:
    since_day = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    rows = (await db.execute(select(Heatmap).where(Heatmap.camera_id == camera_id, Heatmap.kind == kind,
                                                   Heatmap.day >= since_day))).scalars().all()
    grid = np.zeros((HEAT_H, HEAT_W), np.float32)
    for r in rows:
        g = np.frombuffer(r.data, np.float32).reshape(r.height, r.width)
        if g.shape == grid.shape:
            grid += g
    total = float(grid.sum())
    if total > 0:
        # light blur so sparse samples read as areas, then normalise to 0..1
        import cv2
        grid = cv2.GaussianBlur(grid, (5, 5), 1.2)
        grid = grid / grid.max()
    return {"width": HEAT_W, "height": HEAT_H, "samples": int(total), "grid": np.round(grid, 3).tolist()}


async def risk(db: AsyncSession, days: int = 28) -> dict:
    """Hour x weekday risk matrix, zone/camera risk scores and a 7-day forecast."""
    now = datetime.now(timezone.utc)
    events = await _events_since(db, now - timedelta(days=days))
    matrix = [[0] * 24 for _ in range(7)]
    zone_score: Counter = Counter()
    cam_score: Counter = Counter()
    daily = Counter()
    for e in events:
        lt = _local(e.timestamp)
        w = SEV_WEIGHT.get(e.severity, 1)
        matrix[lt.weekday()][lt.hour] += w
        if e.zone_name:
            zone_score[e.zone_name] += w
        cam_score[e.camera_name or "Unknown"] += w
        daily[lt.date()] += 1

    today = _local(now).date()
    xs = list(range(days))
    ys = [daily.get(today - timedelta(days=days - 1 - i), 0) for i in xs]
    forecast = _forecast(ys, today)

    hour_tot = [sum(matrix[d][h] for d in range(7)) for h in range(24)]
    peak_hours = sorted(range(24), key=lambda h: hour_tot[h], reverse=True)[:3]
    return {
        "matrix": matrix,
        "zone_risk": [{"name": k, "score": v} for k, v in zone_score.most_common(8)],
        "camera_risk": [{"name": k, "score": v} for k, v in cam_score.most_common(8)],
        "peak_hours": [h for h in peak_hours if hour_tot[h] > 0],
        "history": [{"date": (today - timedelta(days=days - 1 - i)).isoformat(), "count": ys[i]} for i in xs],
        "forecast": forecast,
    }


def _forecast(ys: list[int], today) -> list[dict]:
    """7-day incident forecast.

    Short histories (< 7 days since the first event) use the plain daily average - fitting a trend to a
    couple of days would wildly over-predict. Longer histories use a recency-weighted linear trend, with
    weekday seasonality once there are two full weeks, and the result is capped to a plausible range.
    """
    days = [today + timedelta(days=i + 1) for i in range(7)]
    first = next((i for i, v in enumerate(ys) if v > 0), None)
    if first is None:
        return [{"date": d.isoformat(), "expected": 0.0, "low": 0.0, "high": 0.0} for d in days]
    hist = np.array(ys[first:], dtype=np.float64)
    n = len(hist)
    mean = float(hist.mean())
    if n < 7:
        sigma = math.sqrt(mean)  # Poisson-like spread
        return [{"date": d.isoformat(), "expected": round(mean, 1), "low": round(max(0.0, mean - sigma), 1),
                 "high": round(mean + sigma, 1)} for d in days]
    x = np.arange(n, dtype=np.float64)
    weights = np.linspace(0.5, 1.5, n)  # recent days matter more
    slope, intercept = np.polyfit(x, hist, 1, w=weights)
    resid = hist - (slope * x + intercept)
    season_avg: dict[int, float] = {}
    if n >= 14:
        start_wd = (today - timedelta(days=n - 1)).weekday()
        season = defaultdict(list)
        for i, r in enumerate(resid):
            season[(start_wd + i) % 7].append(r)
        season_avg = {d: float(np.mean(v)) for d, v in season.items()}
    sigma = float(np.std(resid)) or math.sqrt(mean)
    cap = max(3 * float(hist.max()), 1.0)
    out = []
    for i, d in enumerate(days):
        val = min(cap, max(0.0, slope * (n + i) + intercept + season_avg.get(d.weekday(), 0.0)))
        out.append({"date": d.isoformat(), "expected": round(val, 1),
                    "low": round(max(0.0, val - sigma), 1), "high": round(val + sigma, 1)})
    return out


def insights(ov: dict, rk: dict) -> list[dict]:
    """Plain-language findings and recommendations derived from the numbers."""
    out = []
    if ov["total_events"] == 0:
        return [{"level": "info", "text": "No safety events recorded in this period. Keep cameras running to build up history."}]
    if ov["change_pct"] is not None:
        if ov["change_pct"] > 15:
            out.append({"level": "warning", "text": f"Incidents are up {ov['change_pct']:.0f}% compared with the previous {ov['days']} days."})
        elif ov["change_pct"] < -15:
            out.append({"level": "good", "text": f"Incidents are down {abs(ov['change_pct']):.0f}% compared with the previous {ov['days']} days."})
    if ov["compliance_rate"] is not None:
        lvl = "good" if ov["compliance_rate"] >= 90 else "warning" if ov["compliance_rate"] >= 75 else "critical"
        out.append({"level": lvl, "text": f"Observed PPE compliance is {ov['compliance_rate']:.0f}% of worker time on camera."})
    mi = ov["missing_items"]
    if mi:
        item, cnt = max(mi.items(), key=lambda kv: kv[1])
        label = {"helmet": "helmets", "vest": "safety vests"}.get(item, item)
        out.append({"level": "warning", "text": f"Missing {label} is the most common PPE issue ({cnt} violations) - focus toolbox talks and spot checks on it."})
    if rk["peak_hours"]:
        hours = ", ".join(f"{h:02d}:00-{(h + 1) % 24:02d}:00" for h in rk["peak_hours"])
        out.append({"level": "info", "text": f"Highest-risk times of day: {hours}. Schedule supervisor rounds then."})
    if rk["zone_risk"]:
        z = rk["zone_risk"][0]
        out.append({"level": "warning", "text": f"'{z['name']}' is the highest-risk zone (risk score {z['score']})."})
    repeat = [w for w in ov["top_workers"] if w["count"] >= 3]
    if repeat:
        names = ", ".join(f"{w['name']} ({w['count']})" for w in repeat[:3])
        out.append({"level": "warning", "text": f"Repeat violations: {names}. Consider a one-to-one safety briefing."})
    if ov.get("by_type", {}).get("fall_detected"):
        out.append({"level": "critical", "text": f"{ov['by_type']['fall_detected']} fall(s) detected - review floor conditions and housekeeping."})
    fc = sum(f["expected"] for f in rk["forecast"])
    if fc > 0:
        out.append({"level": "info", "text": f"Forecast: about {math.ceil(fc)} incidents expected over the next 7 days if nothing changes."})
    if ov["avg_ack_minutes"] is not None:
        out.append({"level": "info" if ov["avg_ack_minutes"] < 15 else "warning",
                    "text": f"Average time to acknowledge an alert: {ov['avg_ack_minutes']:.0f} min."})
    return out
