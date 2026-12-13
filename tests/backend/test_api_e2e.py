"""End-to-end: real FastAPI app + real capture/pipeline/event engine, with a scripted detector
so no model weights are needed. A synthetic video file acts as the camera."""
from __future__ import annotations

import os
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.vision.detector import ScriptedDetector
from app.vision.types import FrameDetections, PPEDet

from tests.backend.helpers import standing_person

STATE = {"mode": "no_ppe"}


def script(i: int, frame: np.ndarray) -> FrameDetections:
    person = standing_person(600, 150)
    det = FrameDetections(persons=[person])
    if STATE["mode"] == "compliant":
        det.ppe = [PPEDet("helmet", np.array([570, 135, 630, 190], np.float32), 0.85),
                   PPEDet("vest", np.array([555, 245, 645, 420], np.float32), 0.8)]
    return det


@pytest.fixture(scope="module")
def video(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("vid") / "site.avi"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (1280, 720))
    rng = np.random.default_rng(0)
    for _ in range(30):
        w.write((rng.random((720, 1280, 3)) * 60 + 80).astype(np.uint8))
    w.release()
    return str(path)


@pytest.fixture(scope="module")
def client():
    from app.main import create_app

    app = create_app(detector=ScriptedDetector(script), autostart=False)
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        yield c


def wait_for(fn, timeout=12.0):
    end = time.time() + timeout
    while time.time() < end:
        val = fn()
        if val:
            return val
        time.sleep(0.2)
    return fn()


def test_auth_required(client):
    anon = TestClient(client.app)
    assert anon.get("/api/cameras").status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401


def test_rbac_viewer_cannot_modify(client):
    r = client.post("/api/users", json={"username": "viewer1", "password": "secret12", "role": "viewer"})
    assert r.status_code == 200, r.text
    tok = client.post("/api/auth/login", json={"username": "viewer1", "password": "secret12"}).json()["access_token"]
    viewer = TestClient(client.app, headers={"Authorization": f"Bearer {tok}"})
    assert viewer.get("/api/cameras").status_code == 200
    assert viewer.post("/api/cameras", json={"name": "x", "source_type": "webcam", "source_uri": "0"}).status_code == 403
    assert viewer.put("/api/settings", json={"violation_seconds": 1}).status_code == 403


def test_full_pipeline_creates_events_snapshots_and_notifications(client, video):
    r = client.put("/api/settings", json={"violation_seconds": 1.0, "event_cooldown_seconds": 30, "face_recognition": False})
    assert r.status_code == 200
    sup = client.post("/api/supervisors", json={"name": "Site Lead", "channels": ["in_app"], "receive_all": True,
                                                "min_severity": "low"})
    assert sup.status_code == 200, sup.text

    cam = client.post("/api/cameras", json={"name": "Gate Cam", "source_type": "file", "source_uri": video, "fps_limit": 10})
    assert cam.status_code == 200, cam.text
    cam_id = cam.json()["id"]
    # restricted zone around the worker's feet
    z = client.post("/api/zones", json={"name": "Crane Area", "zone_type": "restricted", "camera_id": cam_id,
                                        "points": [{"x": 0.35, "y": 0.6}, {"x": 0.6, "y": 0.6}, {"x": 0.6, "y": 0.99}, {"x": 0.35, "y": 0.99}]})
    assert z.status_code == 200, z.text

    events = wait_for(lambda: [e for e in client.get("/api/events").json()["items"]
                               if e["event_type"] in ("ppe_violation", "restricted_area")] if
                      len({e["event_type"] for e in client.get("/api/events").json()["items"]}) >= 2 else None)
    assert events, client.get("/api/cameras").json()
    types = {e["event_type"] for e in events}
    assert {"ppe_violation", "restricted_area"} <= types
    ppe = next(e for e in events if e["event_type"] == "ppe_violation")
    assert ppe["camera_name"] == "Gate Cam"
    assert sorted(ppe["details"]["missing"]) == ["helmet", "vest"]
    assert ppe["snapshot_path"] and ppe["crop_path"]
    snap = client.get(ppe["snapshot_path"])
    assert snap.status_code == 200 and snap.headers["content-type"] == "image/jpeg"

    detail = wait_for(lambda: (d := client.get(f"/api/events/{ppe['id']}").json())["notifications"] and d)
    assert any(n["channel"] == "in_app" and n["status"] == "sent" for n in detail["notifications"])

    # cooldown: the same worker must not flood the log
    time.sleep(2)
    count = sum(1 for e in client.get("/api/events?type=ppe_violation").json()["items"])
    assert count == 1

    # live status + snapshot endpoint
    live = client.get("/api/cameras").json()[0]["live"]
    assert live["running"] and live["status"] == "live"
    shot = client.get(f"/api/cameras/{cam_id}/snapshot")
    assert shot.status_code == 200 and len(shot.content) > 1000

    # acknowledge / resolve workflow
    r = client.patch(f"/api/events/{ppe['id']}", json={"status": "resolved", "notes": "Helmet issued"})
    assert r.json()["status"] == "resolved" and r.json()["resolved_at"]

    # analytics see the data
    client.post(f"/api/cameras/{cam_id}/stop")
    ov = client.get("/api/analytics/overview?days=7").json()
    assert ov["by_type"]["ppe_violation"] >= 1
    assert ov["compliance_rate"] == 0.0
    heat = client.get(f"/api/analytics/heatmap?camera_id={cam_id}").json()
    assert heat["samples"] > 0
    report = client.get("/api/analytics/report?days=7").json()
    assert report["insights"]
    csv_text = client.get("/api/events/export.csv").text
    assert "PPE violation" in csv_text


