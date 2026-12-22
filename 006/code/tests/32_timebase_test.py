from pathlib import Path
from runpy import run_path

import numpy as np
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


@pytest.mark.parametrize("times", [[0,0], [1,0], [0,2], [0,np.nan]])
def test_bad_clock(times):
    with pytest.raises(ValueError):
        modules["timebase"].inspect(times, max_gap_h=1)


def test_exclusive_end():
    check = modules["boundaries"].check
    check(np.array([0, 1]), 0, 2)
    with pytest.raises(ValueError):
        check(np.array([0, 1, 2]), 0, 2)
