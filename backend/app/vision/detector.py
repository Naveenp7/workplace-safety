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


def cpu_threads() -> int:
    """Inference threads. Using every logical core is 2-4x *slower* on hybrid Intel CPUs (P+E cores)
    and with hyper-threading; ~4 threads is the sweet spot for nano models on laptops."""
    env = os.environ.get("INFERENCE_THREADS")
    if env and env.isdigit():
        return max(1, int(env))
    try:
        import psutil
        physical = psutil.cpu_count(logical=False) or 4
    except Exception:
        physical = max(1, (os.cpu_count() or 4) // 2)
    return max(1, min(4, physical))


_ov_cache_enabled = False


def _enable_openvino_cache() -> None:
    """Persist compiled OpenVINO blobs so GPU/CPU compilation (~10 s per model) only happens once.
    Ultralytics creates its own ov.Core(), so every Core gets the cache directory set on creation."""
    global _ov_cache_enabled
    if _ov_cache_enabled:
        return
    try:
        import openvino as ov

        cache_dir = str(settings.MODELS_DIR / "cache" / "openvino_blobs")
        os.makedirs(cache_dir, exist_ok=True)
        base_core = ov.Core

        class CachedCore(base_core):  # type: ignore[misc, valid-type]
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                try:
                    self.set_property({"CACHE_DIR": cache_dir})
                except Exception:
                    pass

        ov.Core = CachedCore
        _ov_cache_enabled = True
    except Exception:
        pass


def _openvino_devices() -> list[str]:
    try:
        import openvino as ov
        return list(ov.Core().available_devices)
    except Exception:
        return []


def _candidates() -> list[tuple[str, str]]:
    """(backend, device) options in order of preference for this machine."""
    pref = settings.ACCELERATION.lower()
    dev = settings.DEVICE.lower()
    out: list[tuple[str, str]] = []
    if pref in ("auto", "openvino"):
        devices = _openvino_devices()
        if devices:
            _enable_openvino_cache()
            # Intel integrated GPU: ~3x faster than the CPU and leaves the CPU free for video decoding
            if dev in ("auto", "gpu") and any(d.startswith("GPU") for d in devices):
                out.append(("openvino", "intel:gpu"))
            out.append(("openvino", "intel:cpu"))
    if pref in ("auto", "onnx", "openvino"):
        try:
            import onnxruntime  # noqa: F401
            out.append(("onnx", "cpu"))
        except Exception:
            pass
    out.append(("torch", "cpu"))
    return out


def _tune_onnx_sessions(model, path: Path) -> None:
    """Ultralytics creates its ONNX Runtime session with default threading (all logical cores), which is
    much slower on laptop CPUs. Find that session (internals differ between versions) and replace it."""
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.intra_op_num_threads = cpu_threads()
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

    seen: set[int] = set()

    def walk(obj, depth: int) -> bool:
        if obj is None or depth > 4 or id(obj) in seen:
            return False
        seen.add(id(obj))
        sess = getattr(obj, "session", None)
        if isinstance(sess, ort.InferenceSession):
            obj.session = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
            return True
        for name in ("predictor", "model", "backend"):
            if walk(getattr(obj, name, None), depth + 1):
                return True
        return False

    if not walk(model, 0):
        logger.info("Could not tune ONNX Runtime threads for %s (ultralytics internals changed)", path.name)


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
            self.device, self.backend, self.model = "cuda:0", "torch", base
            self.predict(np.zeros((imgsz, imgsz, 3), dtype=np.uint8), conf=0.5)
        else:
            self._accelerate(base)
        logger.info("Loaded %s (%s, imgsz=%d, backend=%s, device=%s)", weights.name, task, imgsz, self.backend, self.device)

    def _export(self, base, backend: str) -> Path:
        cache = settings.MODELS_DIR / "cache"
        cache.mkdir(exist_ok=True)
        stem = f"{self.weights.stem}_{self.imgsz}"
        if backend == "openvino":
            target = cache / f"{stem}_openvino_model"
            if not target.exists():
                logger.info("Optimising %s for this computer (OpenVINO, one-time ~1 min)...", self.weights.name)
                out = Path(base.export(format="openvino", imgsz=self.imgsz, verbose=False))
                if out.resolve() != target.resolve():
                    out.replace(target)
            return target
        target = cache / f"{stem}.onnx"
        if not target.exists():
            logger.info("Optimising %s for this computer (ONNX, one-time)...", self.weights.name)
            out = Path(base.export(format="onnx", imgsz=self.imgsz, simplify=False, dynamic=False, verbose=False))
            out.replace(target)
        return target

    def _accelerate(self, base) -> None:
        """Try each runtime/device in order of speed and keep the first one that really works."""
        from ultralytics import YOLO

        dummy = np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8)
        for backend, device in _candidates():
            try:
                if backend == "torch":
                    model = base
                else:
                    path = self._export(base, backend)
                    model = YOLO(str(path), task=self.task)
                self.model, self.backend, self.device = model, backend, device
                self.predict(dummy, conf=0.5)  # compiles / warms up; raises if the device is unusable
                if backend == "onnx":
                    _tune_onnx_sessions(model, path)
                    self.predict(dummy, conf=0.5)
                if backend == "openvino":
                    self.backend = "openvino-gpu" if device == "intel:gpu" else "openvino"
                return
            except Exception as exc:
                logger.warning("%s on %s unavailable for %s (%s) - trying next option", backend, device, self.weights.name, exc)
        raise RuntimeError(f"Could not load {self.weights.name} with any runtime")

    def predict(self, frame: np.ndarray, conf: float, iou: float = 0.5, classes=None):
        return self.model.predict(
            frame, imgsz=self.imgsz, conf=conf, iou=iou, classes=classes,
            device=self.device, verbose=False,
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


def quiet_libraries() -> None:
    """Hide harmless library warnings so the START window stays readable for non-technical users."""
    try:
        from ultralytics.utils import LOGGER as UL

        UL.setLevel(logging.ERROR)
    except Exception:
        pass
    try:
        import cv2

        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except Exception:
        pass


def torch_threads_setup() -> None:
    quiet_libraries()
    try:
        import cv2
        import torch

        torch.set_num_threads(cpu_threads())
        cv2.setNumThreads(2)
    except Exception:
        pass
