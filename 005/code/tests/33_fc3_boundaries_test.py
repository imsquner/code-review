from pathlib import Path
from runpy import run_path

import pandas as pd

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


def test_segment_local_windows():
    config, _, _ = modules["analysis_config"].load()
    ready = [False]*27 + [True]*24
    frame = pd.DataFrame(dict(segment_id=[1]*51+[2]*51, time_h=range(102),
                              dataset_id="FC3", split="train", warmed=ready*2))
    rows = modules["window_feasibility"].count(frame, config)
    assert len(rows)==6 and all(row["origins"]==0 for row in rows)


def test_single_window():
    config, _, _ = modules["analysis_config"].load()
    frame = pd.DataFrame(dict(segment_id=1, time_h=range(63), dataset_id="FC3", split="train",
                              warmed=[False]*27 + [True]*36))
    rows = modules["window_feasibility"].count(frame, config)
    assert [row["origins"] for row in rows] == [10,7,1]
    assert [row["nonoverlap"] for row in rows] == [4,2,1]
    assert all(row["first_origin_h"] == 50 for row in rows)


def test_seconds():
    source = pd.DataFrame({"time":[20,3620], "voltage":[1,2]})
    out = modules["fc3_reader"].normalize([source], offset_h=50)
    assert out.time_h.tolist()==[50,51]
