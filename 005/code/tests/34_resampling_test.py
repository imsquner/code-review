from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

aggregate = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()["resampling"].aggregate


def test_right_closed_tail():
    frame = pd.DataFrame(dict(time_h=[0,.5,1,1.5], voltage_v=[1,2,4,100],
                              segment_id=1, dataset_id="FC2", split="train"))
    sampled, info = aggregate(frame, 60, [])
    assert sampled.voltage_v.tolist()==[1,3]
    assert info["tail_rows"] == info["first_rows"] == 1
    assert info["source_rows"] == 2 and info["tail_h"] == .5
    assert aggregate(frame, 1, [])[0] is None


def test_no_merge():
    with pytest.raises(ValueError):
        aggregate(pd.DataFrame({"segment_id":[1,2]}), 60, [])


@pytest.mark.parametrize("start,late", [(0,1+1e-13),(900,901+2**-42)])
def test_strict_right_edge(start, late):
    frame = pd.DataFrame(dict(time_h=[start,start+.5,late,start+1.5], voltage_v=[1,2,100,4],
                              segment_id=1, dataset_id="FC2", split="train"))
    sampled, info = aggregate(frame, 60, [])
    assert sampled.voltage_v.tolist()==[1,2]
    assert (sampled.source_end_h <= sampled.time_h).all()
    assert info["tail_rows"]==2


def test_empty_and_float_edges():
    frame = pd.DataFrame(dict(time_h=[900.1,900.1+1/60,900.1+3/60], voltage_v=[7,4,2],
                              segment_id=1, dataset_id="FC2", split="train"))
    sampled, info = aggregate(frame, 1, [])
    assert sampled is None and info["empty_bins"] == 1 and info["reason"]
    frame.loc[2, "time_h"] = 900.1+2/60
    sampled, info = aggregate(frame, 1, [])
    assert sampled.voltage_v.tolist() == [7,4,2]
    frame.loc[1, "time_h"] += 1e-9
    assert aggregate(frame, 1, [])[0] is None
