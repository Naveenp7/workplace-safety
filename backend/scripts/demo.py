"""Demo / UI-test mode: a simulated site camera with moving workers, no model weights or webcam needed.

    python scripts/demo.py            (from the backend folder) -> http://localhost:8000, dashboard on :3000

Everything except the neural networks is real: capture, tracking, PPE logic, zones, events, snapshots,
notifications, analytics and the WebSocket stream. Data is kept in backend/demo_data (separate from real data).
"""
from __future__ import annotations

import math
import os
import sys
import threading
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DEMO_DIR = BACKEND / "demo_data"
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{(DEMO_DIR / 'demo.db').as_posix()}")
for _name in ("DATA_DIR", "SNAPSHOT_DIR", "UPLOAD_DIR", "FACE_DIR"):
    os.environ.setdefault(_name, str(DEMO_DIR / _name.lower().replace("_dir", "")))
sys.path.insert(0, str(BACKEND))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app.vision.detector import ScriptedDetector  # noqa: E402
from app.vision.types import FrameDetections, PersonDet, PPEDet  # noqa: E402

W, H = 1280, 720
REL = [(0, 40), (-10, 35), (10, 35), (-20, 40), (20, 40), (-40, 100), (40, 100), (-50, 180), (50, 180),
       (-55, 250), (55, 250), (-25, 270), (25, 270), (-25, 370), (25, 370), (-25, 480), (25, 480)]
BONES = [(5, 7), (7, 9), (6, 8), (8, 10), (5, 6), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16)]

# worker: (lane y of head top, speed, phase, height, helmet, vest, skin colour)
WORKERS = [
    (150, 0.11, 0.0, 470, True, True, (150, 180, 215)),
    (210, 0.07, 2.0, 420, False, True, (120, 150, 190)),
    (260, 0.05, 4.0, 380, True, False, (100, 130, 170)),
]
_state: dict = {"t": 0.0}


def _people(t: float) -> list[dict]:
    out = []
    for i, (top, speed, phase, h, helmet, vest, skin) in enumerate(WORKERS):
        cx = W / 2 + math.sin(t * speed * 2 * math.pi / 3 + phase) * (W * 0.36)
        s = h / 500.0
        swing = math.sin(t * 6 + i) * 12 * s
        kps = []
        for j, (dx, dy) in enumerate(REL):
            x = cx + dx * s
            if j in (9, 15):
                x += swing
            if j in (10, 16):
                x -= swing
            kps.append([x, top + dy * s, 0.92])
        kps = np.array(kps, np.float32)
        bbox = np.array([cx - 70 * s, top, cx + 70 * s, top + h], np.float32)
        out.append({"kps": kps, "bbox": bbox, "s": s, "helmet": helmet, "vest": vest, "skin": skin})
    return out


