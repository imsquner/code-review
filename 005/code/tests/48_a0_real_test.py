"""test33 A0 轻量化真实入口与适配逻辑聚焦单元测试（全合成 fixture）。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

CODE_DIR = Path(__file__).resolve().parents[1]


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


LOADER = _load_mod("t48_loader", CODE_DIR / "46_a0_real_loader.py")
RUNNER = _load_mod("t48_runner", CODE_DIR / "47_run_a0_real.py")


def _write_csv(path: Path, df: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n")


def _make_ieee_df(times, source_id: str, split: str, *, trailing_empty: bool = False, v_offset: float = 0.0) -> pd.DataFrame:
    n = len(times)
    t = np.asarray(times, dtype=float)
    data = {
        "Time (h)": t,
        "Utot (V)": 3.2 - 0.001 * t + v_offset + 0.002 * np.sin(t),
        "I (A)": 70.0 + (np.arange(n) % 5) * 0.1,
        "DoutH2 (l/mn)": np.full(n, 2.1),
        "PoutAIR (mbara)": np.full(n, 1265.0),
        "TinWAT (°C)": np.full(n, 55.0),
    }
    if trailing_empty:
        data[""] = np.full(n, "")
    data.update({
        "source_file": [source_id] * n,
        "source_row": np.arange(n, dtype=int),
        "raw_time": t,
        "segment_id": [1] * n,
        "split": [split] * n,
    })
    return pd.DataFrame(data)


def _make_fc3_df(n_rows: int, dt_s: float, seg_id: int, split: str, *, jitter: bool = False, v_offset: float = 0.0) -> pd.DataFrame:
    sec = np.arange(n_rows, dtype=float) * dt_s + 1.76
    if jitter:
        rng = np.random.default_rng(100 + seg_id)
        sec = sec + rng.uniform(-0.02, 0.02, size=n_rows)
        sec[0] = 1.76
        sec = np.maximum.accumulate(sec)
        # 确保严格递增
        for i in range(1, n_rows):
            if sec[i] <= sec[i - 1]:
                sec[i] = sec[i - 1] + 0.1
    return pd.DataFrame({
        "time": sec,
        "voltage": 0.72 - 1e-6 * sec + v_offset + 0.003 * np.sin(sec / 3600.0),
        "current": 10.0 + (np.arange(n_rows) % 30) * 0.5,
        "total_anode_stack_flow": np.full(n_rows, 1.2),
        "pressure_cathode_outlet": np.full(n_rows, 50.0),
        "temp_anode_endplate": np.full(n_rows, 65.0),
        "source_file": [f"FC3_seg{seg_id:02d}"] * n_rows,
        "source_row": np.arange(n_rows, dtype=int),
        "raw_time": sec,
        "segment_id": [seg_id] * n_rows,
        "split": [split] * n_rows,
    })


def _make_synthetic_safe_copy(
    root: Path,
    *,
    val_v_offset: float = 0.0,
    fc3_duration_h: float = 49.82,
    fc3_dt_s: float = 60.0,
    fc3_jitter: bool = True,
    verify_verdict: str = "PASS",
    locked_bytes: int = 0,
    include_bad_split: bool = False,
    fc3_val_segs: tuple[int, ...] = (15, 16),
) -> Path:
    data_dir = root / "data"
    files = []

    def add_file(rel: str, df: pd.DataFrame, ds: str, split: str, seg: int, sid: str):
        _write_csv(root / rel, df)
        files.append({
            "output_file": rel,
            "dataset": ds,
            "split": "test" if (include_bad_split and sid == "FC1_raw_part2") else split,
            "segment_id": seg,
            "source_id": sid,
            "row_count": int(len(df)),
        })

    # FC1: part1 (735..775h) + part2 train (775..814.75h, seam overlap at 775.0 + internal exact & diff dups) + part2 val (815.25..855h)
    fc1_t1 = 735.0 + np.arange(0, 40 * 4 + 1) * 0.25
    fc1_p1 = _make_ieee_df(fc1_t1, "FC1_raw_part1", "train")
    fc1_t2_tr = 735.0 + np.arange(40 * 4, 80 * 4) * 0.25
    fc1_p2_tr = _make_ieee_df(fc1_t2_tr, "FC1_raw_part2", "train")
    # 保证接缝 t=775.0 完全同值
    for col in ("Utot (V)", "I (A)", "DoutH2 (l/mn)", "PoutAIR (mbara)", "TinWAT (°C)"):
        fc1_p2_tr.loc[0, col] = fc1_p1.loc[len(fc1_p1) - 1, col]
    # 内部插入 1 行精确重复（复制行 9）与 1 行微差重复（复制行 24 并改电压）
    exact_row = fc1_p2_tr.iloc[[9]].copy()
    diff_row = fc1_p2_tr.iloc[[24]].copy()
    fc1_diff_v = float(diff_row["Utot (V)"].iloc[0])
    diff_row["Utot (V)"] = fc1_diff_v + 0.004
    fc1_p2_tr = pd.concat(
        [fc1_p2_tr.iloc[:10], exact_row, fc1_p2_tr.iloc[10:25], diff_row, fc1_p2_tr.iloc[25:]],
        ignore_index=True,
    )
    fc1_p2_tr["source_row"] = np.arange(len(fc1_p2_tr), dtype=int)
    fc1_t2_va = 735.0 + np.arange(80 * 4 + 1, 120 * 4 + 1) * 0.25
    fc1_p2_va = _make_ieee_df(fc1_t2_va, "FC1_raw_part2", "validation", v_offset=val_v_offset)
    add_file("data/FC1_train_seg01_part1.csv", fc1_p1, "FC1", "train", 1, "FC1_raw_part1")
    add_file("data/FC1_train_seg01_part2.csv", fc1_p2_tr, "FC1", "train", 1, "FC1_raw_part2")
    add_file("data/FC1_val_seg01_part2.csv", fc1_p2_va, "FC1", "validation", 1, "FC1_raw_part2")

    # FC2: part1 (trailing empty col, 642..682h) + part2 train (682..721.75h) + part2 val (722.25..762h)
    fc2_t1 = 642.0 + np.arange(0, 40 * 4 + 1) * 0.25
    fc2_p1 = _make_ieee_df(fc2_t1, "FC2_raw_part1", "train", trailing_empty=True)
    fc2_t2_tr = 642.0 + np.arange(40 * 4, 80 * 4) * 0.25
    fc2_t2_tr = np.insert(fc2_t2_tr, 5, fc2_t2_tr[4])
    fc2_p2_tr = _make_ieee_df(fc2_t2_tr, "FC2_raw_part2", "train")
    fc2_t2_va = 642.0 + np.arange(80 * 4 + 1, 120 * 4 + 1) * 0.25
    fc2_p2_va = _make_ieee_df(fc2_t2_va, "FC2_raw_part2", "validation", v_offset=val_v_offset)
    add_file("data/FC2_train_seg01_part1.csv", fc2_p1, "FC2", "train", 1, "FC2_raw_part1")
    add_file("data/FC2_train_seg01_part2.csv", fc2_p2_tr, "FC2", "train", 1, "FC2_raw_part2")
    add_file("data/FC2_val_seg01_part2.csv", fc2_p2_va, "FC2", "validation", 1, "FC2_raw_part2")

    # FC3: 2 train segments (1, 2) + val segments (15, 16) each ~49.82h
    n_fc3 = int(round(fc3_duration_h * 3600.0 / fc3_dt_s)) + 1
    for seg in (1, 2):
        add_file(f"data/FC3_train_seg{seg:02d}.csv", _make_fc3_df(n_fc3, fc3_dt_s, seg, "train", jitter=fc3_jitter), "FC3", "train", seg, f"FC3_seg{seg:02d}")
    for seg in fc3_val_segs:
        add_file(f"data/FC3_val_seg{seg:02d}.csv", _make_fc3_df(n_fc3, fc3_dt_s, seg, "validation", jitter=fc3_jitter, v_offset=val_v_offset), "FC3", "validation", seg, f"FC3_seg{seg:02d}")

    (root / "manifest.json").write_text(json.dumps({"stage": "3B", "files": files}, indent=2), encoding="utf-8")
    details = [
        {"output_file": e["output_file"], "row_count": e["row_count"], "byte_exact_match": True}
        for e in files
    ]
    (root / "verify_report.json").write_text(
        json.dumps({"verdict": verify_verdict, "locked_zone_bytes_in_copies": locked_bytes, "details": details}),
        encoding="utf-8",
    )
    return root


def test_loader_mapping_cleaning_and_guards(tmp_path):
    copy_dir = _make_synthetic_safe_copy(tmp_path / "ok")
    loaded = LOADER.load_safe_dev_datasets(copy_dir, allow_slice=True)
    fc1_log = loaded["cleaning_log"]["FC1"]["train"][0]
    assert fc1_log["duplicate_groups"] == 3  # 1 seam + 1 exact + 1 diff
    assert fc1_log["seam_overlaps"] == 1
    assert fc1_log["mean_aggregated"] == 1
    assert fc1_log["exact_duplicates"] == 2
    assert fc1_log["rows_removed"] == 3
    assert fc1_log["regime_conflicts"] == 0
    assert fc1_log["negative_voltage_events"]["count"] == 0
    assert "rate_v_per_h" in fc1_log["rate_note"]

    # 验证 dt=0 均值聚合实际电压值 == (v1 + v2) / 2
    diff_ev = [ev for ev in fc1_log["events"] if ev["action"] == "mean_aggregate_same_timestamp"]
    assert len(diff_ev) == 1
    diff_t = diff_ev[0]["time_h"]
    v1 = diff_ev[0]["raw_rows_verbatim"][0]["voltage_v"]
    v2 = diff_ev[0]["raw_rows_verbatim"][1]["voltage_v"]
    fc1_clean = loaded["train"]["FC1"][0]
    agg_v = float(fc1_clean.loc[fc1_clean["time_h"] == diff_t, "voltage_v"].iloc[0])
    assert np.isclose(agg_v, (v1 + v2) / 2.0, rtol=0.0, atol=1e-12)

    # 验证 70 A <-> 0.025 A 工况冲突：采用 keep_last_on_regime_conflict（不造假中间态），记录全部 5 通道
    value_cols = ["voltage_v", *LOADER.DATASET_SPECS["FC1"]["channels"]]
    switch_df = pd.DataFrame({
        "time_h": [0.0, 1.0, 1.0, 2.0],
        "voltage_v": [3.20, 3.10, -0.05, 3.18],
        "current": [70.0, 70.0, 0.025, 70.0],
        "hydrogen_outlet_flow": [2.1, 2.1, 0.5, 2.1],
        "air_outlet_pressure": [1265.0, 1265.0, 1010.0, 1265.0],
        "coolant_inlet_temp": [55.0, 55.0, 48.0, 55.0],
        "dataset_id": ["FC1"] * 4,
        "split": ["train"] * 4,
        "segment_id": [1] * 4,
        "source_file": ["s1"] * 4,
        "source_row": [0, 1, 2, 3],
        "raw_time": [0.0, 1.0, 1.0, 2.0],
    })
    sw_clean, sw_log = LOADER.clean_monotonic_segment(switch_df, value_cols, voltage_kind="stack")
    assert sw_log["regime_conflicts"] == 1
    assert sw_log["mean_aggregated"] == 0
    sw_ev = sw_log["events"][0]
    assert sw_ev["regime_conflict"] is True
    assert sw_ev["action"] == "keep_last_on_regime_conflict"
    assert len(sw_ev["raw_rows_verbatim"]) == 2
    assert set(value_cols).issubset(sw_ev["raw_rows_verbatim"][0].keys())
    assert sw_ev["raw_rows_verbatim"][0]["current"] == 70.0
    assert sw_ev["raw_rows_verbatim"][1]["current"] == 0.025
    assert sw_ev["raw_rows_verbatim"][1]["voltage_v"] == -0.05
    assert sw_ev["resolved_values"]["voltage_v"] == -0.05
    assert sw_ev["resolved_values"]["current"] == 0.025
    # 末条实测值保留（不造出 1.525 V / 35.0125 A），且溯源指向第 2 行
    assert float(sw_clean.loc[sw_clean["time_h"] == 1.0, "voltage_v"].iloc[0]) == -0.05
    assert float(sw_clean.loc[sw_clean["time_h"] == 1.0, "current"].iloc[0]) == 0.025
    assert int(sw_clean.loc[sw_clean["time_h"] == 1.0, "source_row"].iloc[0]) == 2
    assert sw_log["negative_voltage_events"]["count"] == 1
    assert sw_log["negative_voltage_events"]["raw_count"] == 1
    assert sw_log["negative_voltage_events"]["modified_by_dedup_count"] == 0
    assert sw_log["negative_voltage_events"]["note"] == "成因未定，原值保留不删不截零"

    # 反向顺序：负电压行在前、满载行在后 -> 负电压随 keep_last 被折叠，报告须诚实区分 raw_count=1 / count=0
    rev_df = switch_df.copy()
    rev_df.loc[1, ["voltage_v", "current"]] = [-0.05, 0.025]
    rev_df.loc[2, ["voltage_v", "current"]] = [3.10, 70.0]
    rev_clean, rev_log = LOADER.clean_monotonic_segment(rev_df, value_cols, voltage_kind="stack")
    assert float(rev_clean.loc[rev_clean["time_h"] == 1.0, "voltage_v"].iloc[0]) == 3.10
    assert rev_log["negative_voltage_events"]["raw_count"] == 1
    assert rev_log["negative_voltage_events"]["count"] == 0
    assert rev_log["negative_voltage_events"]["modified_by_dedup_count"] == 1
    assert "原值保留不删不截零" not in rev_log["negative_voltage_events"]["note"]

    # 电压冲突阈值按 stack (0.1 V) / cell (0.03 V) 区分
    v05_df = pd.DataFrame({
        "time_h": [0.0, 1.0, 1.0, 2.0],
        "voltage_v": [0.72, 0.72, 0.67, 0.71],
        "current": [10.0, 10.0, 10.0, 10.0],
        "hydrogen_outlet_flow": [1.2] * 4,
        "air_outlet_pressure": [50.0] * 4,
        "coolant_inlet_temp": [65.0] * 4,
        "dataset_id": ["FC3"] * 4,
        "split": ["train"] * 4,
        "segment_id": [1] * 4,
        "source_file": ["s"] * 4,
        "source_row": [0, 1, 2, 3],
        "raw_time": [0.0, 1.0, 1.0, 2.0],
    })
    _, stack_log = LOADER.clean_monotonic_segment(v05_df, value_cols, voltage_kind="stack")
    _, cell_log = LOADER.clean_monotonic_segment(v05_df, value_cols, voltage_kind="cell")
    assert stack_log["regime_conflicts"] == 0
    assert cell_log["regime_conflicts"] == 1

    # 纯负电压行（无重复时间戳）也必须被记录且原值不删不截零
    neg_only = pd.DataFrame({
        "time_h": [0.0, 1.0, 2.0],
        "voltage_v": [3.2, -0.12, 3.1],
        "current": [70.0, 0.0, 70.0],
        "hydrogen_outlet_flow": [2.1, 2.1, 2.1],
        "air_outlet_pressure": [1265.0, 1265.0, 1265.0],
        "coolant_inlet_temp": [55.0, 55.0, 55.0],
        "dataset_id": ["FC1"] * 3,
        "split": ["train"] * 3,
        "segment_id": [1] * 3,
        "source_file": ["s_neg"] * 3,
        "source_row": [0, 1, 2],
        "raw_time": [0.0, 1.0, 2.0],
    })
    neg_clean, neg_log = LOADER.clean_monotonic_segment(neg_only, value_cols)
    assert len(neg_clean) == 3
    assert float(neg_clean.loc[1, "voltage_v"]) == -0.12
    assert neg_log["negative_voltage_events"]["count"] == 1
    assert neg_log["negative_voltage_events"]["preview"][0]["source_row"] == 1
    for ds in ("FC1", "FC2", "FC3"):
        for split in ("train", "validation"):
            for frame in loaded[split][ds]:
                assert "" not in frame.columns
                assert np.all(np.diff(frame["time_h"].to_numpy()) > 0)

    # 拒收未过验证 / 非法划分 / FC3 段 17
    bad_v = _make_synthetic_safe_copy(tmp_path / "bad_v", verify_verdict="FAIL")
    with pytest.raises(PermissionError):
        LOADER.load_safe_dev_datasets(bad_v, allow_slice=True)

    bad_b = _make_synthetic_safe_copy(tmp_path / "bad_b", locked_bytes=1)
    with pytest.raises(PermissionError):
        LOADER.load_safe_dev_datasets(bad_b, allow_slice=True)

    bad_s = _make_synthetic_safe_copy(tmp_path / "bad_s", include_bad_split=True)
    with pytest.raises(PermissionError):
        LOADER.load_safe_dev_datasets(bad_s, allow_slice=True)

    bad_fc3 = _make_synthetic_safe_copy(tmp_path / "bad_fc3", fc3_val_segs=(15, 17))
    with pytest.raises(PermissionError):
        LOADER.load_safe_dev_datasets(bad_fc3, allow_slice=True)

    # 拒收 dt < 0 与 NaN
    df = _make_ieee_df([0.0, 0.5, 0.25, 1.0], "x", "train").rename(
        columns={"Time (h)": "time_h", "Utot (V)": "voltage_v", "I (A)": "current",
                 "DoutH2 (l/mn)": "hydrogen_outlet_flow", "PoutAIR (mbara)": "air_outlet_pressure",
                 "TinWAT (°C)": "coolant_inlet_temp"}
    )
    df["dataset_id"] = "FC1"
    with pytest.raises(ValueError, match="时间倒序"):
        LOADER.clean_monotonic_segment(df, ["voltage_v", *LOADER.DATASET_SPECS["FC1"]["channels"]])

    nan_dir = tmp_path / "nan_csv"
    _make_synthetic_safe_copy(nan_dir)
    p = nan_dir / "data/FC1_train_seg01_part1.csv"
    bad_df = pd.read_csv(p)
    bad_df.loc[2, "Utot (V)"] = np.nan
    bad_df.to_csv(p, index=False, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="非有限值"):
        LOADER.load_safe_dev_datasets(nan_dir, allow_slice=True)


def test_scale_spectrum_jitter_and_sparse_guard():
    modules = RUNNER.load_core_modules()
    config = RUNNER.load_analysis_config()
    channels = LOADER.DATASET_SPECS["FC3"]["channels"]
    # 72 h @ ~1 min with jitter -> not sparse at 60 min, raw non-uniform
    df = _make_fc3_df(72 * 60 + 1, 60.0, 1, "train", jitter=True)
    df = df.rename(columns={"time": "raw_time_s", "voltage": "voltage_v"})
    df["time_h"] = (df["raw_time_s"] - df["raw_time_s"].iloc[0]) / 3600.0
    df["source_end_h"] = df["time_h"]
    df["dataset_id"] = "FC3"

    cond_fn = lambda f, ch: RUNNER.conditions_real(f, ch, modules["operating_conditions"].summarize)
    res = RUNNER.compare_scales_real(
        df, config, channels, modules["resampling"].aggregate, modules["sampling_scales"].spectrum, cond_fn
    )
    assert res["60"]["source_bands"] == {"unavailable": "非等间隔"}
    assert "unavailable" not in res["60"]["bands"]
    assert res["60"]["variance_ratio"] is not None

    # 人造稀疏采样（interval > 60 min）-> 仍须置空 bands 与 variance_ratio
    sparse_df = df.copy()
    sparse_df = sparse_df.drop(index=range(100, 170)).reset_index(drop=True)
    res_sparse = RUNNER.compare_scales_real(
        sparse_df, config, channels, modules["resampling"].aggregate, modules["sampling_scales"].spectrum, cond_fn
    )
    assert res_sparse["60"]["sparse"] is True
    assert res_sparse["60"]["bands"] == {"unavailable": "稀疏采样"}
    assert res_sparse["60"]["variance_ratio"] is None


def test_conditions_real_caps_top20():
    modules = RUNNER.load_core_modules()
    channels = LOADER.DATASET_SPECS["FC1"]["channels"]
    levels = np.round(np.linspace(69.0, 72.4, 35), 4)
    counts = np.arange(3, 38)  # 3..37 频次严格唯一
    currents = np.repeat(levels, counts)
    n = len(currents)
    df = pd.DataFrame({
        "voltage_v": 3.2 - 1e-4 * np.arange(n),
        "current": currents,
        "hydrogen_outlet_flow": np.full(n, 2.1),
        "air_outlet_pressure": np.full(n, 1265.0),
        "coolant_inlet_temp": np.full(n, 55.0),
    })
    out = RUNNER.conditions_real(df, channels, modules["operating_conditions"].summarize, top_k=20)
    assert out["repeated_current_total_unique"] == 35
    assert len(out["repeated_current"]) == 20
    assert out["repeated_rows"] == int(counts.sum())
    expected_keys = [str(float(v)) for v in levels[::-1][:20]]
    assert list(out["repeated_current"].keys()) == expected_keys
    assert [v["count"] for v in out["repeated_current"].values()] == counts[::-1][:20].tolist()


def test_fc3_49h_dual_mode_and_anti_leakage(tmp_path):
    copy_a = _make_synthetic_safe_copy(tmp_path / "a", val_v_offset=0.0, fc3_duration_h=49.82)
    copy_b = _make_synthetic_safe_copy(tmp_path / "b", val_v_offset=0.5, fc3_duration_h=49.82)

    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    res = RUNNER.run_a0_real(copy_a, out_a, allow_slice=True)
    RUNNER.run_a0_real(copy_b, out_b, allow_slice=True)

    for fname in res["files"]:
        assert (out_a / fname).is_file()
        assert (out_a / fname).stat().st_size > 0

    rep_a = json.loads((out_a / "a0_real_report.json").read_text(encoding="utf-8"))
    rep_b = json.loads((out_b / "a0_real_report.json").read_text(encoding="utf-8"))

    # 严格反泄漏：扰动 validation 电压，train 报表必须逐字一致
    assert rep_a["train"] == rep_b["train"]

    # 验证 validation standardized 按 train mean/std 偏移 +0.5/std（证明未在 validation 重新 fit）
    tr_v_frames = LOADER.load_safe_dev_datasets(copy_a, allow_slice=True)["train"]["FC1"]
    tr_v = np.concatenate([f["voltage_v"].to_numpy(dtype=np.float64) for f in tr_v_frames])
    tr_std = float(tr_v.std(ddof=0))
    va_std_mean_a = rep_a["validation"]["FC1"]["segments"][0]["statistics"]["standardized"]["mean"]
    va_std_mean_b = rep_b["validation"]["FC1"]["segments"][0]["statistics"]["standardized"]["mean"]
    assert np.isclose(va_std_mean_b - va_std_mean_a, 0.5 / tr_std, rtol=1e-12, atol=1e-12)

    # 验证 FC3 每段 49.82h -> 49 完整小时：warmup=27 后 S3 origins==0，不含预热为 23/20/14
    fc3_tr = rep_a["train"]["FC3"]
    seg1_wins = {w["horizon"]: w for w in fc3_tr["reset"]["windows"] if w["segment"] == 1}
    assert seg1_wins[3]["full_hours"] == 49
    assert seg1_wins[3]["origins"] == 0
    assert seg1_wins[3]["origins_no_warmup"] == 23
    assert seg1_wins[6]["origins_no_warmup"] == 20
    assert seg1_wins[12]["origins_no_warmup"] == 14

    # 验证 FC3 validation 第 15 段显式包含 27 个 restart marked_hours
    fc3_va_restart = {r["segment"]: r for r in rep_a["validation"]["FC3"]["restart"]}
    assert 15 in fc3_va_restart
    assert len(fc3_va_restart[15]["marked_hours"]) == 27
    assert 16 in fc3_va_restart
    assert len(fc3_va_restart[16]["marked_hours"]) == 27

    cum = fc3_tr["cumulative_carry_diagnostic"]
    assert cum["coordinate_type"] == "full_hour_bin_index_diagnostic_not_wall_clock"
    assert cum["downtime_h"] is None
    assert cum["missing_segments_break_carry"] is True
    assert cum["discontinuity_breaks"] == []
    assert cum["total_full_hours"] == 98
    c_wins = {w["horizon"]: w for w in cum["windows"]}
    assert c_wins[3]["origins"] == 98 - 27 - 24 - 3 + 1
    assert c_wins[3]["within_segment_origins"] == 23
    assert c_wins[3]["seam_crossing_origins"] == 22
    assert c_wins[3]["within_segment_origins"] + c_wins[3]["seam_crossing_origins"] == c_wins[3]["origins"]
    # S2 续态下段内 23 个起点对应 ceil(23/3)=8 个非重叠块；严格 S3 逐段重置为 0
    assert c_wins[3]["within_segment_nonoverlap"] == 8
    assert c_wins[3]["s3_reset_single_segment_nonoverlap"] == 0
    assert c_wins[3]["nonoverlap_basis"] == "cumulative_block_nonoverlap_not_pure_single_segment"
    assert cum["cum_hour_range"] == [1, 98]
    assert cum["block_hour_lengths"] == [98]

    # 验证 A0诊断摘要.md 包含 §1b、§1c、§1d、审阅切片标识、train+validation 对比表与动态步长
    md_text = (out_a / "A0诊断摘要.md").read_text(encoding="utf-8")
    assert "审阅切片验收产物 · 非完整 22 份正式结果" in md_text
    assert "## 1b. 同刻 (dt=0) 工况冲突处置" in md_text
    assert "## 1c. 负电压观测记录" in md_text
    assert "## 1d. 突发高频采样与首行参考基准" in md_text
    assert "## 3. 跨数据集无量纲方差比（train / validation · 双边时间加权主口径）" in md_text
    assert "### 60 min 三口径方差比与斜率对照（train" in md_text
    assert "### 60 min 三口径方差比与斜率对照（validation" in md_text
    assert "### validation" in md_text
    dt_fc1 = rep_a["metadata"]["observed_median_dt_s"]["FC1"]
    assert f"FC1={dt_fc1:.3f} s" in md_text

    # 验证 metadata 区分切片观测步长与正式原生步长，并包含首行参考基准与双边时间加权说明
    assert rep_a["metadata"]["input_scope"]["mode"] == "review_slice"
    assert rep_a["metadata"]["native_median_dt_s"] is None
    assert rep_a["metadata"]["validation_native_median_dt_s"] is None
    assert set(rep_a["metadata"]["observed_median_dt_s"].keys()) == {"FC1", "FC2", "FC3"}
    assert set(rep_a["metadata"]["validation_observed_median_dt_s"].keys()) == {"FC1", "FC2", "FC3"}
    assert rep_a["metadata"]["variance_ratio_basis"] == "time_weighted_dual_dt"
    assert "双边时间加权" in rep_a["metadata"]["variance_ratio_note"]
    assert set(rep_a["metadata"]["train_reference_first_row"].keys()) == {"FC1", "FC2", "FC3"}

    # 验证 seam_coordinate_gaps_h 记录真实 ~1.8222 h 间隔（非 1.0 h）
    assert len(cum["seam_coordinate_gaps_h"]) == 1
    seam_gap = cum["seam_coordinate_gaps_h"][0]
    assert seam_gap["left_segment"] == 1 and seam_gap["right_segment"] == 2
    expected_gap = (LOADER.FC3_NOMINAL_SEGMENT_HOURS + 1.0) - 49.0
    assert np.isclose(seam_gap["gap_h"], expected_gap, atol=1e-9)
    assert np.isclose(seam_gap["gap_h"], 1.8222222222, atol=1e-6)
    assert not np.isclose(seam_gap["gap_h"], 1.0, atol=1e-3)


def test_read_part_csv_round_trip_precision(tmp_path):
    csv_path = tmp_path / "rt.csv"
    boundary_t = 1.0010000000000001
    text = (
        "Time (h),Utot (V),I (A),DoutH2 (l/mn),PoutAIR (mbara),TinWAT (°C),"
        "source_file,source_row,raw_time,segment_id,split\n"
        "0.0,3.2,70.0,2.1,1265.0,55.0,s,0,0.0,1,train\n"
        f"{repr(boundary_t)},3.19,70.0,2.1,1265.0,55.0,s,1,{repr(boundary_t)},1,train\n"
    )
    csv_path.write_text(text, encoding="utf-8-sig")
    df = LOADER._read_part_csv(csv_path, "FC1", 1, "train")
    assert df["time_h"].iloc[1] == boundary_t
    assert df["time_h"].iloc[1] > 1.001


def test_sparse_gap_crossing_last_full_bin_boundary():
    modules = RUNNER.load_core_modules()
    config = RUNNER.load_analysis_config()
    channels = LOADER.DATASET_SPECS["FC1"]["channels"]
    # 32 full 1h bins, last obs inside bin 32 at 31.01 h, next obs at 32.70 h (gap = 1.69 h > 1.0 h)
    t_inner = np.arange(0.0, 31.0, 0.5)
    times = np.concatenate([t_inner, [31.01, 32.70]])
    n = len(times)
    df = pd.DataFrame({
        "time_h": times,
        "source_end_h": times,
        "voltage_v": 3.2 - 0.001 * times,
        "current": np.full(n, 70.0),
        "hydrogen_outlet_flow": np.full(n, 2.1),
        "air_outlet_pressure": np.full(n, 1265.0),
        "coolant_inlet_temp": np.full(n, 55.0),
        "dataset_id": ["FC1"] * n,
        "split": ["train"] * n,
        "segment_id": [1] * n,
    })
    cond_fn = lambda f, ch: RUNNER.conditions_real(f, ch, modules["operating_conditions"].summarize)
    res = RUNNER.compare_scales_real(
        df, config, channels, modules["resampling"].aggregate, modules["sampling_scales"].spectrum, cond_fn
    )
    assert res["60"]["full_bins"] == 32
    assert res["60"]["sparse"] is True
    assert res["60"]["bands"] == {"unavailable": "稀疏采样"}
    assert res["60"]["variance_ratio"] is None


def test_missing_middle_segment_breaks_carry_continuity():
    config = RUNNER.load_analysis_config()
    # 段 1 与段 3（缺失段 2），各 49 小时
    h1 = pd.DataFrame({
        "time_h": np.arange(1, 50, dtype=float),
        "voltage_v": 0.72 - 1e-4 * np.arange(49),
        "segment_id": [1] * 49,
    })
    h3 = pd.DataFrame({
        "time_h": np.arange(101, 150, dtype=float),
        "voltage_v": 0.70 - 1e-4 * np.arange(49),
        "segment_id": [3] * 49,
    })
    cum = RUNNER._cumulative_carry_diagnostic([h1, h3], config)
    assert cum["missing_segments_break_carry"] is True
    assert cum["discontinuity_breaks"] == [[1, 3]]
    assert cum["seam_coordinate_gaps_h"] == []
    assert cum["restart_transient"] == []
    assert len(cum["blocks"]) == 2
    for w in cum["windows"]:
        assert w["seam_crossing_origins"] == 0
        assert w["origins"] == 0
        assert w["within_segment_nonoverlap"] == 0


def test_recovery_explicit_baselines_distinguish_instant_vs_window():
    modules = RUNNER.load_core_modules()
    config = RUNNER.load_analysis_config()
    spec = LOADER.DATASET_SPECS["FC3"]
    channels = spec["channels"]

    # seg1 最后 1h (1.0..2.0): 观测值递增，使得 left[-1]=0.80 != last-1h mean=0.725
    t1 = np.array([0.0, 0.5, 1.0, 1.25, 1.5, 1.75, 2.0])
    v1 = np.array([0.70, 0.70, 0.70, 0.70, 0.70, 0.70, 0.80])
    t2 = np.array([3.0, 3.5, 4.0, 4.5, 5.0])
    v2 = np.array([0.75, 0.75, 0.75, 0.75, 0.75])

    def mk(t, v, seg):
        n = len(t)
        return pd.DataFrame({
            "time_h": t,
            "source_end_h": t,
            "voltage_v": v,
            "current": np.full(n, 10.0),
            "total_anode_stack_flow": np.full(n, 1.2),
            "pressure_cathode_outlet": np.full(n, 50.0),
            "temp_anode_endplate": np.full(n, 65.0),
            "dataset_id": ["FC3"] * n,
            "split": ["train"] * n,
            "segment_id": [seg] * n,
            "source_file": [f"s{seg}"] * n,
            "source_row": np.arange(n),
            "raw_time": t,
        })

    f1, f2 = mk(t1, v1, 1), mk(t2, v2, 2)
    ref = modules["safe_views"].fit(pd.concat([f1, f2], ignore_index=True))
    rep = RUNNER.summarize_dataset_real(modules, [f1, f2], spec, config, ref)
    assert rep["recovery"]
    for item in rep["recovery"]:
        assert item["time_reference"] == "本段首条观测"
        assert item["instant_baseline"] == "上段末条观测"
        assert item["window_baseline"] == "上段最后一小时均值"
    r1 = [item for item in rep["recovery"] if item["hours"] == 1][0]
    # instant: 0.75 - 0.80 = -0.05
    assert np.isclose(r1["instant_changes"]["voltage_v"], 0.75 - 0.80, atol=1e-12)
    # window baseline = mean([0.70, 0.70, 0.70, 0.80]) = 0.725 -> 0.75 - 0.725 = +0.025
    assert np.isclose(r1["cumulative_changes"]["voltage_v"], 0.75 - 0.725, atol=1e-12)
    assert not np.isclose(r1["instant_changes"]["voltage_v"], r1["cumulative_changes"]["voltage_v"], atol=1e-3)


def test_multi_block_carry_nonoverlap_consistency():
    config = RUNNER.load_analysis_config()

    def mk_hour(seg_id: int, start_h: float):
        return pd.DataFrame({
            "time_h": np.arange(start_h, start_h + 49, dtype=float),
            "voltage_v": 0.72 - 1e-4 * np.arange(49),
            "segment_id": [seg_id] * 49,
        })

    cum = RUNNER._cumulative_carry_diagnostic(
        [mk_hour(1, 1), mk_hour(2, 51), mk_hour(4, 151), mk_hour(5, 201)], config
    )
    assert cum["discontinuity_breaks"] == [[2, 4]]
    assert cum["cum_hour_range"] is None
    assert cum["block_hour_lengths"] == [98, 98]
    c_wins = {w["horizon"]: w for w in cum["windows"]}
    assert c_wins[3]["origins"] == 90
    assert c_wins[3]["within_segment_origins"] == 46
    assert c_wins[3]["seam_crossing_origins"] == 44
    assert c_wins[3]["within_segment_nonoverlap"] == 16
    assert c_wins[3]["s3_reset_single_segment_nonoverlap"] == 0
    assert c_wins[3]["nonoverlap_per_block"] == 30


def test_additional_isolation_and_edge_guards(tmp_path):
    # Path traversal rejected
    trav = _make_synthetic_safe_copy(tmp_path / "trav")
    m = json.loads((trav / "manifest.json").read_text(encoding="utf-8"))
    m["files"][0]["output_file"] = "../escape.csv"
    (trav / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(PermissionError, match="路径越界"):
        LOADER.load_safe_dev_datasets(trav, allow_slice=True)

    # Boolean False for locked_zone_bytes_in_copies rejected
    bool_dir = _make_synthetic_safe_copy(tmp_path / "bool_b")
    (bool_dir / "verify_report.json").write_text(
        json.dumps({"verdict": "PASS", "locked_zone_bytes_in_copies": False}), encoding="utf-8"
    )
    with pytest.raises(PermissionError):
        LOADER.load_safe_dev_datasets(bool_dir, allow_slice=True)

    # FC1 >= 925.0 rejected
    fc1_hi = _make_synthetic_safe_copy(tmp_path / "fc1_hi")
    p_va = fc1_hi / "data/FC1_val_seg01_part2.csv"
    d_va = pd.read_csv(p_va)
    d_va.loc[len(d_va) - 1, "Time (h)"] = 925.0
    d_va.to_csv(p_va, index=False, encoding="utf-8-sig")
    with pytest.raises(PermissionError, match="开发排他上限"):
        LOADER.load_safe_dev_datasets(fc1_hi, allow_slice=True)

    # FC3 train segment 15 rejected
    fc3_bad = _make_synthetic_safe_copy(tmp_path / "fc3_bad")
    m2 = json.loads((fc3_bad / "manifest.json").read_text(encoding="utf-8"))
    for e in m2["files"]:
        if e["dataset"] == "FC3" and e["split"] == "train" and e["segment_id"] == 2:
            e["segment_id"] = 15
    (fc3_bad / "manifest.json").write_text(json.dumps(m2), encoding="utf-8")
    with pytest.raises(PermissionError, match="FC3 train 段号越界"):
        LOADER.load_safe_dev_datasets(fc3_bad, allow_slice=True)

    # Fractional source_row rejected
    frac_dir = _make_synthetic_safe_copy(tmp_path / "frac")
    p_frac = frac_dir / "data/FC1_train_seg01_part1.csv"
    d_frac = pd.read_csv(p_frac)
    d_frac["source_row"] = d_frac["source_row"].astype(float)
    d_frac.loc[1, "source_row"] = 1.5
    d_frac.to_csv(p_frac, index=False, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="非整数"):
        LOADER.load_safe_dev_datasets(frac_dir, allow_slice=True)

    # CSV internal split mismatch rejected
    mis_dir = _make_synthetic_safe_copy(tmp_path / "mis")
    p_mis = mis_dir / "data/FC1_train_seg01_part1.csv"
    d_mis = pd.read_csv(p_mis)
    d_mis.loc[0, "split"] = "validation"
    d_mis.to_csv(p_mis, index=False, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="标识与 manifest 不一致"):
        LOADER.load_safe_dev_datasets(mis_dir, allow_slice=True)

    # All-identical timestamps collapsing to 1 row rejected
    all_eq = pd.DataFrame({
        "time_h": [1.0, 1.0],
        "voltage_v": [3.2, 3.2],
        "current": [70.0, 70.0],
        "hydrogen_outlet_flow": [2.1, 2.1],
        "air_outlet_pressure": [1265.0, 1265.0],
        "coolant_inlet_temp": [55.0, 55.0],
        "dataset_id": ["FC1", "FC1"],
        "split": ["train", "train"],
        "segment_id": [1, 1],
        "source_file": ["s", "s"],
        "source_row": [0, 1],
        "raw_time": [1.0, 1.0],
    })
    with pytest.raises(ValueError, match="少于 2 行"):
        LOADER.clean_monotonic_segment(all_eq, ["voltage_v", *LOADER.DATASET_SPECS["FC1"]["channels"]])


def test_health_check_and_cli_and_nonempty_output(tmp_path, monkeypatch, capsys):
    copy_dir = _make_synthetic_safe_copy(tmp_path / "cli_copy", fc3_duration_h=49.82)
    modules = RUNNER.load_core_modules()
    health = LOADER.inspect_dev_copies_health(copy_dir, modules["resampling"].aggregate, allow_slice=True)
    assert set(health["datasets"]) == {"FC1", "FC2", "FC3"}
    assert health["input_scope"]["mode"] == "review_slice"
    assert health["datasets"]["FC3"]["train"]["hourly_full_bins_total"] == 98
    assert "hourly_unavailable_reasons" in health["datasets"]["FC3"]["train"]

    monkeypatch.setattr(
        sys, "argv", ["47_run_a0_real.py", "--health-check", "--allow-slice", "--safe-copy-dir", str(copy_dir)]
    )
    assert RUNNER.main() == 0
    cli_health = json.loads(capsys.readouterr().out)
    assert cli_health["datasets"]["FC1"]["train"]["nonfinite_count"] == 0

    out_dir = tmp_path / "cli_out"
    monkeypatch.setattr(
        sys,
        "argv",
        ["47_run_a0_real.py", "--health-check", "--allow-slice", "--safe-copy-dir", str(copy_dir), "--output-dir", str(out_dir)],
    )
    with pytest.raises(SystemExit):
        RUNNER.main()

    # 正式模式（不传 --allow-slice）必须拒收不完整副本
    with pytest.raises(ValueError, match="正式模式要求完整 22 份"):
        RUNNER.run_a0_real(copy_dir, out_dir)

    monkeypatch.setattr(
        sys,
        "argv",
        ["47_run_a0_real.py", "--run-a0-real", "--allow-slice", "--safe-copy-dir", str(copy_dir), "--output-dir", str(out_dir)],
    )
    assert RUNNER.main() == 0
    assert (out_dir / "A0诊断摘要.md").is_file()
    with pytest.raises(FileExistsError):
        RUNNER.run_a0_real(copy_dir, out_dir, allow_slice=True)


def test_burst_sampling_dual_dt_vs_bin_vs_sample_and_uniform_equiv():
    modules = RUNNER.load_core_modules()
    config = RUNNER.load_analysis_config(modules)
    channels = LOADER.DATASET_SPECS["FC2"]["channels"]
    cond_fn = lambda f, ch: RUNNER.conditions_real(f, ch, modules["operating_conditions"].summarize)

    # 1. 等间隔序列：三种 variance_ratio 与斜率口径完全一致
    t_uni = np.arange(0, 72 * 60 + 1, dtype=float) / 60.0
    df_uni = pd.DataFrame({
        "time_h": t_uni,
        "source_end_h": t_uni,
        "voltage_v": 3.2 - 0.001 * t_uni + 0.005 * np.sin(t_uni),
        "current": np.full(len(t_uni), 70.0),
        "hydrogen_outlet_flow": np.full(len(t_uni), 2.1),
        "air_outlet_pressure": np.full(len(t_uni), 1265.0),
        "coolant_inlet_temp": np.full(len(t_uni), 55.0),
        "dataset_id": ["FC2"] * len(t_uni),
        "split": ["train"] * len(t_uni),
        "segment_id": [1] * len(t_uni),
    })
    res_uni = RUNNER.compare_scales_real(
        df_uni, config, channels, modules["resampling"].aggregate, modules["sampling_scales"].spectrum, cond_fn
    )
    for m in config["minutes"]:
        sc = res_uni[str(m)]
        assert np.isclose(sc["variance_ratio"], sc["bin_weighted_variance_ratio"], rtol=1e-10, atol=1e-12)
        assert np.isclose(sc["variance_ratio"], sc["sample_weighted_variance_ratio"], rtol=1e-10, atol=1e-12)
        assert np.isclose(sc["slope"], sc["row_mean_bin_slope"], rtol=1e-10, atol=1e-12)
        assert np.isclose(sc["source_slope"], sc["sample_weighted_source_slope"], rtol=1e-10, atol=1e-12)
        assert sc["row_mean_vs_time_weighted_max_abs_diff_v"] < 1e-12

    # 2. 中段偏后（t=13h, 总长 24h）插入 400 条 1s 高频尖峰 (+1.5V)：
    #    真实时间域积分极小（0.111h），双边时间加权斜率保持为负且方差比单调 ∈ [0, 1]；
    #    而行均值箱与样本等权口径被 400 行尖峰支配，导致方差比反常上升、斜率翻正。
    s_base = np.arange(0, 24 * 3600 + 1, 30, dtype=np.int64)
    s_burst = 13 * 3600 + np.arange(1, 401, dtype=np.int64)
    s_all = np.unique(np.concatenate([s_base, s_burst]))
    t_all = s_all.astype(float) / 3600.0
    v_all = 3.2 - 1e-3 * t_all
    is_burst = (s_all > 13 * 3600) & (s_all <= 13 * 3600 + 400)
    v_all[is_burst] += 1.5
    df_burst = pd.DataFrame({
        "time_h": t_all,
        "source_end_h": t_all,
        "voltage_v": v_all,
        "current": np.where(is_burst, 0.1, 70.0),
        "hydrogen_outlet_flow": np.full(len(t_all), 2.1),
        "air_outlet_pressure": np.full(len(t_all), 1265.0),
        "coolant_inlet_temp": np.full(len(t_all), 55.0),
        "dataset_id": ["FC2"] * len(t_all),
        "split": ["train"] * len(t_all),
        "segment_id": [1] * len(t_all),
    })
    res_b = RUNNER.compare_scales_real(
        df_burst, config, channels, modules["resampling"].aggregate, modules["sampling_scales"].spectrum, cond_fn
    )
    assert res_b["60"]["sample_weighted_variance_ratio"] > res_b["1"]["sample_weighted_variance_ratio"]
    assert res_b["60"]["sample_weighted_source_slope"] > 0.0
    assert res_b["60"]["row_mean_bin_slope"] > 0.0
    tw_vrs = [res_b[str(m)]["variance_ratio"] for m in config["minutes"]]
    assert all(0.0 <= v <= 1.0 for v in tw_vrs)
    assert all(tw_vrs[i] >= tw_vrs[i + 1] - 1e-12 for i in range(len(tw_vrs) - 1))
    assert all(res_b[str(m)]["slope"] < 0.0 for m in config["minutes"])
    assert all(res_b[str(m)]["source_slope"] < 0.0 for m in config["minutes"])
    assert 0.0 <= res_b["60"]["bin_weighted_variance_ratio"] <= 1.0
    assert res_b["60"]["row_mean_vs_time_weighted_max_abs_diff_v"] > 0.5

    tw_stat = RUNNER._time_weighted_segment_summary(df_burst)
    assert tw_stat["burst_sampling"]["burst_rows"] > 300
    assert tw_stat["burst_sampling"]["burst_row_share"] > tw_stat["burst_sampling"]["burst_time_share"] * 5


def _make_full_22_synthetic(root: Path) -> Path:
    files = []
    details = []

    def add(rel: str, df: pd.DataFrame, ds: str, split: str, seg: int, sid: str):
        _write_csv(root / rel, df)
        files.append({
            "output_file": rel,
            "dataset": ds,
            "split": split,
            "segment_id": seg,
            "source_id": sid,
            "row_count": int(len(df)),
        })
        details.append({"output_file": rel, "row_count": int(len(df)), "locked_zone_bytes": 0})

    add("data/FC1_tr_p1.csv", _make_ieee_df(np.arange(0, 10) * 0.5, "FC1_p1", "train"), "FC1", "train", 1, "FC1_p1")
    add("data/FC1_tr_p2.csv", _make_ieee_df(np.arange(10, 20) * 0.5, "FC1_p2", "train"), "FC1", "train", 1, "FC1_p2")
    add("data/FC1_va_p2.csv", _make_ieee_df(820.0 + np.arange(0, 10) * 0.5, "FC1_p2", "validation"), "FC1", "validation", 1, "FC1_p2")
    add("data/FC2_tr_p1.csv", _make_ieee_df(np.arange(0, 10) * 0.5, "FC2_p1", "train"), "FC2", "train", 1, "FC2_p1")
    add("data/FC2_tr_p2.csv", _make_ieee_df(np.arange(10, 20) * 0.5, "FC2_p2", "train"), "FC2", "train", 1, "FC2_p2")
    add("data/FC2_va_p2.csv", _make_ieee_df(730.0 + np.arange(0, 10) * 0.5, "FC2_p2", "validation"), "FC2", "validation", 1, "FC2_p2")
    for seg in range(1, 15):
        add(f"data/FC3_tr_{seg:02d}.csv", _make_fc3_df(10, 60.0, seg, "train"), "FC3", "train", seg, f"FC3_seg{seg:02d}")
    for seg in (15, 16):
        add(f"data/FC3_va_{seg:02d}.csv", _make_fc3_df(10, 60.0, seg, "validation"), "FC3", "validation", seg, f"FC3_seg{seg:02d}")
    (root / "manifest.json").write_text(json.dumps({"stage": "3B", "files": files}, indent=2), encoding="utf-8")
    (root / "verify_report.json").write_text(
        json.dumps({"verdict": "PASS", "files_verified": 22, "locked_zone_bytes_in_copies": 0, "details": details}, indent=2),
        encoding="utf-8",
    )
    return root


def test_full_22_completeness_and_integrity_guards(tmp_path):
    # 完整 22 份合成副本在正式模式（allow_slice=False）下通过
    full_dir = _make_full_22_synthetic(tmp_path / "full22")
    loaded = LOADER.load_safe_dev_datasets(full_dir)
    assert loaded["input_scope"]["mode"] == "full_22_safe_dev_copies"
    assert loaded["input_scope"]["file_count"] == 22

    # 1. slice_notice 混入正式模式 -> 拒收
    sl_dir = _make_full_22_synthetic(tmp_path / "sl_meta")
    m = json.loads((sl_dir / "manifest.json").read_text(encoding="utf-8"))
    m["slice_notice"] = "slice"
    (sl_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(PermissionError, match="审阅切片"):
        LOADER.load_safe_dev_datasets(sl_dir)

    # 2. row_count 不符（截断）-> 即使 allow_slice=True 也拒收
    rc_dir = _make_full_22_synthetic(tmp_path / "bad_rc")
    p = rc_dir / "data/FC1_tr_p1.csv"
    pd.read_csv(p).iloc[:5].to_csv(p, index=False, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="row_count 不符"):
        LOADER.load_safe_dev_datasets(rc_dir, allow_slice=True)

    # 3. source_file != source_id -> 拒收
    sid_dir = _make_full_22_synthetic(tmp_path / "bad_sid")
    m = json.loads((sid_dir / "manifest.json").read_text(encoding="utf-8"))
    m["files"][0]["source_id"] = "WRONG_ID"
    (sid_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(ValueError, match="source_file"):
        LOADER.load_safe_dev_datasets(sid_dir, allow_slice=True)

    # 4. duplicate output_file -> 拒收
    dup_dir = _make_full_22_synthetic(tmp_path / "dup_file")
    m = json.loads((dup_dir / "manifest.json").read_text(encoding="utf-8"))
    m["files"][1] = dict(m["files"][0])
    (dup_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(ValueError, match="重复 output_file"):
        LOADER.load_safe_dev_datasets(dup_dir, allow_slice=True)

    # 5. details[].locked_zone_bytes != 0 -> 拒收
    dl_dir = _make_full_22_synthetic(tmp_path / "bad_detail_lock")
    vr = json.loads((dl_dir / "verify_report.json").read_text(encoding="utf-8"))
    vr["details"][0]["locked_zone_bytes"] = 999
    (dl_dir / "verify_report.json").write_text(json.dumps(vr), encoding="utf-8")
    with pytest.raises(PermissionError, match="锁定字节非零"):
        LOADER.load_safe_dev_datasets(dl_dir, allow_slice=True)

    # 5b. 对齐真实 Stage 3B schema（无逐条 locked_zone_bytes，仅顶层为 0 + byte_exact_match=True）可通过，False 拒收
    real_schema_dir = _make_full_22_synthetic(tmp_path / "real_schema_3b")
    vr_real = json.loads((real_schema_dir / "verify_report.json").read_text(encoding="utf-8"))
    for d in vr_real["details"]:
        d.pop("locked_zone_bytes", None)
        d["byte_exact_match"] = True
        d["first_excluded_time_h"] = None
    (real_schema_dir / "verify_report.json").write_text(json.dumps(vr_real), encoding="utf-8")
    assert LOADER.load_safe_dev_datasets(real_schema_dir)["input_scope"]["mode"] == "full_22_safe_dev_copies"
    vr_real["details"][0]["byte_exact_match"] = False
    (real_schema_dir / "verify_report.json").write_text(json.dumps(vr_real), encoding="utf-8")
    with pytest.raises(PermissionError, match="byte_exact_match"):
        LOADER.load_safe_dev_datasets(real_schema_dir)

    # 5c. detail 缺少 row_count 或正式模式缺少 details 均须拒收
    vr_miss_rc = json.loads((real_schema_dir / "verify_report.json").read_text(encoding="utf-8"))
    vr_miss_rc["details"][0]["byte_exact_match"] = True
    vr_miss_rc["details"][0].pop("row_count", None)
    (real_schema_dir / "verify_report.json").write_text(json.dumps(vr_miss_rc), encoding="utf-8")
    with pytest.raises(PermissionError, match="缺少 row_count"):
        LOADER.load_safe_dev_datasets(real_schema_dir)

    vr_no_det = {"verdict": "PASS", "files_verified": 22, "locked_zone_bytes_in_copies": 0}
    (real_schema_dir / "verify_report.json").write_text(json.dumps(vr_no_det), encoding="utf-8")
    with pytest.raises(PermissionError, match="包含 details"):
        LOADER.load_safe_dev_datasets(real_schema_dir)

    # 6. 小数 / bool segment_id -> 拒收
    for bad_seg in (3.9, True):
        bs_dir = _make_full_22_synthetic(tmp_path / f"bad_seg_{bad_seg}")
        m = json.loads((bs_dir / "manifest.json").read_text(encoding="utf-8"))
        m["files"][6]["segment_id"] = bad_seg
        (bs_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        with pytest.raises(ValueError, match="精确整数"):
            LOADER.load_safe_dev_datasets(bs_dir, allow_slice=True)

    # 7. 同划分相邻段交叠（如 FC3 段时长 > 名义偏移）-> 在 load_safe_dev_datasets 即拒收
    ov_dir = _make_synthetic_safe_copy(tmp_path / "seg_ov", fc3_duration_h=51.0, fc3_dt_s=600.0)
    with pytest.raises(ValueError, match="同划分相邻段时间交叠"):
        LOADER.load_safe_dev_datasets(ov_dir, allow_slice=True)


def test_neg_voltage_mean_agg_marks_modified_and_aux_conflict():
    value_cols = ["voltage_v", *LOADER.DATASET_SPECS["FC1"]["channels"]]
    # 1. [-0.02, +0.005] -> -0.0075：计数 1->1 但原始负值被均值改写，不得误称"原值保留不删不截零"
    neg_avg_df = pd.DataFrame({
        "time_h": [0.0, 1.0, 1.0, 2.0],
        "voltage_v": [3.20, -0.02, 0.005, 3.18],
        "current": [70.0] * 4,
        "hydrogen_outlet_flow": [2.1] * 4,
        "air_outlet_pressure": [1265.0] * 4,
        "coolant_inlet_temp": [55.0] * 4,
        "dataset_id": ["FC1"] * 4,
        "split": ["train"] * 4,
        "segment_id": [1] * 4,
        "source_file": ["s"] * 4,
        "source_row": [0, 1, 2, 3],
        "raw_time": [0.0, 1.0, 1.0, 2.0],
    })
    clean_df, log = LOADER.clean_monotonic_segment(neg_avg_df, value_cols, voltage_kind="stack")
    assert np.isclose(float(clean_df.loc[clean_df["time_h"] == 1.0, "voltage_v"].iloc[0]), -0.0075, atol=1e-12)
    assert log["negative_voltage_events"]["raw_count"] == 1
    assert log["negative_voltage_events"]["count"] == 1
    assert log["negative_voltage_events"]["modified_by_dedup_count"] == 1
    assert "原值保留不删不截零" not in log["negative_voltage_events"]["note"]

    # 2. V/I 相同但辅助通道（H2/P/T）大跳变 -> 触发 keep_last_on_regime_conflict 并记录 severity
    aux_jump_df = pd.DataFrame({
        "time_h": [0.0, 1.0, 1.0, 2.0],
        "voltage_v": [3.20, 3.20, 3.20, 3.18],
        "current": [70.0, 70.0, 70.0, 70.0],
        "hydrogen_outlet_flow": [2.1, 2.1, 6.0, 2.1],
        "air_outlet_pressure": [1265.0, 1265.0, 1600.0, 1265.0],
        "coolant_inlet_temp": [55.0, 55.0, 75.0, 55.0],
        "dataset_id": ["FC1"] * 4,
        "split": ["train"] * 4,
        "segment_id": [1] * 4,
        "source_file": ["s"] * 4,
        "source_row": [0, 1, 2, 3],
        "raw_time": [0.0, 1.0, 1.0, 2.0],
    })
    aux_clean, aux_log = LOADER.clean_monotonic_segment(aux_jump_df, value_cols, voltage_kind="stack")
    assert aux_log["regime_conflicts"] == 1
    ev = aux_log["events"][0]
    assert ev["action"] == "keep_last_on_regime_conflict"
    assert set(ev["conflict_channels"]) == {
        "hydrogen_outlet_flow", "air_outlet_pressure", "coolant_inlet_temp"
    }
    assert ev["conflict_severity"] >= 7.0
    assert float(aux_clean.loc[aux_clean["time_h"] == 1.0, "hydrogen_outlet_flow"].iloc[0]) == 6.0


def test_missing_segment_summary_ocv_baseline_and_frozen_config(tmp_path):
    # 1. load_analysis_config 经冻结 01_analysis_config.load() 返回
    cfg = RUNNER.load_analysis_config()
    assert cfg["minutes"] == [1, 5, 10, 15, 30, 60, 120]

    # 2. FC3 首行 0 A -> near_zero_current_ocv_like=True 且 MD 明示；missing_segments 不留空行
    copy_dir = _make_synthetic_safe_copy(tmp_path / "ocv_miss", fc3_duration_h=49.82)
    fc3_p = copy_dir / "data/FC3_train_seg01.csv"
    fc3_df = pd.read_csv(fc3_p)
    fc3_df.loc[0, "current"] = 0.0
    fc3_df.to_csv(fc3_p, index=False, encoding="utf-8-sig")

    out_dir = tmp_path / "ocv_out"
    RUNNER.run_a0_real(copy_dir, out_dir, allow_slice=True)
    rep = json.loads((out_dir / "a0_real_report.json").read_text(encoding="utf-8"))
    assert rep["metadata"]["train_reference_first_row"]["FC3"]["near_zero_current_ocv_like"] is True
    md = (out_dir / "A0诊断摘要.md").read_text(encoding="utf-8")
    assert "近零电流开路/OCV 态" in md

    # 构造 missing_segments 场景验证摘要不留空行
    rep["train"]["FC1"]["reset"]["windows"] = []
    rep["train"]["FC1"]["reset"]["missing_segments"] = [1]
    rep["train"]["FC1"]["segments"][0]["hour_check"]["reason"] = "存在空采样箱"
    empty_df = pd.DataFrame(columns=["minutes", "dataset", "variance_ratio"])
    rendered = RUNNER._render_summary_md(
        rep,
        json.loads((out_dir / "cleaning_log.json").read_text(encoding="utf-8")),
        {"train": empty_df, "validation": empty_df},
    )
    assert "missing_segments=seg1(存在空采样箱)" in rendered
