from copy import deepcopy
from pathlib import Path
from runpy import run_path

import pytest
import numpy as np
import pandas as pd

main = run_path(str(Path(__file__).parents[1]/"00_main.py"))
modules = main["load_modules"]()


@pytest.fixture(scope="module")
def complete_reports():
    return main["self_check"]()[0]


@pytest.mark.parametrize("case", ["instant", "coverage", "last_hour", "restart", "scale"])
def test_recomputed_digest_cannot_hide_damage(complete_reports, case):
    reports = deepcopy(complete_reports)
    report = reports["FC3"]
    item = report["recovery"][0]
    if case == "instant":
        item["instant_changes"] = item["instant_changes"].copy()
        item["instant_changes"]["voltage_v"] += 100
    elif case == "coverage":
        item["before_coverage"] = {"bad": True}
    elif case == "last_hour":
        item["last_hour_changes"] = None
    elif case == "restart":
        report["restart"][0]["marked_hours"].clear()
    else:
        scale = report["segments"][0]["scales"]["60"]
        scale.update(dict.fromkeys(scale), unavailable=True)
    checker = modules["output_check"]
    report["sha256"] = checker.digest(report)
    config, _, _ = modules["analysis_config"].load()
    with pytest.raises(ValueError):
        checker.verify(reports, config)


def test_short_restart_and_unavailable_scales(complete_reports):
    reports = deepcopy(complete_reports)
    config, datasets, _ = modules["analysis_config"].load()
    spec = datasets["FC3"]
    frames = []
    for number, start in [(1,0), (2,10)]:
        frame = pd.DataFrame(dict(time_h=[start,start+1,start+2], voltage_v=[1.,2.,3.],
                                  dataset_id="FC3", split="train", segment_id=number))
        frame[spec["channels"]] = 1.
        frames.append(frame)
    reference = modules["safe_views"].fit(pd.concat(frames))
    report = modules["report_data"].summarize(modules, frames, spec, config, reference)
    assert report["restart"][0]["marked_hours"] == [11,12]
    assert report["recovery"][-1]["last_hour_changes"] is None
    assert report["segments"][0]["scales"]["120"]["unavailable"]
    reports["FC3"] = report
    modules["output_check"].verify(reports, config)


def test_complete_pipeline():
    reports, table = main["self_check"]()
    config, _, _ = modules["analysis_config"].load()
    assert len(table)==21 and table.variance_ratio.notna().all()
    assert len(reports["FC3"]["recovery"])==5
    assert reports["FC3"]["carry"]["unavailable"]
    assert not reports["FC3"]["carry"]["windows"]
    assert reports["FC3"]["reset"]["windows"][-1]["origins"]==10
    assert reports["FC3"]["reset"]["windows"][-1]["first_origin_h"]==131
    assert reports["FC3"]["restart"][0]["marked_hours"]==list(range(81,108))
    assert reports["FC3"]["continuity"][1]["coordinate_gap_h"] == 8
    assert reports["FC3"]["recovery"][0]["downtime_h"] is None
    checker = modules["output_check"]
    for edit in (lambda report: report["reset"]["windows"].pop(),
                 lambda report: report["recovery"].clear(),
                 lambda report: report["reset"]["effects"].clear(),
                 lambda report: report["segments"][0]["statistics"].clear(),
                 lambda report: report["segments"][0]["scales"]["60"].clear(),
                 lambda report: report["segments"][0]["scales"]["60"].update(dict.fromkeys(report["segments"][0]["scales"]["60"])),
                 lambda report: report["recovery"][0].pop("instant_changes"),
                 lambda report: report["recovery"][0].update(downtime_h=0),
                 lambda report: report["reset"]["windows"][0].update(origins=999)):
        altered = deepcopy(reports)
        edit(altered["FC3"])
        altered["FC3"]["sha256"] = checker.digest(altered["FC3"])
        with pytest.raises(ValueError):
            checker.verify(altered, config)
    reports["FC1"]["segments"][0]["scales"]["60"]["variance_ratio"] = 0
    with pytest.raises(ValueError, match="内容已改变"):
        checker.verify(reports, config)


def test_no_overwrite(tmp_path):
    save = modules["artifact_store"].save
    save(tmp_path, "test.bin", b"original")
    with pytest.raises(FileExistsError):
        save(tmp_path, "test.bin", b"changed")
    assert (tmp_path/"test.bin").read_bytes()==b"original"


def test_approved_hourly_join():
    config, datasets, _ = modules["analysis_config"].load()
    spec = datasets["FC3"]
    frames = []
    for segment, start, value in [(1,0,1.),(2,73,5.)]:
        frame = pd.DataFrame(dict(time_h=range(start,start+73), voltage_v=value,
                                  dataset_id="FC3", split="train", segment_id=segment))
        frame[spec["channels"]] = 1.
        frames.append(frame)
    reference = modules["safe_views"].fit(pd.concat(frames))
    edge = ("FC3","train",1,2,72,73)
    report = modules["report_data"].summarize(modules, frames, spec, config, reference, reviewed_edges=[edge])
    assert report["carry"]["effects"][1]["start_gap_v"] == pytest.approx(4*(5/9-.2))
    assert report["reset"]["effects"][1]["start_gap_v"] == 0
    assert report["carry"]["windows"][-1]["origins"] == 11
    assert report["reset"]["windows"][-1]["origins"] == 10
    frames.append(frames[-1].assign(segment_id=3, time_h=range(146,219)))
    reference = modules["safe_views"].fit(pd.concat(frames))
    partial = modules["report_data"].summarize(modules, frames, spec, config, reference, reviewed_edges=[edge])
    assert partial["carry"]["unavailable"] and not partial["carry"]["windows"]
    assert len(partial["reset"]["effects"]) == 3 and len(partial["restart"]) == 2


def test_validation_uses_training_reference_and_excludes_initial_spike():
    config, datasets, limits = modules["analysis_config"].load()
    spec = datasets["FC2"]
    rng = np.random.default_rng(44)

    def build(split, start, spike):
        parts = main["synthetic_parts"]("FC2", spec, start, rng)
        parts[0].loc[0, "stack_voltage"] = spike
        evidence = modules["source_manifest"].synthetic("FC2", split, 1, parts)
        return modules["source_reader"].read(modules, "synthetic", limits, datasets, "FC2",
                                             split, 1, parts, start, start+73, 0.017, **evidence)

    train = build("train", 0, 3.)
    validation = build("validation", 100, 1000.)
    reference = modules["safe_views"].fit(train)
    report = modules["report_data"].summarize(modules, [validation], spec, config, reference)
    stats = report["segments"][0]["statistics"]
    assert stats["relative_pct"]["max"] == pytest.approx(100*(1000/3-1))
    assert report["reset"]["effects"][0]["signals"]["voltage_v"]["peak"] < 4
    assert report["reset"]["windows"][0]["first_origin_h"] == 151
    with pytest.raises(ValueError):
        modules["report_data"].summarize(modules, [train, validation], spec, config, reference)
