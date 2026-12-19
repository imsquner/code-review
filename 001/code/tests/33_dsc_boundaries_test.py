from pathlib import Path
from runpy import run_path

import pandas as pd

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


def test_segment_local_windows():
    config, _, _ = modules["analysis_config"].load()
    frame = pd.DataFrame(dict(segment_id=[1]*PARAM_018+[2]*PARAM_018, time_h=range(PARAM_035),
                              dataset_id="DSC", split="train", warmed=True))
    rows = modules["window_feasibility"].count(frame, config)
    assert len(rows)==PARAM_024 and all(row["origins"]==0 for row in rows)


def test_single_window():
    config, _, _ = modules["analysis_config"].load()
    frame = pd.DataFrame(dict(segment_id=1, time_h=range(PARAM_036), dataset_id="DSC", split="train", warmed=True))
    rows = modules["window_feasibility"].count(frame, config)
    assert [row["origins"] for row in rows] == [PARAM_006,PARAM_037,1]
    assert [row["nonoverlap"] for row in rows] == [PARAM_013,2,1]


def test_seconds():
    source = pd.DataFrame({"time":[PARAM_031,PARAM_038], "primary_value":[1,2]})
    out = modules["dsc_reader"].normalize([source], offset_h=PARAM_039)
    assert out.time_h.tolist()==[PARAM_039,PARAM_040]
