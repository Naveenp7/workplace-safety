"""Download any missing model files into backend/models (all free, open licences).

    python scripts/download_models.py
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"

SOURCES = {
    # people + 17 body keypoints (fall / posture / head & torso regions for PPE matching)
    "yolov8n-pose.pt": "https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n-pose.pt",
    # helmet / vest / no-helmet / no-vest + more construction PPE classes
    "construction_ppe_model.pt": "https://huggingface.co/killuminati1/construction-ppe-yolov8/resolve/main/best.pt",
    # COCO objects for walkway obstruction
    "yolov8n.pt": "https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n.pt",
    # OpenCV Zoo face detector + face recogniser (fast on CPU, no dlib)
    "face_detection_yunet_2023mar.onnx":
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx":
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def main() -> int:
    MODELS.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, url in SOURCES.items():
        target = MODELS / name
        if target.exists() and target.stat().st_size > 100_000:
            print(f"  [ok]   {name}")
            continue
        print(f"  [get]  {name} ...", end="", flush=True)
        tmp = target.with_suffix(target.suffix + ".part")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "safetyai-setup"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            tmp.replace(target)
            print(f" {target.stat().st_size / 1e6:.1f} MB")
        except Exception as exc:  # keep going; the app degrades gracefully without optional models
            tmp.unlink(missing_ok=True)
            failed += 1
            print(f" FAILED ({exc})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
