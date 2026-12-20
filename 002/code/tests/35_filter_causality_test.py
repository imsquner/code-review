from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()
config, _, _ = modules["analysis_config"].load()
derive = modules["filter_views"].derive


def test_future_perturbation():
    frame = pd.DataFrame(dict(time_h=range(PARAM_055), signal_value=np.arange(PARAM_056), split="train", dataset_id="DSA", segment_id=1))
    first = derive([frame], config, carry=True)
    frame.loc[PARAM_025:, "signal_value"] += PARAM_046
    second = derive([frame], config, carry=True)
    pd.testing.assert_frame_equal(first.iloc[:PARAM_025], second.iloc[:PARAM_025])
    assert first.filtered_second.iloc[1]==pytest.approx(PARAM_057)
    assert first.filtered_first.iloc[1]==pytest.approx(PARAM_023/PARAM_032)
    assert first.warmed.sum()==PARAM_058


def test_reset_and_split():
    left = pd.DataFrame(dict(time_h=[0,1], signal_value=PARAM_059, split="train", dataset_id="DSC", segment_id=1))
    right = left.assign(time_h=[2,PARAM_007], signal_value=PARAM_060, segment_id=2)
    assert derive([left,right],config,carry=False).filtered_second.iloc[2]==2
    edges = [("DSC", "train", 1, 2, 1, 2)]
    assert derive([left,right],config,carry=True,reviewed_edges=edges).filtered_second.iloc[2]==pytest.approx(PARAM_061)
    with pytest.raises(ValueError):
        derive([left,right],config,carry=True)
    with pytest.raises(ValueError):
        derive([left,right.assign(segment_id=PARAM_007)],config,carry=False)
    gap = right.assign(time_h=[PARAM_062,PARAM_042], signal_value=PARAM_063)
    with pytest.raises(ValueError):
        derive([left,gap],config,carry=True,reviewed_edges=[("DSC","train",1,2,1,PARAM_062)])
    assert derive([left,gap],config,carry=False).filtered_second.iloc[2]==PARAM_023
    with pytest.raises(ValueError):
        derive([left,right.assign(split="validation")],config,carry=True)


def test_restart_and_warmup():
    frame = pd.DataFrame(dict(time_h=range(PARAM_000), signal_value=[PARAM_064]+[PARAM_059]*PARAM_065,
                              split="train", dataset_id="DSC", segment_id=2))
    result = derive([frame],config,carry=False)
    assert result.restart_phase.tolist()==[True]*PARAM_030+[False]*PARAM_066
    effect = modules["filter_effects"].summarize(result,modules["sampling_scales"].spectrum,PARAM_031)[0]
    assert effect["signals"]["signal_value"]["peak"]==1
    count = modules["window_feasibility"].count
    assert count(result.iloc[:PARAM_067],config)[0]["origins"]==0
    assert count(result.iloc[:PARAM_068],config)[0]["first_origin_h"]==PARAM_046
    assert count(result.iloc[:PARAM_068],config)[0]["last_origin_h"]==PARAM_046
    with pytest.raises(ValueError):
        count(result.assign(warmed=True),config)
