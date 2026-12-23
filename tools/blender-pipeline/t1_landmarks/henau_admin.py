"""河南农业大学龙子湖校区 · 行政综合楼。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from henau_classical import run
from henau_halls import admin

if __name__ == "__main__":
    run(__file__, admin)
