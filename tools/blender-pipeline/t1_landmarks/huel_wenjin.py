"""p01, Wenjin, NE forecourt. Looking in, the stair tower is on the right."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from campus_hero import run
from teaching_pair import classroom


def design(g):
    classroom(
        g,
        east=True,
        corner=2,
        name="文锦楼",
        course="第二教学楼",
        eye=(16.695, -33.774, 1.37),
        aim=(3.54, -0.28, 17.66),
        lens=44.81,
    )


if __name__ == "__main__":
    run(__file__, "p01", design)
