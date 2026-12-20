import json
from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


def segment(number, times, primary_value):
    return pd.DataFrame(dict(dataset_id="DSC", segment_id=number, split="train",
                             time_h=times, signal_value=primary_value, auxiliary=1))


def test_boundary_changes():
    left = segment(1, [0, PARAM_048, 1], [PARAM_040, 2, PARAM_017])
    right = segment(2, [PARAM_085, PARAM_086, PARAM_087, PARAM_088], [PARAM_037, PARAM_017, PARAM_023, PARAM_032])
    compare = modules["boundary_changes"].compare
    row, short = compare([left, right], [PARAM_007, PARAM_027], ["auxiliary"])
    assert row["instant_changes"]["signal_value"] == PARAM_018
    assert row["changes"]["signal_value"] == row["cumulative_changes"]["signal_value"] == PARAM_007
    assert row["last_hour_changes"]["signal_value"] == PARAM_027
    assert short["unavailable"] and short["last_hour_changes"] is None
    assert compare([left, right.drop(1)], [PARAM_007], [])[0]["unavailable"]
    sparse = segment(2, [2, PARAM_085, PARAM_023], [1,2,PARAM_007])
    assert compare([left, sparse], [1], [])[0]["unavailable"]
    for origin in (PARAM_060,PARAM_089):
        late = np.nextafter(origin+1, np.inf)
        edge = segment(2, [origin,origin+PARAM_048,late,origin+2], [0,1,PARAM_075,0])
        assert compare([left, edge], [1], [])[0]["cumulative_coverage"]["count"] == 1
    right["segment_id"] = PARAM_007
    with pytest.raises(ValueError):
        compare([left, right], [PARAM_007], [])
    with pytest.raises(ValueError):
        modules["continuity"].summarize([left, right])


def test_short_and_tied_auxiliary():
    frame = segment(1, range(PARAM_045), range(PARAM_045))
    one = frame.iloc[:1]
    assert modules["basic_statistics"].summarize(one, [])["delta_value"]["unavailable"]
    assert modules["continuity"].summarize([one])[0]["intervals"] == 0
    conditions = modules["auxiliary_stats"].summarize
    assert conditions(one, ["auxiliary"])["group_reason"]
    frame.loc[PARAM_027, "auxiliary"] = 2
    result = conditions(frame, ["auxiliary"])
    assert result["load_groups"]["active"]["count"] == 1
    assert result["load_groups"]["quiet"]["count"] == PARAM_023
    assert result["delta_correlation"]["auxiliary"] is None
    assert [group["count"] for group in result["auxiliary_level_groups"].values()] == [0, PARAM_027, 1]


def test_spectrum_and_alignment():
    scales = modules["sampling_scales"]
    times = np.arange(PARAM_090)/2
    frame = segment(1, times, np.sin(2*np.pi*times/PARAM_019))
    assert scales.spectrum(frame.signal_value.to_numpy(), PARAM_048, PARAM_031)["KEY_B"] > PARAM_091
    assert scales.spectrum(np.ones(PARAM_031), PARAM_017, PARAM_031)["unavailable"]
    assert scales.spectrum(np.ones(PARAM_031), 1, PARAM_019)["unavailable"]
    frame.loc[0, "signal_value"] = PARAM_040
    config = dict(minutes=[PARAM_000], welch_hours=PARAM_031)
    arguments = (config, ["auxiliary"], modules["resampling"].aggregate,
                 modules["auxiliary_stats"].summarize)
    result = scales.compare(frame, *arguments)["KEY_A"]
    json.dumps(result, allow_nan=False)
    assert result["source_peak_right_h"] == result["source_peak_h"] == 2
    assert result["peak_right_shift_h"] == result["peak_right_h"]-2
    assert result["source_range_value"] == 2 and result["source_rows"] == PARAM_036
    assert "unavailable" not in result["bands"]
    result = scales.compare(frame.drop([2,PARAM_007]), *arguments)["KEY_A"]
    assert result["sparse"] and result["bands"]["unavailable"] and result["variance_ratio"] is None


def test_partial_coverage():
    reports = {name: [dict(segment=1, split="train", scales={"KEY_A": dict(variance_ratio=PARAM_048)})]
               for name in ("DSA", "DSB", "DSC")}
    compare = modules["comparability"].compare
    assert compare(reports, dict(minutes=[PARAM_000]))["KEY_A"]["equal_mean"] == PARAM_048
    reports["DSC"].append(dict(segment=2, split="train", scales={"KEY_A": dict(unavailable="MSG_205_MSG_018_")}))
    result = compare(reports, dict(minutes=[PARAM_000]))
    assert result["KEY_A"]["equal_mean"] is None
    assert modules["tables"].comparison(result).iloc[-1].coverage_ratio == PARAM_048
    reports["DSA"][0]["split"] = "validation"
    with pytest.raises(ValueError):
        compare(reports, dict(minutes=[PARAM_000]))
