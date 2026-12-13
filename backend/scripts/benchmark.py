"""Measure the real AI models on this computer and sanity-check their detections.

    python scripts/benchmark.py [image ...]

Loads the same Detector the server uses (exporting to OpenVINO / ONNX on first run), runs it on sample
images and prints per-model latency, the CPU backend in use and what was detected - a quick way to see
how many cameras this PC can handle in each performance mode.
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402

from app.services.settings_service import DEFAULTS, PERFORMANCE_PRESETS  # noqa: E402
from app.vision.detector import Detector, torch_threads_setup  # noqa: E402
from app.vision.faces import FaceEngine  # noqa: E402


def sample_images(args: list[str]) -> list[Path]:
    if args:
        return [Path(a) for a in args]
    import ultralytics

    assets = Path(ultralytics.__file__).parent / "assets"
    return sorted(assets.glob("*.jpg"))


def main() -> None:
    torch_threads_setup()
    images = [(p, cv2.imread(str(p))) for p in sample_images(sys.argv[1:])]
    images = [(p, im) for p, im in images if im is not None]
    if not images:
        sys.exit("No images found")

    for mode in ("speed", "balanced", "accuracy"):
        settings = dict(DEFAULTS, performance_mode=mode)
        det = Detector(settings.get, lambda m=mode: PERFORMANCE_PRESETS[m])
        t0 = time.perf_counter()
        det.load_all()
        print(f"\n=== {mode.upper()} mode  (models ready in {time.perf_counter() - t0:.1f}s)")
        for name, info in det.info().items():
            print(f"  {name:<8} {info['backend']:<9} {info['imgsz']}px  {info['file']}")
        times, live = [], []
        for path, img in images:
            det.detect(img, run_ppe=True, run_objects=True)  # warm-up per size
            runs = []
            for _ in range(5):
                t = time.perf_counter()
                out = det.detect(img, run_ppe=True, run_objects=True)
                runs.append((time.perf_counter() - t) * 1000)
            ms = statistics.median(runs)
            times.append(ms)
            # live pipeline: pose + PPE every frame, walkway objects every `obstacle_interval` frames
            live.append(out.timings.get("pose", 0) + out.timings.get("ppe", 0)
                        + out.timings.get("objects", 0) / DEFAULTS["obstacle_interval"])
            ppe = ", ".join(f"{p.kind}:{p.conf:.2f}" for p in out.ppe) or "none"
            objs = ", ".join(sorted({o.label for o in out.objects})) or "none"
            print(f"  {path.name:<14} {ms:6.0f} ms | people {len(out.persons)} | PPE {ppe} | objects {objs}")
            print(f"  {'':<14} timings: " + ", ".join(f"{k} {v:.0f}ms" for k, v in out.timings.items()))
        per_frame = statistics.mean(live)
        fps = 1000 / per_frame
        print(f"  -> live pipeline ~{per_frame:.0f} ms/frame = ~{fps:.0f} analysed frames/s in total, "
              f"enough for ~{max(1, int(fps / 8))} camera(s) at 8 fps each")

    faces = FaceEngine()
    print(f"\nFace engine available: {faces.available} {faces.error or ''}")
    for path, img in images:
        t = time.perf_counter()
        found = faces.detect(img)
        print(f"  {path.name:<14} faces {len(found)} in {(time.perf_counter() - t) * 1000:.0f} ms")


if __name__ == "__main__":
    main()
