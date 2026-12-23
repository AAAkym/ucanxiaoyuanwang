"""河南农业大学龙子湖校区 · 第一实验楼。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from henau_classical import run
from henau_labs import first

if __name__ == "__main__":
    run(__file__, first)
