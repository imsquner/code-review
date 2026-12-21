from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()
config, _, _ = modules["analysis_config"].load()
derive = modules["filter_views"].derive


def test_future_perturbation():
    frame = pd.DataFrame(dict(time_h=range(40), voltage_v=np.arange(40.), split="train", dataset_id="FC1", segment_id=1))
    first = derive([frame], config, carry=True)
    frame.loc[30:, "voltage_v"] += 50
    second = derive([frame], config, carry=True)
    pd.testing.assert_frame_equal(first.iloc[:30], second.iloc[:30])
    assert first.ema9.iloc[1]==pytest.approx(.2)
    assert first.dema5.iloc[1]==pytest.approx(5/9)
    assert first.warmed.sum()==13


def test_reset_and_split():
    left = pd.DataFrame(dict(time_h=[0,1], voltage_v=1., split="train", dataset_id="FC3", segment_id=1))
    right = left.assign(time_h=[2,3], voltage_v=2., segment_id=2)
    assert derive([left,right],config,carry=False).ema9.iloc[2]==2
    edges = [("FC3", "train", 1, 2, 1, 2)]
    assert derive([left,right],config,carry=True,reviewed_edges=edges).ema9.iloc[2]==pytest.approx(1.2)
    with pytest.raises(ValueError):
        derive([left,right],config,carry=True)
    with pytest.raises(ValueError):
        derive([left,right.assign(segment_id=3)],config,carry=False)
    gap = right.assign(time_h=[101,102], voltage_v=5.)
    with pytest.raises(ValueError):
        derive([left,gap],config,carry=True,reviewed_edges=[("FC3","train",1,2,1,101)])
    assert derive([left,gap],config,carry=False).ema9.iloc[2]==5
    with pytest.raises(ValueError):
        derive([left,right.assign(split="validation")],config,carry=True)


def test_restart_and_warmup():
    frame = pd.DataFrame(dict(time_h=range(60), voltage_v=[100.]+[1.]*59,
                              split="train", dataset_id="FC3", segment_id=2))
    result = derive([frame],config,carry=False)
    assert result.restart_phase.tolist()==[True]*27+[False]*33
    effect = modules["filter_effects"].summarize(result,modules["sampling_scales"].spectrum,32)[0]
    assert effect["signals"]["voltage_v"]["peak"]==1
    count = modules["window_feasibility"].count
    assert count(result.iloc[:53],config)[0]["origins"]==0
    assert count(result.iloc[:54],config)[0]["first_origin_h"]==50
    assert count(result.iloc[:54],config)[0]["last_origin_h"]==50
    with pytest.raises(ValueError):
        count(result.assign(warmed=True),config)