def render(t: float) -> np.ndarray:
    img = np.zeros((H, W, 3), np.uint8)
    for y in range(H):  # sky-to-concrete gradient
        img[y] = (60 + y * 0.12, 64 + y * 0.12, 70 + y * 0.1)
    cv2.rectangle(img, (0, 470), (W, H), (85, 92, 98), -1)
    for x in range(0, W, 160):
        cv2.line(img, (x, 470), (x - 120, H), (75, 80, 86), 2)
    cv2.rectangle(img, (60, 300), (230, 470), (40, 90, 150), -1)       # container
    cv2.rectangle(img, (1050, 250), (1230, 470), (60, 60, 60), -1)    # scaffold
    for y in range(260, 470, 40):
        cv2.line(img, (1050, y), (1230, y), (140, 140, 140), 3)
    for p in _people(t):
        k, s = p["kps"], p["s"]
        for a, b in BONES:
            cv2.line(img, tuple(int(v) for v in k[a][:2]), tuple(int(v) for v in k[b][:2]), (60, 60, 70), int(14 * s))
        if p["vest"]:
            pts = np.array([k[5][:2], k[6][:2], k[12][:2], k[11][:2]], np.int32)
            cv2.fillConvexPoly(img, pts, (20, 140, 255))
            cv2.line(img, tuple(pts[0]), tuple(pts[3]), (200, 230, 230), int(5 * s))
            cv2.line(img, tuple(pts[1]), tuple(pts[2]), (200, 230, 230), int(5 * s))
        else:
            pts = np.array([k[5][:2], k[6][:2], k[12][:2], k[11][:2]], np.int32)
            cv2.fillConvexPoly(img, pts, (110, 80, 60))
        head = (int(k[0][0]), int(k[0][1] - 5 * s))
        cv2.circle(img, head, int(28 * s), p["skin"], -1)
        if p["helmet"]:
            cv2.ellipse(img, (head[0], head[1] - int(8 * s)), (int(34 * s), int(26 * s)), 0, 180, 360, (0, 215, 255), -1)
            cv2.rectangle(img, (head[0] - int(38 * s), head[1] - int(10 * s)), (head[0] + int(38 * s), head[1] - int(4 * s)), (0, 200, 240), -1)
    cv2.putText(img, time.strftime("%Y-%m-%d %H:%M:%S") + "  DEMO SITE CAM", (20, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (230, 230, 230), 2)
    return img


def script(i: int, frame: np.ndarray) -> FrameDetections:
    det = FrameDetections()
    for p in _people(_state["t"]):
        det.persons.append(PersonDet(p["bbox"], 0.9, p["kps"]))
        k, s = p["kps"], p["s"]
        hx, hy = k[0][0], k[0][1]
        head = np.array([hx - 36 * s, hy - 42 * s, hx + 36 * s, hy + 18 * s], np.float32)
        torso = np.array([k[5][0] - 8, k[5][1] - 6, k[6][0] + 8, k[12][1] + 6], np.float32)
        det.ppe.append(PPEDet("helmet" if p["helmet"] else "no_helmet", head, 0.86 if p["helmet"] else 0.7))
        if p["vest"]:
            det.ppe.append(PPEDet("vest", torso, 0.82))
    return det


def feeder(camera_id: int) -> None:
    from app.streaming.manager import camera_manager

    t0 = time.time()
    while True:
        t = time.time() - t0
        _state["t"] = t
        ok, buf = cv2.imencode(".jpg", render(t), [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            camera_manager.push_frame(camera_id, buf.tobytes())
        time.sleep(1 / 15)


def _skip_password_prompt() -> None:
    """Demo data only: don't force the default-password prompt on every demo run."""
    import sqlite3

    con = sqlite3.connect(DEMO_DIR / "demo.db")
    con.execute("UPDATE users SET must_change_password = 0 WHERE username = 'admin'")
    con.commit()
    con.close()


def bootstrap() -> None:
    """Create the demo camera + zones through the public API once the server is up."""
    import httpx

    base = f"http://127.0.0.1:{os.environ.get('PORT', 8000)}/api"
    for _ in range(100):
        try:
            httpx.get(f"{base}/health", timeout=1)
            break
        except Exception:
            time.sleep(0.2)
    pw = os.environ.get("DEMO_ADMIN_PASSWORD", "admin123")
    tok = httpx.post(f"{base}/auth/login", json={"username": "admin", "password": pw}).json().get("access_token")
    if not tok:
        print("Demo bootstrap: could not log in as admin (password changed?) - set DEMO_ADMIN_PASSWORD")
        return
    h = {"Authorization": f"Bearer {tok}"}
    _skip_password_prompt()
    cams = httpx.get(f"{base}/cameras", headers=h).json()
    cam = next((c for c in cams if c["name"] == "Demo site camera"), None)
    if cam is None:
        cam = httpx.post(f"{base}/cameras", headers=h, json={"name": "Demo site camera", "source_type": "browser",
                                                           "location": "Simulated yard", "fps_limit": 10}).json()
        httpx.post(f"{base}/zones", headers=h, json={
            "name": "Scaffold - no entry", "zone_type": "restricted", "camera_id": cam["id"], "color": "#f87171",
            "points": [{"x": 0.8, "y": 0.55}, {"x": 0.99, "y": 0.55}, {"x": 0.99, "y": 0.99}, {"x": 0.8, "y": 0.99}]})
        httpx.post(f"{base}/zones", headers=h, json={
            "name": "Loading bay", "zone_type": "ppe_required", "camera_id": cam["id"], "color": "#facc15",
            "required_ppe": ["helmet", "vest"],
            "points": [{"x": 0.2, "y": 0.6}, {"x": 0.78, "y": 0.6}, {"x": 0.78, "y": 0.99}, {"x": 0.2, "y": 0.99}]})
        httpx.post(f"{base}/supervisors", headers=h, json={"name": "Site Supervisor", "channels": ["in_app"], "receive_all": True})
    elif not cam["live"]["running"]:
        httpx.post(f"{base}/cameras/{cam['id']}/start", headers=h)
    threading.Thread(target=feeder, args=(cam["id"],), daemon=True).start()
    print(f"Demo camera #{cam['id']} streaming. Open the dashboard and sign in as admin.")


if __name__ == "__main__":
    import uvicorn

    from app.main import create_app

    app = create_app(detector=ScriptedDetector(script))
    threading.Thread(target=bootstrap, daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), log_level="warning")
