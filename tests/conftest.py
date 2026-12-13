import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

# isolated data directories for the whole test session (must be set before app imports)
_tmp = Path(tempfile.mkdtemp(prefix="safetyai_test_"))
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{(_tmp / 'test.db').as_posix()}")
for name in ("DATA_DIR", "SNAPSHOT_DIR", "UPLOAD_DIR", "FACE_DIR"):
    os.environ.setdefault(name, str(_tmp / name.lower()))
os.environ.setdefault("LOG_LEVEL", "WARNING")
