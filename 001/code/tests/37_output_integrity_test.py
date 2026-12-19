from pathlib import Path
from runpy import run_path

import pytest

main = run_path(str(Path(__file__).parents[1]/"00_main.py"))
modules = main["load_modules"]()


def test_complete_pipeline():
    reports, table = main["self_check"]()
    config, _, _ = modules["analysis_config"].load()
    assert len(table)==PARAM_050 and table.variance_ratio.notna().all()
    assert len(reports["DSC"]["transitions"])==PARAM_020
    assert reports["DSC"]["carry"]["windows"][-1]["origins"]==PARAM_051
    assert reports["DSC"]["reset"]["windows"][-1]["origins"]==PARAM_052
    assert reports["DSC"]["continuity"][1]["coordinate_gap_h"] == 1
    assert reports["DSC"]["transitions"][0]["downtime_h"] is None
    reports["DSA"]["reset"]["windows"].pop()
    with pytest.raises(ValueError):
        modules["output_check"].verify(reports, config)


def test_no_overwrite(tmp_path):
    save = modules["artifact_store"].save
    save(tmp_path, "test.bin", b"original")
    with pytest.raises(FileExistsError):
        save(tmp_path, "test.bin", b"changed")
    assert (tmp_path/"test.bin").read_bytes()==b"original"
