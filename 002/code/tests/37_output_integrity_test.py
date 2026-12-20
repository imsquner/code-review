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
    report = reports["DSC"]
    item = report["boundary_changes"][0]
    if case == "instant":
        item["instant_changes"] = item["instant_changes"].copy()
        item["instant_changes"]["signal_value"] += PARAM_040
    elif case == "coverage":
        item["before_coverage"] = {"bad": True}
    elif case == "last_hour":
        item["last_hour_changes"] = None
    elif case == "restart":
        report["restart"][0]["marked_hours"].clear()
    else:
        scale = report["segments"][0]["scales"]["KEY_A"]
        scale.update(dict.fromkeys(scale), unavailable=True)
    checker = modules["output_check"]
    report["sha256"] = checker.digest(report)
    config, _, _ = modules["analysis_config"].load()
    with pytest.raises(ValueError):
        checker.verify(reports, config)


def test_short_restart_and_unavailable_scales(complete_reports):
    reports = deepcopy(complete_reports)
    config, datasets, _ = modules["analysis_config"].load()
    spec = datasets["DSC"]
    frames = []
    for number, start in [(1,0), (2,PARAM_006)]:
        frame = pd.DataFrame(dict(time_h=[start,start+1,start+2], signal_value=[PARAM_059,PARAM_060,PARAM_069],
                                  dataset_id="DSC", split="train", segment_id=number))
        frame[spec["channels"]] = PARAM_059
        frames.append(frame)
    reference = modules["safe_views"].fit(pd.concat(frames))
    report = modules["report_data"].summarize(modules, frames, spec, config, reference)
    assert report["restart"][0]["marked_hours"] == [PARAM_070,PARAM_028]
    assert report["boundary_changes"][-1]["last_hour_changes"] is None
    assert report["segments"][0]["scales"]["120"]["unavailable"]
    reports["DSC"] = report
    modules["output_check"].verify(reports, config)


def test_complete_pipeline():
    reports, table = main["self_check"]()
    config, _, _ = modules["analysis_config"].load()
    assert len(table)==PARAM_071 and table.variance_ratio.notna().all()
    assert len(reports["DSC"]["boundary_changes"])==PARAM_023
    assert reports["DSC"]["carry"]["unavailable"]
    assert not reports["DSC"]["carry"]["windows"]
    assert reports["DSC"]["reset"]["windows"][-1]["origins"]==PARAM_006
    assert reports["DSC"]["reset"]["windows"][-1]["first_origin_h"]==PARAM_072
    assert reports["DSC"]["restart"][0]["marked_hours"]==list(range(PARAM_073,PARAM_074))
    assert reports["DSC"]["continuity"][1]["coordinate_gap_h"] == PARAM_019
    assert reports["DSC"]["boundary_changes"][0]["downtime_h"] is None
    checker = modules["output_check"]
    for edit in (lambda report: report["reset"]["windows"].pop(),
                 lambda report: report["boundary_changes"].clear(),
                 lambda report: report["reset"]["effects"].clear(),
                 lambda report: report["segments"][0]["statistics"].clear(),
                 lambda report: report["segments"][0]["scales"]["KEY_A"].clear(),
                 lambda report: report["segments"][0]["scales"]["KEY_A"].update(dict.fromkeys(report["segments"][0]["scales"]["KEY_A"])),
                 lambda report: report["boundary_changes"][0].pop("instant_changes"),
                 lambda report: report["boundary_changes"][0].update(downtime_h=0),
                 lambda report: report["reset"]["windows"][0].update(origins=PARAM_075)):
        altered = deepcopy(reports)
        edit(altered["DSC"])
        altered["DSC"]["sha256"] = checker.digest(altered["DSC"])
        with pytest.raises(ValueError):
            checker.verify(altered, config)
    reports["DSA"]["segments"][0]["scales"]["KEY_A"]["variance_ratio"] = 0
    with pytest.raises(ValueError, match="MSG_099_MSG_240_MSG_243_MSG_126_MSG_089_"):
        checker.verify(reports, config)


def test_no_overwrite(tmp_path):
    save = modules["artifact_store"].save
    save(tmp_path, "test.bin", b"original")
    with pytest.raises(FileExistsError):
        save(tmp_path, "test.bin", b"changed")
    assert (tmp_path/"test.bin").read_bytes()==b"original"


def test_approved_hourly_join():
    config, datasets, _ = modules["analysis_config"].load()
    spec = datasets["DSC"]
    frames = []
    for segment, start, value in [(1,0,PARAM_059),(2,PARAM_009,PARAM_063)]:
        frame = pd.DataFrame(dict(time_h=range(start,start+PARAM_009), signal_value=value,
                                  dataset_id="DSC", split="train", segment_id=segment))
        frame[spec["channels"]] = PARAM_059
        frames.append(frame)
    reference = modules["safe_views"].fit(pd.concat(frames))
    edge = ("DSC","train",1,2,PARAM_001,PARAM_009)
    report = modules["report_data"].summarize(modules, frames, spec, config, reference, reviewed_edges=[edge])
    assert report["carry"]["effects"][1]["start_gap_value"] == pytest.approx(PARAM_017*(PARAM_023/PARAM_032-PARAM_057))
    assert report["reset"]["effects"][1]["start_gap_value"] == 0
    assert report["carry"]["windows"][-1]["origins"] == PARAM_070
    assert report["reset"]["windows"][-1]["origins"] == PARAM_006
    frames.append(frames[-1].assign(segment_id=PARAM_007, time_h=range(PARAM_076,PARAM_077)))
    reference = modules["safe_views"].fit(pd.concat(frames))
    partial = modules["report_data"].summarize(modules, frames, spec, config, reference, reviewed_edges=[edge])
    assert partial["carry"]["unavailable"] and not partial["carry"]["windows"]
    assert len(partial["reset"]["effects"]) == PARAM_007 and len(partial["restart"]) == 2


def test_validation_uses_training_reference_and_excludes_initial_spike():
    config, datasets, limits = modules["analysis_config"].load()
    spec = datasets["DSB"]
    rng = np.random.default_rng(PARAM_078)

    def build(split, start, spike):
        parts = main["synthetic_parts"]("DSB", spec, start, rng)
        parts[0].loc[0, "raw_group_value"] = spike
        evidence = modules["source_manifest"].synthetic("DSB", split, 1, parts)
        return modules["source_reader"].read(modules, "synthetic", limits, datasets, "DSB",
                                             split, 1, parts, start, start+PARAM_009, PARAM_010, **evidence)

    train = build("train", 0, PARAM_069)
    validation = build("validation", PARAM_040, PARAM_079)
    reference = modules["safe_views"].fit(train)
    report = modules["report_data"].summarize(modules, [validation], spec, config, reference)
    stats = report["segments"][0]["statistics"]
    assert stats["relative_pct"]["max"] == pytest.approx(PARAM_040*(PARAM_080/PARAM_007-1))
    assert report["reset"]["effects"][0]["signals"]["signal_value"]["peak"] < PARAM_017
    assert report["reset"]["windows"][0]["first_origin_h"] == PARAM_081
    with pytest.raises(ValueError):
        modules["report_data"].summarize(modules, [train, validation], spec, config, reference)