def test_compliant_worker_produces_no_ppe_event(client, video):
    STATE["mode"] = "compliant"
    before = client.get("/api/events?type=ppe_violation").json()["total"]
    cam = client.post("/api/cameras", json={"name": "Yard", "source_type": "file", "source_uri": video}).json()
    time.sleep(4)
    after = client.get("/api/events?type=ppe_violation").json()["total"]
    status = client.get("/api/system/status").json()
    client.post(f"/api/cameras/{cam['id']}/stop")
    STATE["mode"] = "no_ppe"
    assert after == before
    assert status["cameras_live"][str(cam["id"])]["counts"]["compliant"] == 1


def test_websocket_streams_frames(client, video):
    import json
    import struct

    cam = client.post("/api/cameras", json={"name": "WS Cam", "source_type": "file", "source_uri": video}).json()
    token = client.headers["Authorization"].split()[1]
    with client.websocket_connect(f"/ws/live?token={token}") as ws:
        ws.send_text(json.dumps({"type": "subscribe", "cameras": [cam["id"]], "video": True}))
        for _ in range(50):
            msg = ws.receive()
            if msg.get("bytes"):
                data = msg["bytes"]
                n = struct.unpack(">I", data[:4])[0]
                meta = json.loads(data[4:4 + n])
                jpeg = data[4 + n:]
                assert meta["camera_id"] == cam["id"] and jpeg[:2] == b"\xff\xd8"
                if meta["workers"]:  # first sighting is held back until the worker is confirmed
                    assert meta["workers"][0]["keypoints"]
                    break
        else:
            pytest.fail("no frame received")
    client.post(f"/api/cameras/{cam['id']}/stop")


def test_worker_face_enrollment(client):
    import ultralytics

    img = Path(ultralytics.__file__).parent / "assets" / "zidane.jpg"
    with open(img, "rb") as fh:
        r = client.post("/api/workers", data={"name": "Test Worker", "phone": "+911234567890"},
                        files=[("images", ("z.jpg", fh.read(), "image/jpeg"))])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["faces_added"] == 1, body
    wid = body["worker"]["id"]
    face_id = body["worker"]["faces"][0]["id"]
    assert client.get(f"/api/workers/faces/{face_id}/image").status_code == 200
    assert client.get("/api/workers/status").json()["embeddings"] == 1
    # a photo without a face is rejected with a clear message
    blank = cv2.imencode(".jpg", np.full((400, 400, 3), 128, np.uint8))[1].tobytes()
    r = client.post(f"/api/workers/{wid}/faces", files=[("images", ("b.jpg", blank, "image/jpeg"))]).json()
    assert r["faces_added"] == 0 and "No face" in r["errors"][0]


