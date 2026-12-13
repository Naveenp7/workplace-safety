# SafetyAI: Workplace Safety Intelligence

Real-time AI safety monitoring for construction and industrial sites. It runs **entirely on an ordinary CPU laptop or PC**, needs **no cloud** and costs **nothing to run**.

- **PPE compliance.** Every person on every camera is checked for a **helmet** and a **safety vest**. A helmet only counts on the head and a vest only on the torso. Each worker has one of four states: `PPE OK`, `No helmet`, `No vest`, `No helmet & vest`.
- **Face recognition.** Enrol workers with a few photos, and alerts then name the person (for example, *"Ravi in Loading bay is not wearing: Helmet"*).
- **Safety zones.** Draw them on the camera image:
  - *PPE-required* areas.
  - *Restricted / no-entry* areas, with an authorised-workers list.
  - *Walkways*, where an obstruction alert fires if something blocks them too long.
  - *Work areas*.
- **Pose analytics.** **Fall detection**, prolonged **unsafe posture** (bending), and geofencing based on where a person's feet are.
- **Events.** Each event has a cooldown and de-duplication, a full-scene snapshot plus a close-up, and an acknowledge / resolve / false-alarm workflow with notes. Events can be exported to CSV.
- **Supervisor alerts, all free.** Supported channels:
  - Dashboard pop-up with sound and desktop notifications.
  - **Telegram** (with the photo).
  - **Email**.
  - **WhatsApp** (via CallMeBot).
  - Webhook.

  Each supervisor can be limited to certain zones, cameras, severities and event types.
- **Multiple cameras.**
  - Laptop or USB webcam.
  - **Phones**, either with the IP Webcam / DroidCam apps or with *no app at all* (scan a QR code and the phone browser streams).
  - CCTV / RTSP cameras.
  - Video files.
- **Analytics.**
  - Compliance trend.
  - Events per day.
  - Movement and violation **heatmaps**.
  - Day-by-hour **risk grid**.
  - Riskiest zones and repeat offenders.
  - A **7-day incident forecast**.
  - Written insights and a printable report.
- **Role-based access.** Three roles: **Admin**, **Supervisor** and **Viewer**. Accounts use hashed passwords and JWT sessions, and the default password must be changed on first sign-in.

---

## Quick start (Windows)

1. Install **Python 3.10 to 3.12** (tick *Add Python to PATH*) and **Node.js LTS**.
2. Double-click **`setup.bat`**. It installs everything, including CPU-only PyTorch. No C++ compiler and no dlib are needed.
3. Double-click **`START.bat`**. The dashboard opens at **https://localhost:3000**.
   - The browser warns once about the certificate. It is your own computer's certificate, so choose *Advanced → Continue*. HTTPS is what lets phones use their cameras.
4. Sign in as **`admin` / `admin123`**. You will be asked to set your own password.
5. Go to **Cameras → Add camera**, then **Safety zones**, then **Workers & faces**, then **Supervisors & alerts**.

The first start converts the AI models to the fastest format for your CPU (OpenVINO or ONNX). This takes about a minute and happens only once.

**No camera to hand?** Run **`DEMO.bat`**. It starts a simulated site with moving workers, one of them without a helmet, so you can see every feature working. Demo data is kept separately in `backend/demo_data`.

### Manual start (any OS)

```bash
cd backend
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python scripts/download_models.py                    # only fetches files that are missing
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

cd ../frontend
npm install
npm run dev:https        # or: npm run dev  (http, but phones cannot use their camera)
```

---

## Connecting cameras

| Camera | How |
|---|---|
| Laptop / USB webcam | *Laptop / USB webcam*, index `0` (or `1` for a second camera) |
| Android phone (app) | Install **IP Webcam**, tap *Start server*, and enter the address it shows, e.g. `192.168.1.23:8080` |
| Android / iPhone (app) | **DroidCam**: enter `192.168.1.23:4747` |
| Any phone (no app) | Add a *Phone browser* camera, press **Connect phone** and scan the QR code. The link only allows streaming into that one camera and expires after 24 h |
| CCTV / NVR | `rtsp://user:pass@IP:554/...`. Use the **sub-stream** for speed (Hikvision `/Streaming/Channels/102`, Dahua `/cam/realmonitor?channel=1&subtype=1`) |
| Video file | Upload it. It plays in real time and loops |

Phones and the PC must be on the **same Wi-Fi**. Use **Test connection** to see a preview before saving.

## Supervisor notifications (free)

