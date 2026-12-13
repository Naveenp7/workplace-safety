"""YOLO model loading (with CPU acceleration) and per-frame detection."""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from app.config import settings
from app.vision.types import FrameDetections, ObjectDet, PersonDet, PPEDet, iou_matrix

logger = logging.getLogger(__name__)


def _patch_torch_load() -> None:
    """Ultralytics checkpoints are full pickles; torch>=2.6 defaults to weights_only=True."""
    try:
        import torch

        if getattr(torch.load, "_safetyai_patched", False):
            return
        original = torch.load

        def compat_load(*args, **kwargs):
            kwargs.setdefault("weights_only", False)
            return original(*args, **kwargs)

        compat_load._safetyai_patched = True  # type: ignore[attr-defined]
        torch.load = compat_load
    except Exception:  # pragma: no cover
        pass


def normalize_ppe_label(name: str) -> Optional[str]:
    """Map the many PPE dataset label spellings onto helmet / vest / no_helmet / no_vest / person."""
    n = name.lower().replace("_", "").replace("-", "").replace(" ", "")
    negative = n.startswith("no") or n.startswith("without")
    if any(k in n for k in ("hardhat", "helmet")):
        return "no_helmet" if negative else "helmet"
    if "vest" in n:
        return "no_vest" if negative else "vest"
    if n in ("person", "worker", "people", "human"):
        return "person"
    return None


def _available_backend() -> str:
    pref = settings.ACCELERATION.lower()
    if pref == "torch":
        return "torch"
    if pref in ("auto", "openvino"):
        try:
            import openvino  # noqa: F401
            return "openvino"
        except Exception:
            if pref == "openvino":
                logger.warning("OpenVINO requested but not installed; falling back")
    if pref in ("auto", "onnx", "openvino"):
        try:
            import onnxruntime  # noqa: F401
            return "onnx"
        except Exception:
            pass
    return "torch"


class YoloModel:
    """A YOLO model bound to an input size, exported to the fastest available CPU runtime."""

    def __init__(self, weights: Path, imgsz: int, task: str):
        _patch_torch_load()
        from ultralytics import YOLO

        self.weights = weights
        self.imgsz = imgsz
        self.task = task
        self.backend = "torch"
        self.device = "cpu"

        base = YOLO(str(weights))
        self.names: dict[int, str] = dict(base.names)

        use_cuda = False
        if settings.DEVICE in ("auto", "cuda"):
            try:
                import torch
                use_cuda = torch.cuda.is_available()
            except Exception:
                use_cuda = False

        if use_cuda:
            self.device = "cuda:0"
            self.model = base
        else:
            self.model = self._accelerate(base)

        # warm-up
        self.predict(np.zeros((imgsz, imgsz, 3), dtype=np.uint8), conf=0.5)
        logger.info("Loaded %s (%s, imgsz=%d, backend=%s, device=%s)", weights.name, task, imgsz, self.backend, self.device)

    def _accelerate(self, base):
        from ultralytics import YOLO

        backend = _available_backend()
        if backend == "torch":
            return base
        cache = settings.MODELS_DIR / "cache"
        cache.mkdir(exist_ok=True)
        stem = f"{self.weights.stem}_{self.imgsz}"
        try:
            if backend == "openvino":
                target = cache / f"{stem}_openvino_model"
                if not target.exists():
                    logger.info("Exporting %s to OpenVINO (one-time, ~1 min)...", self.weights.name)
                    out = Path(base.export(format="openvino", imgsz=self.imgsz, half=False, verbose=False))
                    if out.resolve() != target.resolve():
                        out.replace(target)
            else:
                target = cache / f"{stem}.onnx"
                if not target.exists():
                    logger.info("Exporting %s to ONNX (one-time)...", self.weights.name)
                    out = Path(base.export(format="onnx", imgsz=self.imgsz, simplify=False, dynamic=False, verbose=False))
                    out.replace(target)
            model = YOLO(str(target), task=self.task)
            self.backend = backend
            return model
        except Exception as exc:
            logger.warning("Acceleration (%s) failed for %s, using PyTorch: %s", backend, self.weights.name, exc)
            return base

    def predict(self, frame: np.ndarray, conf: float, iou: float = 0.5, classes=None):
        return self.model.predict(
            frame, imgsz=self.imgsz, conf=conf, iou=iou, classes=classes,
            device=self.device, verbose=False, half=False,
        )[0]


