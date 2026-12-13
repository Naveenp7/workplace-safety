<div align="center">

<img src="docs/user-guide/img/icon.png" alt="SafetyAI logo" width="96" height="96">

# SafetyAI

### Every worker in PPE. Every risk spotted early.

**Real-time AI safety monitoring for construction and industrial sites.**<br>
Runs on an ordinary laptop. No cloud, no GPU, no subscription.

[![Python](https://img.shields.io/badge/Python-3.10--3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React_18-dashboard-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-detection-111F68)](https://github.com/ultralytics/ultralytics)
[![OpenVINO](https://img.shields.io/badge/OpenVINO-Intel_GPU%2FCPU-0071C5?logo=intel&logoColor=white)](https://github.com/openvinotoolkit/openvino)
[![Tests](https://img.shields.io/badge/tests-45_passing-2ea44f)](#-tests)
[![Platform](https://img.shields.io/badge/platform-Windows_%7C_Linux_%7C_macOS-lightgrey)](#-quick-start)

[**Quick start**](#-quick-start) ·
[**Features**](#-features) ·
[**Screenshots**](#-screenshots) ·
[**How it works**](#-how-it-works) ·
[**Performance**](#-performance) ·
[**User guide (PDF)**](SafetyAI_Setup_and_User_Guide.pdf)

<br>

<img src="docs/user-guide/img/00_hero.jpg" alt="SafetyAI dashboard" width="92%">

</div>

---

## 💡 Why SafetyAI?

Most site-safety AI products are expensive cloud services that need special cameras and powerful GPUs. SafetyAI is different:

| | |
|---|---|
| 💻 **Runs on what you have** | Any Windows laptop or PC. On Intel laptops it uses the built-in graphics through OpenVINO: about **57 ms per frame**. |
| 📷 **Uses the cameras you have** | Laptop webcams, old Android phones (no app needed, just scan a QR code), CCTV/RTSP cameras, or video files. |
| 🔒 **Private by design** | Video, faces and events never leave the computer. No account, no internet needed after setup. |
| 🆓 **Free to run** | Open-source models and free alert channels (dashboard pop-ups and WhatsApp). |
| 🧑‍🔧 **Made for non-technical users** | One-click `setup.bat`, Start/Stop icons on the Desktop, and a [34-page illustrated guide](SafetyAI_Setup_and_User_Guide.pdf). |

---

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### ⛑️ PPE compliance
Every person on every camera is checked for a **helmet** and a **safety vest**. A helmet only counts on the head and a vest only on the torso, so a helmet held in the hand is not "PPE OK".

### 🚧 Safety zones
Draw areas on the camera image:
- **PPE required**: alert when PPE is missing inside.
- **Restricted / no entry**: with a list of allowed workers.
- **Walkway**: alert when something blocks it too long.
- **Work area**: names the place in alerts and reports.

### 🧍 Pose analytics
**Fall detection**, prolonged **unsafe bending**, and zone checks based on where a person's **feet** are, not just their box.

### 🙂 Face recognition
Register workers with 3–5 photos. Alerts then say **who** it was: *"Ravi in Loading bay is not wearing: Helmet"*.

</td>
<td width="50%" valign="top">

### 🔔 Supervisor alerts
- Dashboard pop-up with sound and desktop notification.
- **WhatsApp** messages (free, via CallMeBot).
- Optional webhook for n8n, Zapier, Home Assistant…

Each supervisor can cover the whole site or only certain zones, cameras, severities and event types.

### 🗂️ Events workflow
Each event has a full-scene snapshot and a close-up, plus cooldowns and de-duplication. Handle it with **Acknowledge / Resolve / False alarm** and notes, then export to CSV.

### 📊 Analytics
Compliance trend, events per day, movement and violation **heatmaps**, a day × hour **risk grid**, riskiest zones, a **7-day forecast**, written insights and a printable report.

### 👥 Users and roles
**Admin**, **Supervisor** and **Viewer** roles. Hashed passwords, JWT sessions, and a forced password change on first sign-in.

</td>
</tr>
</table>

---

## 📸 Screenshots

<table>
<tr>
<td width="50%"><img src="docs/screenshots/live.jpg" alt="Live view"><br><sub><b>Live view:</b> every person is boxed, with their PPE state</sub></td>
<td width="50%"><img src="docs/screenshots/zones.jpg" alt="Safety zones"><br><sub><b>Safety zones:</b> click corners on the camera picture</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/events.jpg" alt="Events"><br><sub><b>Events:</b> photo evidence, filters and CSV export</sub></td>
<td><img src="docs/screenshots/analytics.jpg" alt="Analytics"><br><sub><b>Analytics:</b> trends, forecast and written insights</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/cameras.jpg" alt="Cameras"><br><sub><b>Cameras:</b> webcams, phones, CCTV and video files</sub></td>
<td><img src="docs/screenshots/dashboard-dark.jpg" alt="Dark theme"><br><sub><b>Dark theme:</b> one click in the sidebar</sub></td>
</tr>
</table>

**Colour legend on the video:** 🟩 full PPE · 🟧 one item missing · 🟥 helmet and vest missing · ⬜ still checking · 🟪 fall / recognised name.

---

## 🚀 Quick start

### Windows (recommended): three double-clicks

> 📘 **Non-technical users:** follow the illustrated [Setup and User Guide (PDF)](SafetyAI_Setup_and_User_Guide.pdf).

| Step | Do this | What happens |
|:---:|---|---|
| **1** | Double-click **`setup.bat`** *(once per computer)* | Installs Python 3.11 if it's missing, CPU-only PyTorch and the AI models, optimises the models for this PC, and puts **SafetyAI - Start** / **SafetyAI - Stop** icons on the Desktop. Takes 10–20 min. |
| **2** | Double-click **SafetyAI - Start** | One window runs everything and the browser opens **http://localhost:8000**. |
| **3** | Sign in as **`admin` / `admin123`** | You are asked to choose your own password. |
| **■** | Double-click **SafetyAI - Stop** | Everything shuts down. Your data is kept. |

Then set up the site in this order: **Cameras → Safety zones → Workers & faces → Supervisors & alerts → Users & roles**.

**Good to know**
- No C++ compiler, no dlib and no Node.js are needed. The dashboard is pre-built in `frontend/dist`.
- Phones stream over **https://&lt;this-pc-ip&gt;:8443**, using a self-signed certificate that is created automatically. Use **Cameras → Connect phone** to get a QR code.
- Forgot the admin password? Run **`RESET_PASSWORD.bat`**.
- No camera to hand? **`DEMO.bat`** starts a simulated site with moving workers, one of them without a helmet. Demo data is kept separately in `backend/demo_data`.

### Linux / macOS / manual

```bash
git clone https://github.com/Naveenp7/workplace-safety.git
cd workplace-safety/backend

python -m venv venv && source venv/bin/activate          # Windows: venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python scripts/download_models.py                        # fetches only the files that are missing

python run.py                                            # dashboard: http://localhost:8000
                                                         # phones:    https://<your-ip>:8443
```

<details>
<summary><b>Frontend development (hot reload)</b></summary>

```bash
cd frontend
npm install
npm run dev:https        # http://localhost:3000, proxied to the backend on :8000
npm run build            # updates frontend/dist, which the backend serves
```
</details>

<details>
<summary><b>Configuration (<code>backend/.env</code>)</b></summary>

Copy `backend/.env.example` to `backend/.env`. The most useful options:

| Variable | Default | Meaning |
|---|---|---|
| `DEVICE` | `auto` | `auto`, `cpu`, `gpu` (Intel iGPU via OpenVINO) or `cuda` |
| `INFERENCE_THREADS` | `min(4, cores)` | CPU threads used for inference |
| `HTTP_PORT` | `8000` | Dashboard port |
| `PHONE_HTTPS_PORT` | `8443` | HTTPS port for phone cameras |

Everything else (PPE rules, zones, thresholds, performance mode) is set in the app under **Settings**, with no restart needed.
</details>

---

## 📷 Connecting cameras

| Camera | How |
|---|---|
| 💻 Laptop / USB webcam | *Laptop / USB webcam*, index `0` (or `1` for a second camera) |
| 📱 Any phone, **no app** | Add a *Phone browser* camera → **Connect phone** → scan the QR code. The link only streams into that one camera and expires after 24 h |
| 📱 Android, IP Webcam app | Tap *Start server* in the app and enter the address it shows, e.g. `192.168.1.23:8080` |
| 📱 DroidCam | Enter `192.168.1.23:4747` |
| 🎥 CCTV / NVR | `rtsp://user:pass@IP:554/...`. Use the **sub-stream** for speed (Hikvision `/Streaming/Channels/102`, Dahua `/cam/realmonitor?channel=1&subtype=1`) |
| 🎞️ Video file | Upload it. It plays in real time and loops |

Phones and the PC must be on the **same Wi-Fi**. **Test connection** shows a preview before you save.

---

## 🧠 How it works

```mermaid
flowchart LR
    A[📷 Cameras<br>webcam · phone · RTSP · file] --> B[Capture threads<br>newest frame only]
    B --> C[Inference manager<br>OpenVINO · ONNX · torch]
    C --> D[YOLOv8n-pose<br>people + 17 keypoints]
    C --> E[PPE model<br>helmet · vest · no-helmet · no-vest]
    C --> F[YOLOv8n<br>walkway objects]
    D & E & F --> G[Tracker + PPE association<br>head/torso regions, smoothing]
    G --> H[Zones · falls · posture]
    G --> I[YuNet + SFace<br>face identity]
    H & I --> J[Event engine<br>cooldown, de-dup, snapshots]
    J --> K[(SQLite)]
    J --> L[🔔 Dashboard · WhatsApp · webhook]
    K --> M[React dashboard<br>WebSocket live video]
```

| Stage | Model / method |
|---|---|
| People + 17 body keypoints | YOLOv8n-pose |
| Helmet / vest / no-helmet / no-vest | YOLOv8 construction-PPE model |
| Walkway obstructions | YOLOv8n (COCO) |
| Faces | OpenCV **YuNet** detector + **SFace** recogniser (128-d, cosine similarity). No dlib |

**Why it's accurate**
- **Body-aware PPE matching.** Helmets are matched to the **head region** taken from the keypoints, and vests to the **torso region**. Matching is one-to-one, so two workers can never share one helmet. *No-helmet* and *no-vest* detections count as negative evidence.
- **No flicker alarms.** Each tracked worker has a smoothed score per PPE item with hysteresis, plus a *must last N seconds* rule. One missed frame never raises an alarm.
- **Stable identities.** A face name needs several matching votes before it is assigned, so one bad frame can't produce a wrong name.

---

## ⚡ Performance

Measured on a 12th-gen Intel i5-1240P laptop (Iris Xe graphics). Time per analysed frame, all models running:

| Mode | Before tuning (ONNX, all cores) | **Now (OpenVINO, integrated GPU)** |
|---|---:|---:|
| Speed | ~600 ms | **~40 ms** |
| Balanced *(default)* | ~720 ms | **~57 ms** |
| Accuracy | ~1000 ms | **~85 ms** |

**How it stays fast**
- One inference thread serves every camera in turn, and each camera has its own analysis-fps limit (8–12 fps is plenty).
- Capture threads keep only the newest frame, so lag never builds up.
- Models are exported to **OpenVINO** (Intel GPU/CPU) or **ONNX Runtime**. Each backend is tested at start-up, with automatic fallback.
- Inference uses about 4 threads, not every core. On hybrid laptop CPUs, using all cores is 2–4× *slower*.
- Compiled models are cached, so after the first start they load in about 1 second.
- Object detection and face recognition run only as often as needed.

Run `python backend/scripts/benchmark.py` to measure your own machine. Choose **Speed / Balanced / Accuracy** in **Settings → Performance**.

---

## 🗂️ Project layout

```
├── setup.bat · START.bat · STOP.bat · DEMO.bat · RESET_PASSWORD.bat   one-click scripts (Windows)
├── SafetyAI_Setup_and_User_Guide.pdf                                  illustrated guide for end users
├── backend/
│   ├── run.py              starts the dashboard (:8000) and phone HTTPS (:8443) in one process
│   ├── app/
│   │   ├── api/            REST + WebSocket routes (auth, cameras, zones, events, workers, supervisors, analytics)
│   │   ├── vision/         detector, tracker, PPE logic, pose/fall, zones, faces, annotation
│   │   ├── streaming/      capture threads, per-camera pipeline, inference manager, WebSocket hub
│   │   ├── services/       event engine, notifier, analytics/forecast, settings, workers
│   │   └── models/         SQLAlchemy models (SQLite, WAL mode)
│   ├── scripts/            demo, model download/prepare, benchmark, admin reset
│   └── models/             model weights (+ cache/ with optimised exports)
├── frontend/               React 18 + TypeScript + Tailwind dashboard (pre-built in dist/)
├── docs/                   user-guide sources (HTML → PDF) and screenshots
└── tests/backend/          pytest: vision unit tests, end-to-end API/pipeline tests, real-model tests
```

---

## 🧪 Tests

```bash
python -m pytest tests -q        # 45 passed
```

The end-to-end tests run the real server, capture, pipeline, events, snapshots, notifications, analytics and WebSocket stream. They use a scripted detector and a synthetic video, so no camera or GPU is needed. The real-model tests check helmet, vest and face detection on sample images.

---

## 🔐 Security and privacy

- Everything stays on your computer: video, snapshots, faces and the database live in `backend/`.
- The default admin password **must** be changed on first sign-in.
- Session tokens are signed with a random key created at first start (`backend/data/secret.key`).
- Phone camera links are single-camera, signed and expire after 24 h.
- `backend/data`, snapshots, uploads and face data are git-ignored, because they contain personal data. **Never commit them.**

---

## 🤝 Contributing

Contributions are welcome: bug reports, new camera types, better models and translations.

1. Fork the repo and create a branch: `git checkout -b feature/my-idea`
2. Run the tests: `python -m pytest tests -q`
3. If you changed the dashboard, rebuild it: `cd frontend && npm run build`
4. Open a pull request describing **what** changed and **why**.

---

## 🙏 Built with

[Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics) ·
[OpenVINO](https://github.com/openvinotoolkit/openvino) ·
[ONNX Runtime](https://onnxruntime.ai/) ·
[OpenCV (YuNet, SFace)](https://github.com/opencv/opencv_zoo) ·
[FastAPI](https://fastapi.tiangolo.com/) ·
[SQLAlchemy](https://www.sqlalchemy.org/) ·
[React](https://react.dev/) ·
[Vite](https://vitejs.dev/) ·
[Tailwind CSS](https://tailwindcss.com/) ·
[Recharts](https://recharts.org/) ·
[CallMeBot](https://www.callmebot.com/)

<div align="center">
<br>
<sub>Made to keep people safe at work. ⛑️</sub>
</div>
