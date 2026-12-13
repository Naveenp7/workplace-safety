"""Integration test on the REAL neural networks (skipped when the model files are not present).

Runs the actual YOLO pose + PPE models and the face engine through the live CameraPipeline on real photos
of people without PPE, and checks the whole chain ends in a PPE-violation incident."""
from __future__ import annotations

import time
from pathlib import Path

import cv2
import pytest

from app.config import settings

MODELS = ["yolov8n-pose.pt", "construction_ppe_model.pt", "yolov8n.pt"]
pytestmark = pytest.mark.skipif(
    not all((settings.MODELS_DIR / m).exists() for m in MODELS), reason="model weights not downloaded")


@pytest.fixture(scope="module")
def detector():
    from app.services.settings_service import DEFAULTS, PERFORMANCE_PRESETS
    from app.vision.detector import Detector

    det = Detector(dict(DEFAULTS).get, lambda: PERFORMANCE_PRESETS["balanced"])
    det.load_all()
    return det


def _asset(name: str):
    import ultralytics

    img = cv2.imread(str(Path(ultralytics.__file__).parent / "assets" / name))
    assert img is not None
    return img


def test_people_and_missing_ppe_are_detected(detector):
    out = detector.detect(_asset("bus.jpg"), run_ppe=True, run_objects=True)
    assert len(out.persons) >= 3                       # pedestrians in the photo
    assert all(p.keypoints is not None for p in out.persons)
    kinds = {p.kind for p in out.ppe}
    assert "no_helmet" in kinds                        # nobody wears a helmet
    assert "helmet" not in kinds and "vest" not in kinds
    assert "bus" in {o.label for o in out.objects}


def test_pipeline_raises_ppe_violation_on_real_frames(detector, monkeypatch):
    from app.services.settings_service import DEFAULTS, PERFORMANCE_PRESETS
    from app.streaming.pipeline import CameraPipeline

    values = dict(DEFAULTS, violation_seconds=0.5, face_recognition=False)
    pipe = CameraPipeline(1, "Real cam", values.get, lambda: PERFORMANCE_PRESETS["balanced"])
    frame = _asset("bus.jpg")
    incidents = []
    for _ in range(12):
        meta, inc = pipe.process(frame, detector, None)
        incidents += inc
        time.sleep(0.06)
    statuses = {w["status"] for w in meta["workers"]}
    assert statuses & {"violation", "helmet_missing"}, statuses
    ppe = [i for i in incidents if i.event_type == "ppe_violation"]
    assert ppe and "helmet" in ppe[0].details["missing"]


def test_face_engine_finds_and_embeds_faces():
    from app.vision.faces import FaceEngine

    eng = FaceEngine()
    assert eng.available, eng.error
    img = _asset("zidane.jpg")
    faces = eng.detect(img)
    assert len(faces) >= 2
    emb, aligned, quality, err = eng.enroll_image(img)
    assert err is None or emb is not None


def test_face_recognition_matches_same_person_not_others():
    import numpy as np

    from app.vision.faces import FaceEngine

    eng = FaceEngine()
    img = _asset("zidane.jpg")
    emb_a, _, _, err = eng.enroll_image(img)
    assert emb_a is not None, err
    smaller = cv2.resize(img, None, fx=0.6, fy=0.6)            # same person, lower resolution
    emb_b, _, _, err = eng.enroll_image(smaller)
    assert emb_b is not None, err
    other, _, _, _ = eng.enroll_image(_asset("bus.jpg"))      # a different person
    cos = lambda a, b: float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    from app.services.settings_service import DEFAULTS
    thr = DEFAULTS["face_match_threshold"]
    assert cos(emb_a, emb_b) > thr + 0.1, cos(emb_a, emb_b)
    if other is not None:
        assert cos(emb_a, other) < thr, cos(emb_a, other)