class Detector:
    """Runs pose (people + keypoints), PPE and general-object models on a frame."""

    def __init__(self, settings_provider: Callable[[str], object], preset_provider: Callable[[], dict]):
        self._get = settings_provider
        self._preset = preset_provider
        self._models: dict[str, YoloModel] = {}
        self._lock = threading.Lock()
        self.ppe_available = False
        self.objects_available = False

    # -- model management -------------------------------------------------
    def _load(self, key: str, filename: str, imgsz: int, task: str) -> Optional[YoloModel]:
        cache_key = f"{key}:{imgsz}"
        model = self._models.get(cache_key)
        if model is not None:
            return model
        path = settings.model_path(filename)
        if not path.exists():
            logger.error("Model file missing: %s", path)
            return None
        with self._lock:
            model = self._models.get(cache_key)
            if model is None:
                # drop other sizes of the same model to save memory
                for k in [k for k in self._models if k.startswith(f"{key}:")]:
                    del self._models[k]
                model = YoloModel(path, imgsz, task)
                self._models[cache_key] = model
        return model

    def load_all(self) -> None:
        preset = self._preset()
        pose = self._load("pose", settings.POSE_MODEL, preset["pose_imgsz"], "pose")
        if pose is None:
            raise RuntimeError(f"Pose model not found at {settings.model_path(settings.POSE_MODEL)}")
        self.ppe_available = self._load("ppe", settings.PPE_MODEL, preset["ppe_imgsz"], "detect") is not None
        self.objects_available = self._load("obj", settings.OBJECT_MODEL, preset["object_imgsz"], "detect") is not None

    def info(self) -> dict:
        return {
            k: {"file": m.weights.name, "imgsz": m.imgsz, "backend": m.backend, "device": m.device}
            for k, m in self._models.items()
        }

    # -- inference -------------------------------------------------------
    def detect(self, frame: np.ndarray, run_ppe: bool = True, run_objects: bool = False) -> FrameDetections:
        preset = self._preset()
        out = FrameDetections()
        person_conf = float(self._get("person_confidence"))
        ppe_conf = float(self._get("ppe_confidence"))

        t0 = time.perf_counter()
        pose = self._load("pose", settings.POSE_MODEL, preset["pose_imgsz"], "pose")
        res = pose.predict(frame, conf=person_conf, iou=0.5)
        if res.boxes is not None and len(res.boxes):
            boxes = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            kps = res.keypoints.data.cpu().numpy() if res.keypoints is not None else None
            for i in range(len(boxes)):
                out.persons.append(PersonDet(boxes[i].astype(np.float32), float(confs[i]),
                                             kps[i].astype(np.float32) if kps is not None else None))
        out.timings["pose"] = (time.perf_counter() - t0) * 1000

        if run_ppe:
            t0 = time.perf_counter()
            ppe = self._load("ppe", settings.PPE_MODEL, preset["ppe_imgsz"], "detect")
            if ppe is not None:
                out.ppe_ran = True
                res = ppe.predict(frame, conf=min(ppe_conf, 0.25), iou=0.45)
                extra_people = []
                if res.boxes is not None:
                    for b, c, k in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy(),
                                       res.boxes.cls.cpu().numpy().astype(int)):
                        kind = normalize_ppe_label(ppe.names.get(int(k), ""))
                        if kind is None:
                            continue
                        if kind == "person":
                            if c >= person_conf:
                                extra_people.append(PersonDet(b.astype(np.float32), float(c), None))
                            continue
                        # positives need the configured confidence; negatives are evidence too
                        if c >= (ppe_conf if kind in ("helmet", "vest") else ppe_conf + 0.1):
                            out.ppe.append(PPEDet(kind, b.astype(np.float32), float(c)))
                # people the pose model missed (e.g. heavily occluded) but the PPE model saw as workers
                if extra_people:
                    known = np.array([p.bbox for p in out.persons]) if out.persons else np.zeros((0, 4))
                    for p in extra_people:
                        if len(known) == 0 or iou_matrix(p.bbox[None], known).max() < 0.3:
                            out.persons.append(p)
            out.timings["ppe"] = (time.perf_counter() - t0) * 1000

        if run_objects:
            t0 = time.perf_counter()
            obj = self._load("obj", settings.OBJECT_MODEL, preset["object_imgsz"], "detect")
            if obj is not None:
                out.objects_ran = True
                res = obj.predict(frame, conf=0.35, iou=0.5)
                if res.boxes is not None:
                    for b, c, k in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy(),
                                       res.boxes.cls.cpu().numpy().astype(int)):
                        label = obj.names.get(int(k), str(k))
                        if label == "person":
                            continue
                        out.objects.append(ObjectDet(label, b.astype(np.float32), float(c)))
            out.timings["objects"] = (time.perf_counter() - t0) * 1000
        return out


class ScriptedDetector:
    """Detector stand-in for tests and demo mode: returns whatever ``script(frame_index, frame)`` yields."""

    ppe_available = True
    objects_available = True

    def __init__(self, script: Optional[Callable[[int, np.ndarray], FrameDetections]] = None):
        self.script = script or (lambda i, f: FrameDetections(ppe_ran=True))
        self._i = 0

    def load_all(self) -> None:
        pass

    def info(self) -> dict:
        return {"scripted": {"file": "-", "imgsz": 0, "backend": "mock", "device": "cpu"}}

    def detect(self, frame: np.ndarray, run_ppe: bool = True, run_objects: bool = False) -> FrameDetections:
        self._i += 1
        det = self.script(self._i, frame)
        det.ppe_ran = run_ppe
        det.objects_ran = run_objects
        if not run_objects:
            det.objects = []
        return det


def torch_threads_setup() -> None:
    try:
        import cv2
        import torch

        cores = os.cpu_count() or 4
        torch.set_num_threads(max(2, cores - 2))
        cv2.setNumThreads(2)
    except Exception:
        pass
