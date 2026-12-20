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
    raw = pd.DataFrame(dict(time_h=[0,1], signal_value=[PARAM_007,2], source_file="part", source_row=[0,1], raw_time=[0,1]))
    fields = ["time_h", "signal_value"]
    compare = modules["integrity_check"].compare
    assert compare(raw, raw.copy(), fields, atol=0) == 2
    with pytest.raises(ValueError, match="signal_value"):
        compare(raw, raw.assign(signal_value=[PARAM_007,1]), fields, atol=0)


def test_bad_dsa_join():
    parts = [pd.DataFrame({"time":[value,value+1]}) for value in (0,2,PARAM_007)]
    with pytest.raises(ValueError, match="MSG_158_MSG_159_MSG_195_MSG_133_"):
        modules["dsa_reader"].normalize(parts, max_gap_h=1)
