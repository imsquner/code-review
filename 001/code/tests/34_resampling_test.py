from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

aggregate = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()["resampling"].aggregate


def test_right_closed_tail():
    frame = pd.DataFrame(dict(time_h=[0,PARAM_041,1,PARAM_042], signal_value=[1,2,PARAM_013,PARAM_034],
                              segment_id=1, dataset_id="DSB", split="train"))
    sampled, info = aggregate(frame, PARAM_000, [])
    assert sampled.signal_value.tolist()==[1,PARAM_007]
    assert info=={"tail_rows":1, "first_rows":1}
    assert aggregate(frame, 1, [])[0] is None


def test_no_merge():
    with pytest.raises(ValueError):
        aggregate(pd.DataFrame({"segment_id":[1,2]}), PARAM_000, [])
