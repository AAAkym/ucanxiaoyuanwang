"""p02, Wentao. The museum and main door share the NW forecourt by the courts."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from campus_hero import run
from teaching_pair import classroom


def design(g):
    classroom(
        g,
        east=False,
        corner=2,
        name="文韬楼",
        course="第一教学楼",
        eye=(16.525, -30.203, 1.57),
        aim=(3.75, -3.16, 13.97),
        lens=48.81,
    )


if __name__ == "__main__":
    run(__file__, "p02", design)
