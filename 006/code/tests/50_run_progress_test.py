"""仅用合成数据验证进度、中断位置和恢复后的完整输出。"""
import os
from pathlib import Path
from runpy import run_path
from threading import Event

import pytest


CODE = Path(__file__).resolve().parents[1]
FIXTURES = run_path(str(CODE / "tests/48_a0_real_test.py"))
RUNNER = FIXTURES["RUNNER"]
PROGRESS = RUNNER._load_local("test33_49_progress", CODE / "49_run_progress.py")


def _outputs(directory):
    return {path.name: path.read_bytes() for path in directory.iterdir()}


def test_heartbeat_during_work_and_shutdown(tmp_path, monkeypatch, capsys):
    tracker = PROGRESS.RunProgress(tmp_path / "out", interval=0.02)
    emitted = Event()
    original = tracker.show

    def observe(stage=None, **options):
        original(stage, **options)
        if stage is None and tracker.stage == "多尺度分析":
            emitted.set()

    monkeypatch.setattr(tracker, "show", observe)
    with pytest.raises(KeyboardInterrupt):
        with tracker:
            tracker.show("多尺度分析")
            assert emitted.wait(3)
            raise KeyboardInterrupt
    assert not tracker.thread.is_alive()
    log = (tracker.root / "run.log").read_text(encoding="utf-8")
    assert "[心跳] 多尺度分析" in log and "预计剩余" in log and "KeyboardInterrupt" in log
    assert "100%" not in log
    assert capsys.readouterr().err == log


def test_resume_mid_fc3_skips_completed_segments_and_preserves_all_outputs(tmp_path, monkeypatch):
    source = FIXTURES["_make_synthetic_safe_copy"](tmp_path / "source", fc3_duration_h=49.75, fc3_dt_s=300)
    baseline = tmp_path / "baseline"
    target = tmp_path / "resumed"
    RUNNER.run_a0_real(source, baseline, allow_slice=True)
    compute = RUNNER.compare_scales_real
    calls = []

    def interrupt(frame, *args):
        identity = (frame.dataset_id.iloc[0], frame.split.iloc[0], int(frame.segment_id.iloc[0]))
        calls.append(identity)
        if identity == ("FC3", "train", 2) and calls.count(identity) == 1:
            raise KeyboardInterrupt
        return compute(frame, *args)

    monkeypatch.setattr(RUNNER, "compare_scales_real", interrupt)
    with pytest.raises(KeyboardInterrupt):
        RUNNER.run_a0_real(source, target, allow_slice=True)
    assert not target.exists()
    progress = tmp_path / "resumed_progress"
    assert (progress / "checkpoints/FC3_train_seg01.json").is_file()
    assert not (progress / "checkpoints/FC3_train_seg02.json").exists()
    split_at = len(calls)
    RUNNER.run_a0_real(source, target, allow_slice=True)
    assert calls[split_at:] == [("FC3", "train", 2), ("FC3", "validation", 15), ("FC3", "validation", 16)]
    assert len(_outputs(target)) == 7
    assert _outputs(baseline) == _outputs(target)
    log = (progress / "run.log").read_text(encoding="utf-8")
    assert "[恢复] FC1_train" in log and "[恢复] FC3_train 第 1/2 段" in log
    assert "100%" in log.splitlines()[-1]


def test_export_failure_can_resume_without_reanalysis(tmp_path, monkeypatch):
    source = FIXTURES["_make_full_22_synthetic"](tmp_path / "full")
    target = tmp_path / "out"
    target.mkdir()

    def fail_write(*args, **kwargs):
        raise OSError("模拟写入失败")

    with monkeypatch.context() as patch:
        patch.setattr(RUNNER.pd.DataFrame, "to_csv", fail_write)
        with pytest.raises(OSError, match="模拟写入失败"):
            RUNNER.run_a0_real(source, target)
    assert not list(target.iterdir())
    monkeypatch.setattr(RUNNER, "summarize_dataset_real", lambda *args, **kwargs: pytest.fail("重复计算"))
    result = RUNNER.run_a0_real(source, target)
    assert sorted(_outputs(target)) == sorted(result["files"])
    assert all(_outputs(target).values())
    with pytest.raises(FileExistsError):
        RUNNER.run_a0_real(source, target)


def test_updated_source_invalidates_only_resume_state(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    sample = source / "sample.csv"
    sample.write_text("first", encoding="utf-8")
    scope = {"file_count": 1, "total_raw_rows": 1,
             "datasets": {"FC1": {"train": {"segments": [1], "files": [sample.name]}}}}
    with PROGRESS.RunProgress(tmp_path / "out") as progress:
        progress.prepare(source, scope, {})
        progress.save("FC1_train", {"mean": 1})
        sample.write_text("second", encoding="utf-8")
        os.utime(sample, (1000000000, 1000000000))
        progress.prepare(source, scope, {})
        assert progress.restore("FC1_train", "FC1_train") is None
