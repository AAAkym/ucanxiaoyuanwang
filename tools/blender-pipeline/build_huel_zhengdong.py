import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import build

try:
    build("huel-zhengdong")
except Exception:  # noqa: BLE001 - propagate failures as Blender process status
    import traceback

    traceback.print_exc()
    sys.exit(1)
