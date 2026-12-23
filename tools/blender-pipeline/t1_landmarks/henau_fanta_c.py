"""河南农业大学龙子湖校区 · 繁塔楼C区。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from henau_classical import run
from henau_wings import wing

if __name__ == "__main__":
    run(__file__, wing)
