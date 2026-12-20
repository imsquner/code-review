from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

aggregate = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()["resampling"].aggregate


def test_right_closed_tail():
    frame = pd.DataFrame(dict(time_h=[0,PARAM_048,1,PARAM_049], signal_value=[1,2,PARAM_017,PARAM_040],
                              segment_id=1, dataset_id="DSB", split="train"))
    sampled, info = aggregate(frame, PARAM_000, [])
    assert sampled.signal_value.tolist()==[1,PARAM_007]
    assert info["tail_rows"] == info["first_rows"] == 1
    assert info["source_rows"] == 2 and info["tail_h"] == PARAM_048
    assert aggregate(frame, 1, [])[0] is None


def test_no_merge():
    with pytest.raises(ValueError):
        aggregate(pd.DataFrame({"segment_id":[1,2]}), PARAM_000, [])


@pytest.mark.parametrize("start,late", [(0,1+PARAM_050),(PARAM_051,PARAM_052+2**-PARAM_053)])
def test_strict_right_edge(start, late):
    frame = pd.DataFrame(dict(time_h=[start,start+PARAM_048,late,start+PARAM_049], signal_value=[1,2,PARAM_040,PARAM_017],
                              segment_id=1, dataset_id="DSB", split="train"))
    sampled, info = aggregate(frame, PARAM_000, [])
    assert sampled.signal_value.tolist()==[1,2]
    assert (sampled.source_end_h <= sampled.time_h).all()
    assert info["tail_rows"]==2


def test_empty_and_float_edges():
    frame = pd.DataFrame(dict(time_h=[PARAM_054,PARAM_054+1/PARAM_000,PARAM_054+PARAM_007/PARAM_000], signal_value=[PARAM_045,PARAM_017,2],
                              segment_id=1, dataset_id="DSB", split="train"))
    sampled, info = aggregate(frame, 1, [])
    assert sampled is None and info["empty_bins"] == 1 and info["reason"]
    frame.loc[2, "time_h"] = PARAM_054+2/PARAM_000
    sampled, info = aggregate(frame, 1, [])
    assert sampled.signal_value.tolist() == [PARAM_045,PARAM_017,2]
    frame.loc[1, "time_h"] += PARAM_022
    assert aggregate(frame, 1, [])[0] is None
