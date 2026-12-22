import json
from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


def segment(number, times, voltage):
    return pd.DataFrame(dict(dataset_id="FC3", segment_id=number, split="train",
                             time_h=times, voltage_v=voltage, current=1))


def test_recovery():
    left = segment(1, [0, .5, 1], [100, 2, 4])
    right = segment(2, [2.1, 3.1, 4.1, 5.1], [20, 4, 5, 9])
    compare = modules["recovery"].compare
    row, short = compare([left, right], [3, 6], ["current"])
    assert row["instant_changes"]["voltage_v"] == 16
    assert row["changes"]["voltage_v"] == row["cumulative_changes"]["voltage_v"] == 3
    assert row["last_hour_changes"]["voltage_v"] == 6
    assert short["unavailable"] and short["last_hour_changes"] is None
    assert compare([left, right.drop(1)], [3], [])[0]["unavailable"]
    sparse = segment(2, [2, 2.1, 5], [1,2,3])
    assert compare([left, sparse], [1], [])[0]["unavailable"]
    for origin in (2.,900.):
        late = np.nextafter(origin+1, np.inf)
        edge = segment(2, [origin,origin+.5,late,origin+2], [0,1,999,0])
        assert compare([left, edge], [1], [])[0]["cumulative_coverage"]["count"] == 1
    right["segment_id"] = 3
    with pytest.raises(ValueError):
        compare([left, right], [3], [])
    with pytest.raises(ValueError):
        modules["continuity"].summarize([left, right])


def test_short_and_tied_current():
    frame = segment(1, range(7), range(7))
    one = frame.iloc[:1]
    assert modules["basic_statistics"].summarize(one, [])["delta_v"]["unavailable"]
    assert modules["continuity"].summarize([one])[0]["intervals"] == 0
    conditions = modules["operating_conditions"].summarize
    assert conditions(one, ["current"])["group_reason"]
    frame.loc[6, "current"] = 2
    result = conditions(frame, ["current"])
    assert result["load_groups"]["active"]["count"] == 1
    assert result["load_groups"]["quiet"]["count"] == 5
    assert result["delta_correlation"]["current"] is None
    assert [group["count"] for group in result["current_level_groups"].values()] == [0, 6, 1]


def test_spectrum_and_alignment():
    scales = modules["sampling_scales"]
    times = np.arange(65)/2
    frame = segment(1, times, np.sin(2*np.pi*times/8))
    assert scales.spectrum(frame.voltage_v.to_numpy(), .5, 32)["0.125"] > .3
    assert scales.spectrum(np.ones(32), 4, 32)["unavailable"]
    assert scales.spectrum(np.ones(32), 1, 8)["unavailable"]
    frame.loc[0, "voltage_v"] = 100
    config = dict(minutes=[60], welch_hours=32)
    arguments = (config, ["current"], modules["resampling"].aggregate,
                 modules["operating_conditions"].summarize)
    result = scales.compare(frame, *arguments)["60"]
    json.dumps(result, allow_nan=False)
    assert result["source_peak_right_h"] == result["source_peak_h"] == 2
    assert result["peak_right_shift_h"] == result["peak_right_h"]-2
    assert result["source_range_v"] == 2 and result["source_rows"] == 64
    assert "unavailable" not in result["bands"]
    result = scales.compare(frame.drop([2,3]), *arguments)["60"]
    assert result["sparse"] and result["bands"]["unavailable"] and result["variance_ratio"] is None


def test_partial_coverage():
    reports = {name: [dict(segment=1, split="train", scales={"60": dict(variance_ratio=.5)})]
               for name in ("FC1", "FC2", "FC3")}
    compare = modules["comparability"].compare
    assert compare(reports, dict(minutes=[60]))["60"]["equal_mean"] == .5
    reports["FC3"].append(dict(segment=2, split="train", scales={"60": dict(unavailable="短段")}))
    result = compare(reports, dict(minutes=[60]))
    assert result["60"]["equal_mean"] is None
    assert modules["tables"].comparison(result).iloc[-1].coverage_ratio == .5
    reports["FC1"][0]["split"] = "validation"
    with pytest.raises(ValueError):
        compare(reports, dict(minutes=[60]))