- **Telegram** (recommended: instant, includes the photo):
  1. In Telegram, talk to **@BotFather** and send `/newbot`.
  2. Paste the token in **Settings → Notifications**.
  3. Each supervisor opens your bot and presses *Start*.
  4. Each supervisor gets their chat ID from **@userinfobot** and you add it to their entry.
- **Email**: an SMTP account works. For Gmail, create an *App password* and use `smtp.gmail.com:587`.
- **WhatsApp**: the supervisor sends *"I allow callmebot to send me messages"* to CallMeBot, then you enter the API key it replies with.

Every alert includes:
- the event and severity;
- the worker's name and phone number, if recognised;
- the zone, camera and time;
- what to do next.

Use **Send test** on each supervisor to check delivery. The *Delivery log* shows every message and any error.

---

## Performance on CPU

Pick a mode in **Settings → Performance**:

| Mode | Use when |
|---|---|
| Speed | Older laptops, or 3 or more cameras |
| Balanced (default) | Most PCs, 1 to 3 cameras |
| Accuracy | Strong CPU, 1 or 2 cameras, small or distant workers |

How it stays fast:
- One inference thread serves every camera in turn, and each camera has its own analysis-fps limit (8 to 12 fps is plenty).
- Capture threads keep only the newest frame, so there is no lag build-up.
- Models are exported to **OpenVINO** (Intel) or **ONNX Runtime**. On a laptop with Intel graphics the models run on the **integrated GPU**, which leaves the CPU free for video. Every option is tested at start-up, and the app falls back to the next one if it fails.
- Inference uses about 4 threads, not every core. On modern hybrid laptop CPUs, using all cores is 2 to 4× *slower*. Set `INFERENCE_THREADS` in `backend/.env` to override.
- Compiled models are cached in `backend/models/cache`, so after the first start the models load in about 1 second.
- Object detection for walkways runs only every *N* frames.
- Face recognition runs only on people who are not yet identified, at most two face lookups per frame.

Measured on a 12th-gen Intel i5-1240P laptop (Iris Xe graphics), time per analysed frame with all models running:

| Mode | Before tuning (ONNX, all cores) | Now (OpenVINO, integrated GPU) |
|---|---|---|
| Speed | ~600 ms | ~40 ms |
| Balanced | ~720 ms | ~57 ms |
| Accuracy | ~1000 ms | ~85 ms |

Run `python backend/scripts/benchmark.py` to measure your own PC.

## How detection works (accuracy)

| Stage | Model / method |
|---|---|
| People + 17 keypoints | YOLOv8n-pose |
| Helmet / vest / no-helmet / no-vest | YOLOv8 construction-PPE model |
| Walkway obstructions | YOLOv8n (COCO) |
| Faces | OpenCV YuNet detector + SFace recogniser (128-d, cosine similarity) |

PPE association rules:
- Helmets are matched to the **head region** derived from the keypoints, and vests to the **torso region**.
- Matching is one-to-one: two workers can never share one helmet.
- *No-helmet* and *no-vest* detections count as negative evidence.

Smoothing: each tracked worker has a smoothed score per PPE item, with hysteresis, plus a *violation must last N seconds* rule. One missed frame never raises an alarm.

Face identity needs several votes before it is assigned, which avoids wrong names from a single bad frame.

---

## Project layout

```
backend/
  app/
    api/            REST + WebSocket routes (auth, cameras, zones, events, workers, supervisors, analytics)
    vision/         detector, tracker, PPE logic, pose/fall, zones, faces, annotation
    streaming/      capture threads, per-camera pipeline, inference manager, WebSocket hub
    services/       event engine, notifier, analytics/forecast, settings, workers
    models/         SQLAlchemy models (SQLite, WAL mode)
  scripts/          demo.py (simulated site), download_models.py
  models/           model weights (+ cache/ with CPU-optimised exports)
  data/             database, secret key (created at first start, never commit)
frontend/           React + TypeScript + Tailwind dashboard
tests/backend/      pytest: vision unit tests + end-to-end API/pipeline tests
```

## Tests

```bash
python -m pytest tests -q
```

The end-to-end tests run the real server, capture, pipeline, events, snapshots, notifications, analytics and WebSocket stream, using a scripted detector and a synthetic video. They need no camera or GPU.

## Security notes

- Change the default admin password; the app forces this on first sign-in.
- Session tokens are signed with a random key stored in `backend/data/secret.key`.
- Supervisor secrets (bot token, SMTP password) are stored in the local database and masked in the UI and API.
- `backend/data`, snapshots and face data are git-ignored. They contain personal data.
