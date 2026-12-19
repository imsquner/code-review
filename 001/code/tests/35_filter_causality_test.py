from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()
config, _, _ = modules["analysis_config"].load()
derive = modules["filter_views"].derive


def test_future_perturbation():
    frame = pd.DataFrame(dict(time_h=range(PARAM_043), signal_value=np.arange(PARAM_044), split="train", dataset_id="DSA"))
    first = derive([frame], config, carry=True)
    frame.loc[PARAM_022:, "signal_value"] += PARAM_039
    second = derive([frame], config, carry=True)
    pd.testing.assert_frame_equal(first.iloc[:PARAM_022], second.iloc[:PARAM_022])
    assert first.filtered_second.iloc[1]==pytest.approx(PARAM_045)
    assert first.filtered_first.iloc[1]==pytest.approx(PARAM_020/PARAM_028)
    assert first.warmed.sum()==PARAM_046


def test_reset_and_split():
    left = pd.DataFrame(dict(time_h=[0,1], signal_value=PARAM_047, split="train", dataset_id="DSC"))
    right = left.assign(time_h=[2,PARAM_007], signal_value=PARAM_048)
    assert derive([left,right],config,carry=False).filtered_second.iloc[2]==2
    assert derive([left,right],config,carry=True).filtered_second.iloc[2]==pytest.approx(PARAM_049)
    with pytest.raises(ValueError):
        derive([left,right.assign(split="validation")],config,carry=True)
