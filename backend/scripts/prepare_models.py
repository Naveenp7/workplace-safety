"""Run once by setup.bat: optimises the AI models for this computer so the first START is quick."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.settings_service import DEFAULTS, PERFORMANCE_PRESETS  # noqa: E402
from app.vision.detector import Detector, torch_threads_setup  # noqa: E402
from app.vision.faces import FaceEngine  # noqa: E402

torch_threads_setup()
mode = DEFAULTS["performance_mode"]
det = Detector(dict(DEFAULTS).get, lambda: PERFORMANCE_PRESETS[mode])
det.load_all()
for name, info in det.info().items():
    print(f"  [OK] {name:<9} ready ({info['backend']})")
faces = FaceEngine()
print("  [OK] face recognition ready" if faces.available else f"  [!] face recognition unavailable: {faces.error}")
