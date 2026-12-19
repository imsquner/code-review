from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite(bad):
    frame = pd.DataFrame(dict(time_h=[0,1], signal_value=[PARAM_007,bad]))
    with pytest.raises(ValueError, match="signal_value"):
        modules["raw_validator"].validate(frame, [])


def test_changed_row():
    raw = pd.DataFrame(dict(time_h=[0,1], signal_value=[PARAM_007,2]))
    compare = modules["integrity_check"].compare
    assert compare(raw, raw.copy(), list(raw), atol=0) == 2
    with pytest.raises(ValueError, match="signal_value"):
        compare(raw, raw.assign(signal_value=[PARAM_007,1]), list(raw), atol=0)


def test_bad_dsa_join():
    parts = [pd.DataFrame({"time":[value]}) for value in (0,1,1)]
    with pytest.raises(ValueError):
        modules["dsa_reader"].normalize(parts, max_gap_h=1)