def test_phone_browser_camera_push(client):
    cam = client.post("/api/cameras", json={"name": "Phone", "source_type": "browser"}).json()
    # QR links carry a camera-scoped token: it streams into this camera only and is no login token
    token = client.post(f"/api/cameras/{cam['id']}/ingest-token").json()["token"]
    assert TestClient(client.app).get("/api/cameras", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    other = client.post("/api/cameras", json={"name": "Phone 2", "source_type": "browser"}).json()
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/ingest/{other['id']}?token={token}") as ws:
            ws.receive_text()
    client.delete(f"/api/cameras/{other['id']}")
    frame = cv2.imencode(".jpg", np.full((480, 640, 3), 90, np.uint8))[1].tobytes()
    with client.websocket_connect(f"/ws/ingest/{cam['id']}?token={token}") as ws:
        for _ in range(5):
            ws.send_bytes(frame)
        time.sleep(0.5)
    live = next(c for c in client.get("/api/cameras").json() if c["id"] == cam["id"])["live"]
    assert live["status"] == "live" and live["resolution"] == [640, 480]
    client.delete(f"/api/cameras/{cam['id']}")


def test_concurrent_stats_flush_does_not_collide(client):
    import asyncio

    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models import ComplianceSample
    from app.services import analytics
    from app.services.settings_service import settings_service
    from app.streaming.pipeline import CameraPipeline, StatsBucket

    cam_id = client.post("/api/cameras", json={"name": "Flush cam", "source_type": "browser", "enabled": False}).json()["id"]
    minute = int(time.time() // 60) - 5
    pipes = []
    for _ in range(2):  # two flushes of the same camera + minute racing each other
        p = CameraPipeline(cam_id, "Flush test", settings_service.get, settings_service.preset)
        p.stats.append(StatsBucket(minute=minute, frames=10, workers=20, compliant=10, helmet_missing=5, vest_missing=5, max_workers=2))
        pipes.append(p)

    async def race():
        await asyncio.gather(*(analytics.flush_pipeline(p) for p in pipes))
        async with SessionLocal() as db:
            return (await db.execute(select(ComplianceSample).where(ComplianceSample.camera_id == cam_id))).scalars().all()

    rows = client.portal.call(race)
    assert len(rows) == 1 and rows[0].frames == 20 and rows[0].compliant == 20


def test_forecast_is_sane_for_short_history():
    from datetime import date

    from app.services.analytics import _forecast

    one_day = _forecast([0] * 27 + [12], date.today())
    assert all(f["expected"] == 12 for f in one_day)          # daily average, not an extrapolated trend
    assert all(f["expected"] == 0 for f in _forecast([0] * 28, date.today()))
    steady = _forecast([5] * 28, date.today())
    assert all(4 <= f["expected"] <= 6 for f in steady)


def test_only_dashboard_and_whatsapp_alert_channels(client):
    """Telegram and e-mail alerts were removed: they are rejected, and old saved values are not exposed."""
    r = client.post("/api/supervisors", json={"name": "Old style", "channels": ["in_app", "telegram"]})
    assert r.status_code == 400
    r = client.post("/api/supervisors", json={"name": "Site lead", "channels": ["in_app", "whatsapp"],
                                              "phone": "+919800000000", "whatsapp_apikey": "123"})
    assert r.status_code == 200
    body = r.json()
    assert body["channels"] == ["in_app", "whatsapp"]
    assert "telegram_chat_id" not in body and "email" not in body
    settings = client.get("/api/settings").json()
    flat = str(settings).lower()
    assert "telegram" not in flat and "smtp" not in flat
