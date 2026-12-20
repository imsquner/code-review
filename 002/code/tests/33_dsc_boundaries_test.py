from pathlib import Path
from runpy import run_path

import pandas as pd

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


def test_segment_local_windows():
    config, _, _ = modules["analysis_config"].load()
    ready = [False]*PARAM_030 + [True]*PARAM_029
    frame = pd.DataFrame(dict(segment_id=[1]*PARAM_041+[2]*PARAM_041, time_h=range(PARAM_042),
                              dataset_id="DSC", split="train", warmed=ready*2))
    rows = modules["window_feasibility"].count(frame, config)
    assert len(rows)==PARAM_027 and all(row["origins"]==0 for row in rows)


def test_single_window():
    config, _, _ = modules["analysis_config"].load()
    frame = pd.DataFrame(dict(segment_id=1, time_h=range(PARAM_043), dataset_id="DSC", split="train",
                              warmed=[False]*PARAM_030 + [True]*PARAM_044))
    rows = modules["window_feasibility"].count(frame, config)
    assert [row["origins"] for row in rows] == [PARAM_006,PARAM_045,1]
    assert [row["nonoverlap"] for row in rows] == [PARAM_017,2,1]
    assert all(row["first_origin_h"] == PARAM_046 for row in rows)


def test_seconds():
    source = pd.DataFrame({"time":[PARAM_037,PARAM_047], "primary_value":[1,2]})
    out = modules["dsc_reader"].normalize([source], offset_h=PARAM_046)
    assert out.time_h.tolist()==[PARAM_046,PARAM_041]
