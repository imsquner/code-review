"""test33 A0 轻量化真实数据读取器（仅读 3B 物理隔离安全副本）。

设计原则：
- 仅读取 `safe_dev_copies/`，不接触原始数据目录或锁定测试集；
- 不叠加多层冗余 SHA 链；只保留物理隔离门禁、有限值检查、严格单调检查与透明去重日志。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROVENANCE_COLS = ["source_file", "source_row", "raw_time", "segment_id", "split"]

DATASET_SPECS: dict[str, dict[str, Any]] = {
    "FC1": {
        "voltage_kind": "stack",
        "time_unit": "h",
        "channels": ["current", "hydrogen_outlet_flow", "air_outlet_pressure", "coolant_inlet_temp"],
        "col_map": {
            "Time (h)": "time_h",
            "Utot (V)": "voltage_v",
            "I (A)": "current",
            "DoutH2 (l/mn)": "hydrogen_outlet_flow",
            "PoutAIR (mbara)": "air_outlet_pressure",
            "TinWAT (°C)": "coolant_inlet_temp",
        },
    },
    "FC2": {
        "voltage_kind": "stack",
        "time_unit": "h",
        "channels": ["current", "hydrogen_outlet_flow", "air_outlet_pressure", "coolant_inlet_temp"],
        "col_map": {
            "Time (h)": "time_h",
            "Utot (V)": "voltage_v",
            "I (A)": "current",
            "DoutH2 (l/mn)": "hydrogen_outlet_flow",
            "PoutAIR (mbara)": "air_outlet_pressure",
            "TinWAT (°C)": "coolant_inlet_temp",
        },
    },
    "FC3": {
        "voltage_kind": "cell",
        "time_unit": "s",
        "channels": ["current", "total_anode_stack_flow", "pressure_cathode_outlet", "temp_anode_endplate"],
        "col_map": {
            "time": "raw_time_s",
            "voltage": "voltage_v",
            "current": "current",
            "total_anode_stack_flow": "total_anode_stack_flow",
            "pressure_cathode_outlet": "pressure_cathode_outlet",
            "temp_anode_endplate": "temp_anode_endplate",
        },
    },
}

# 对齐 test18/results/r2_windows_20261005/audit.json 的 FC3 累计运行小时偏移（不代表零停机）
FC3_NOMINAL_SEGMENT_HOURS = 179360.0 / 3600.0

# 物理隔离边界（仅用于防误读越界安全副本）
DEV_EXCLUSIVE_UPPER_H = {"FC1": 925.0, "FC2": 818.0}
TRAIN_UPPER_EXCLUSIVE_H = {"FC1": 815.0, "FC2": 722.0}
VOLTAGE_CONFLICT_THRESHOLD_V = {"stack": 0.1, "cell": 0.03}
CURRENT_CONFLICT_THRESHOLD_A = 1.0


def _check_safe_copy_guard(safe_copy_dir: Path) -> dict[str, Any]:
    root = Path(safe_copy_dir).resolve()
    manifest_path = root / "manifest.json"
    verify_path = root / "verify_report.json"
    if not manifest_path.is_file() or not verify_path.is_file():
        raise FileNotFoundError(f"缺少 safe_dev_copies manifest.json 或 verify_report.json: {root}")
    verify_report = json.loads(verify_path.read_text(encoding="utf-8"))
    locked_bytes = verify_report.get("locked_zone_bytes_in_copies")
    if verify_report.get("verdict") != "PASS" or type(locked_bytes) is not int or locked_bytes != 0:
        raise PermissionError(
            f"安全副本未通过隔离校验: verdict={verify_report.get('verdict')}, "
            f"locked_zone_bytes_in_copies={locked_bytes!r}"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("stage") != "3B":
        raise PermissionError(f"manifest stage 非法: {manifest.get('stage')!r}")
    files = manifest.get("files", [])
    if not files:
        raise ValueError(f"manifest.json files 为空: {manifest_path}")
    if "files_verified" in verify_report and verify_report["files_verified"] != len(files):
        raise PermissionError(
            f"verify_report files_verified ({verify_report['files_verified']}) 与 manifest ({len(files)}) 不符"
        )
    if "details" in verify_report:
        verified_set = {str(d.get("output_file")) for d in verify_report["details"]}
        manifest_set = {str(e.get("output_file")) for e in files}
        if verified_set != manifest_set:
            raise PermissionError("verify_report details 文件集合与 manifest 不符")
    for entry in files:
        split = entry.get("split")
        ds = entry.get("dataset")
        out_rel = str(entry.get("output_file", ""))
        if not out_rel or not (root / out_rel).resolve().is_relative_to(root):
            raise PermissionError(f"安全副本路径越界: {out_rel!r}")
        if split not in ("train", "validation"):
            raise PermissionError(f"安全副本包含非法划分: {out_rel} -> {split!r}")
        if ds not in DATASET_SPECS:
            raise ValueError(f"未知数据集: {ds!r}")
        if ds == "FC3":
            seg_id = int(entry.get("segment_id", 999))
            if split == "train" and not (1 <= seg_id <= 14):
                raise PermissionError(f"FC3 train 段号越界: segment_id={seg_id}")
            if split == "validation" and seg_id not in (15, 16):
                raise PermissionError(f"FC3 validation 段号越界: segment_id={seg_id}")
    return manifest


def _as_exact_int64(series: pd.Series, name: str, path: Path) -> pd.Series:
    vals = pd.to_numeric(series, errors="raise").to_numpy(dtype=np.float64)
    if not np.all(np.isfinite(vals) & (vals == np.floor(vals))):
        raise ValueError(f"整数列含非整数或非有限值: {path.name} 列 {name}")
    return pd.Series(vals.astype(np.int64), index=series.index)


def _read_part_csv(path: Path, dataset: str, segment_id: int, split: str) -> pd.DataFrame:
    spec = DATASET_SPECS[dataset]
    col_map = spec["col_map"]
    usecols = [*col_map.keys(), *PROVENANCE_COLS]
    df = pd.read_csv(
        path,
        usecols=usecols,
        dtype={"source_file": str, "split": str},
        encoding="utf-8-sig",
        float_precision="round_trip",
        low_memory=False,
    )
    if df.empty:
        raise ValueError(f"安全副本 CSV 为空: {path}")
    df = df.rename(columns=col_map)
    df["source_row"] = _as_exact_int64(df["source_row"], "source_row", path)
    df["segment_id"] = _as_exact_int64(df["segment_id"], "segment_id", path)
    if (df["split"] != split).any() or (df["segment_id"] != segment_id).any():
        raise ValueError(f"CSV 内部分片标识与 manifest 不一致: {path}")

    df["raw_time"] = df["raw_time"].astype(np.float64)

    value_cols = ["voltage_v", *spec["channels"]]
    if dataset == "FC3":
        sec = df["raw_time_s"].to_numpy(dtype=np.float64)
        if sec.size < 2 or not np.isfinite(sec).all():
            raise ValueError(f"FC3 时间列存在非有限值或过短: {path}")
        offset_h = (segment_id - 1) * FC3_NOMINAL_SEGMENT_HOURS
        df["time_h"] = offset_h + (sec - sec[0]) / 3600.0
        df = df.drop(columns=["raw_time_s"])
    else:
        df["time_h"] = df["time_h"].astype(np.float64)

    numeric_cols = ["time_h", "raw_time", *value_cols]
    for col in numeric_cols:
        df[col] = df[col].astype(np.float64)
    arr = df[numeric_cols].to_numpy(dtype=np.float64)
    bad = np.argwhere(~np.isfinite(arr))
    if len(bad):
        row, col_idx = bad[0]
        raise ValueError(
            f"非有限值: {path.name} 行 {df['source_row'].iloc[row]} 列 {numeric_cols[col_idx]}"
        )
    if dataset in DEV_EXCLUSIVE_UPPER_H:
        t_arr = df["time_h"].to_numpy(dtype=np.float64)
        if np.any(t_arr >= DEV_EXCLUSIVE_UPPER_H[dataset]):
            raise PermissionError(f"{dataset} 含越过开发排他上限行: {path.name}")
        tr_upper = TRAIN_UPPER_EXCLUSIVE_H[dataset]
        if split == "train" and np.any(t_arr >= tr_upper):
            raise PermissionError(f"{dataset} train 含 >= {tr_upper} h 行: {path.name}")
        if split == "validation" and np.any(t_arr < tr_upper):
            raise PermissionError(f"{dataset} validation 含 < {tr_upper} h 行: {path.name}")
    df["dataset_id"] = dataset
    ordered = ["time_h", *value_cols, "dataset_id", "split", "segment_id", "source_file", "source_row", "raw_time"]
    return df[ordered].reset_index(drop=True)


def _extract_negative_voltage_events(df: pd.DataFrame, *, preview_limit: int = 10) -> dict[str, Any]:
    neg = df.loc[df["voltage_v"] < 0.0]
    preview = [
        {
            "source_file": str(row.source_file),
            "source_row": int(row.source_row),
            "time_h": float(row.time_h),
            "voltage_v": float(row.voltage_v),
            "current": float(row.current),
        }
        for row in neg.head(preview_limit).itertuples(index=False)
    ]
    return {"count": int(len(neg)), "preview": preview}


def _build_neg_voltage_record(raw_df: pd.DataFrame, clean_df: pd.DataFrame) -> dict[str, Any]:
    raw_neg = _extract_negative_voltage_events(raw_df)
    clean_neg = _extract_negative_voltage_events(clean_df)
    modified = int(max(0, raw_neg["count"] - clean_neg["count"]))
    note = (
        "成因未定，原值保留不删不截零"
        if clean_neg["count"] == raw_neg["count"]
        else "成因未定；部分原始负值落在 dt==0 重复时间戳组内并随去重折叠，详见 raw_preview 与 preview"
    )
    return {
        "count": int(clean_neg["count"]),
        "preview": clean_neg["preview"],
        "raw_count": int(raw_neg["count"]),
        "raw_preview": raw_neg["preview"],
        "modified_by_dedup_count": modified,
        "note": note,
    }


RATE_NOTE = "仅消除同刻 (dt==0) 组内零间隔差分；保留/聚合后的单调点仍参与与相邻时刻的 rate_v_per_h 计算"


def clean_monotonic_segment(
    df: pd.DataFrame,
    value_cols: list[str],
    *,
    voltage_kind: str = "stack",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """严格拒绝时间倒序 (dt < 0)；同刻 (dt == 0) 工况冲突保留末条实测值（不造中间态），微差取均值。"""
    if df.empty or len(df) < 2:
        raise ValueError("连续段为空或少于 2 行")
    if voltage_kind not in VOLTAGE_CONFLICT_THRESHOLD_V:
        raise ValueError(f"未知 voltage_kind: {voltage_kind!r}")
    v_thresh = VOLTAGE_CONFLICT_THRESHOLD_V[voltage_kind]
    times = df["time_h"].to_numpy(dtype=np.float64)
    deltas = np.diff(times)
    backward = np.flatnonzero(deltas < 0)
    if len(backward):
        idx = int(backward[0])
        raise ValueError(
            f"检测到时间倒序 (严禁自动重排): {df['dataset_id'].iloc[0]} {df['split'].iloc[0]} "
            f"seg={df['segment_id'].iloc[0]} pos={idx} ({times[idx]} -> {times[idx + 1]})"
        )

    dup_events: list[dict[str, Any]] = []
    if not np.any(deltas == 0):
        clean = df.copy()
        clean["source_end_h"] = clean["time_h"]
        log = {
            "dataset": str(df["dataset_id"].iloc[0]),
            "split": str(df["split"].iloc[0]),
            "segment_id": int(df["segment_id"].iloc[0]),
            "raw_rows": int(len(df)),
            "clean_rows": int(len(clean)),
            "rows_removed": 0,
            "duplicate_groups": 0,
            "seam_overlaps": 0,
            "exact_duplicates": 0,
            "mean_aggregated": 0,
            "regime_conflicts": 0,
            "conflict_policy": "keep_last_on_regime_conflict",
            "voltage_conflict_threshold_v": float(v_thresh),
            "current_conflict_threshold_a": float(CURRENT_CONFLICT_THRESHOLD_A),
            "rate_note": RATE_NOTE,
            "negative_voltage_events": _build_neg_voltage_record(df, clean),
            "events": dup_events,
        }
        return clean, log

    # 因 deltas >= 0，相同时间戳必然相邻
    change = np.r_[True, deltas > 0]
    group_id = np.cumsum(change) - 1
    counts = np.bincount(group_id)
    dup_gids = np.flatnonzero(counts > 1)

    keep_indices = np.flatnonzero(change)
    clean = df.iloc[keep_indices].reset_index(drop=True).copy()
    val_matrix = df[value_cols].to_numpy(dtype=np.float64)
    current_idx = value_cols.index("current") if "current" in value_cols else None
    voltage_idx = value_cols.index("voltage_v") if "voltage_v" in value_cols else None

    seam_overlaps = 0
    exact_duplicates = 0
    mean_aggregated = 0
    regime_conflicts = 0
    starts = np.flatnonzero(change)
    for gid in dup_gids:
        s = int(starts[gid])
        e = s + int(counts[gid])
        grp_df = df.iloc[s:e]
        grp_vals = val_matrix[s:e]
        sources = grp_df["source_file"].tolist()
        source_rows = [int(x) for x in grp_df["source_row"].tolist()]
        is_seam = len(set(sources)) > 1
        diffs = np.ptp(grp_vals, axis=0)
        is_exact = bool(np.all(diffs == 0.0))
        diff_current = float(diffs[current_idx]) if current_idx is not None else 0.0
        diff_voltage = float(diffs[voltage_idx]) if voltage_idx is not None else 0.0
        regime_conflict = bool(diff_current >= CURRENT_CONFLICT_THRESHOLD_A or diff_voltage >= v_thresh)
        if is_seam:
            seam_overlaps += 1
        if is_exact:
            exact_duplicates += 1
            action = "drop_exact_duplicate"
        elif regime_conflict:
            regime_conflicts += 1
            action = "keep_last_on_regime_conflict"
            last_row = grp_df.iloc[-1]
            for col in [*value_cols, "source_file", "source_row", "raw_time"]:
                clean.loc[gid, col] = last_row[col]
        else:
            mean_aggregated += 1
            action = "mean_aggregate_same_timestamp"
            clean.loc[gid, value_cols] = grp_vals.mean(axis=0)
        raw_rows_verbatim = [
            {
                "source_file": str(row["source_file"]),
                "source_row": int(row["source_row"]),
                "time_h": float(row["time_h"]),
                "raw_time": float(row["raw_time"]),
                **{col: float(row[col]) for col in value_cols},
            }
            for _, row in grp_df.iterrows()
        ]
        resolved_values = {col: float(clean.loc[gid, col]) for col in value_cols}
        dup_events.append({
            "time_h": float(times[s]),
            "count": int(e - s),
            "sources": sources,
            "source_rows": source_rows,
            "is_seam_overlap": is_seam,
            "exact_duplicate": is_exact,
            "regime_conflict": regime_conflict,
            "raw_rows_verbatim": raw_rows_verbatim,
            "resolved_values": resolved_values,
            "max_abs_diff_by_col": {col: float(diffs[i]) for i, col in enumerate(value_cols)},
            "action": action,
        })

    if len(clean) < 2:
        raise ValueError("去重后连续段少于 2 行")
    if np.any(np.diff(clean["time_h"].to_numpy(dtype=np.float64)) <= 0):
        raise ValueError("清洗后时间戳仍非严格递增")
    clean["source_end_h"] = clean["time_h"]
    log = {
        "dataset": str(df["dataset_id"].iloc[0]),
        "split": str(df["split"].iloc[0]),
        "segment_id": int(df["segment_id"].iloc[0]),
        "raw_rows": int(len(df)),
        "clean_rows": int(len(clean)),
        "rows_removed": int(len(df) - len(clean)),
        "duplicate_groups": int(len(dup_gids)),
        "seam_overlaps": int(seam_overlaps),
        "exact_duplicates": int(exact_duplicates),
        "mean_aggregated": int(mean_aggregated),
        "regime_conflicts": int(regime_conflicts),
        "conflict_policy": "keep_last_on_regime_conflict",
        "voltage_conflict_threshold_v": float(v_thresh),
        "current_conflict_threshold_a": float(CURRENT_CONFLICT_THRESHOLD_A),
        "rate_note": RATE_NOTE,
        "negative_voltage_events": _build_neg_voltage_record(df, clean),
        "events": dup_events,
    }
    return clean, log


def load_safe_dev_datasets(safe_copy_dir: Path | str) -> dict[str, Any]:
    """加载 3B 安全副本全部 train / validation 分段，返回严格递增帧与清洗日志。"""
    root = Path(safe_copy_dir)
    manifest = _check_safe_copy_guard(root)

    grouped: dict[tuple[str, str, int], list[dict[str, Any]]] = {}
    for entry in manifest["files"]:
        key = (entry["dataset"], entry["split"], int(entry["segment_id"]))
        grouped.setdefault(key, []).append(entry)

    result: dict[str, Any] = {"train": {}, "validation": {}, "cleaning_log": {}}
    for ds in ("FC1", "FC2", "FC3"):
        spec = DATASET_SPECS[ds]
        value_cols = ["voltage_v", *spec["channels"]]
        for split in ("train", "validation"):
            seg_ids = sorted(seg for (d, s, seg) in grouped if d == ds and s == split)
            if not seg_ids:
                raise ValueError(f"安全副本缺失 {ds}/{split}")
            frames: list[pd.DataFrame] = []
            logs: list[dict[str, Any]] = []
            for seg_id in seg_ids:
                parts_meta = sorted(
                    grouped[(ds, split, seg_id)],
                    key=lambda x: (
                        float(x["first_raw_time"]) if x.get("first_raw_time") is not None else 0.0,
                        int(x.get("start_row", 0)),
                        str(x["source_id"]),
                    ),
                )
                part_dfs = [_read_part_csv(root / m["output_file"], ds, seg_id, split) for m in parts_meta]
                combined = pd.concat(part_dfs, ignore_index=True)
                clean_df, log_entry = clean_monotonic_segment(
                    combined, value_cols, voltage_kind=spec["voltage_kind"]
                )
                frames.append(clean_df)
                logs.append(log_entry)
            result[split][ds] = frames
            result["cleaning_log"].setdefault(ds, {})[split] = logs

        tr_max = max(float(f["time_h"].iloc[-1]) for f in result["train"][ds])
        va_min = min(float(f["time_h"].iloc[0]) for f in result["validation"][ds])
        if tr_max >= va_min:
            raise PermissionError(f"{ds} train/validation 时间边界交叠: train_max={tr_max} >= val_min={va_min}")
    return result


def inspect_dev_copies_health(safe_copy_dir: Path | str, aggregate_fn: Any) -> dict[str, Any]:
    """生成安全开发副本的简洁健康体检摘要（仅检查 22 份隔离副本，不跑正式诊断）。"""
    data = load_safe_dev_datasets(safe_copy_dir)
    summary: dict[str, Any] = {"datasets": {}}
    for ds in ("FC1", "FC2", "FC3"):
        channels = DATASET_SPECS[ds]["channels"]
        ds_info: dict[str, Any] = {}
        for split in ("train", "validation"):
            frames = data[split][ds]
            logs = data["cleaning_log"][ds][split]
            raw_rows = sum(item["raw_rows"] for item in logs)
            clean_rows = sum(item["clean_rows"] for item in logs)
            dup_groups = sum(item["duplicate_groups"] for item in logs)
            seam_overlaps = sum(item["seam_overlaps"] for item in logs)
            exact_dups = sum(item["exact_duplicates"] for item in logs)
            mean_aggs = sum(item["mean_aggregated"] for item in logs)
            regime_conflicts = sum(item["regime_conflicts"] for item in logs)
            neg_count = sum(item["negative_voltage_events"]["count"] for item in logs)
            neg_raw_count = sum(item["negative_voltage_events"]["raw_count"] for item in logs)
            neg_modified = sum(item["negative_voltage_events"]["modified_by_dedup_count"] for item in logs)
            neg_preview: list[dict[str, Any]] = []
            neg_raw_preview: list[dict[str, Any]] = []
            for item in logs:
                for ev in item["negative_voltage_events"]["preview"]:
                    if len(neg_preview) < 10:
                        neg_preview.append(ev)
                for ev in item["negative_voltage_events"]["raw_preview"]:
                    if len(neg_raw_preview) < 10:
                        neg_raw_preview.append(ev)
            neg_note = (
                "成因未定，原值保留不删不截零"
                if neg_count == neg_raw_count
                else "成因未定；部分原始负值落在 dt==0 重复时间戳组内并随去重折叠，详见 raw_preview 与 preview"
            )
            all_dt_s = np.concatenate([np.diff(f["time_h"].to_numpy(dtype=np.float64)) * 3600.0 for f in frames])
            all_v = np.concatenate([f["voltage_v"].to_numpy(dtype=np.float64) for f in frames])
            all_i = np.concatenate([f["current"].to_numpy(dtype=np.float64) for f in frames])

            hourly_full_bins = []
            hourly_tail_rows = []
            hourly_unavailable_reasons = []
            for f in frames:
                hour_df, info = aggregate_fn(f, 60, channels)
                hourly_full_bins.append(int(info["full_bins"]) if hour_df is not None else 0)
                hourly_tail_rows.append(int(info["tail_rows"]))
                hourly_unavailable_reasons.append(None if hour_df is not None else info.get("reason"))

            # 汇总重复时间戳最大电压/电流差，便于判断是否为无害浮点抖动
            max_dup_diffs: dict[str, float] = {}
            dup_events_preview: list[dict[str, Any]] = []
            for item in logs:
                for ev in item["events"]:
                    for col, diff in ev["max_abs_diff_by_col"].items():
                        if diff > max_dup_diffs.get(col, 0.0):
                            max_dup_diffs[col] = diff
                    if len(dup_events_preview) < 10:
                        dup_events_preview.append(ev)

            ds_info[split] = {
                "segments": len(frames),
                "raw_rows": int(raw_rows),
                "clean_rows": int(clean_rows),
                "rows_removed": int(raw_rows - clean_rows),
                "duplicate_groups": int(dup_groups),
                "seam_overlaps": int(seam_overlaps),
                "exact_duplicates": int(exact_dups),
                "mean_aggregated": int(mean_aggs),
                "regime_conflicts": int(regime_conflicts),
                "negative_voltage_events": {
                    "count": int(neg_count),
                    "preview": neg_preview,
                    "raw_count": int(neg_raw_count),
                    "raw_preview": neg_raw_preview,
                    "modified_by_dedup_count": int(neg_modified),
                    "note": neg_note,
                },
                "max_dup_abs_diff_by_col": max_dup_diffs,
                "dup_events_preview": dup_events_preview,
                "time_h_range": [float(frames[0]["time_h"].iloc[0]), float(frames[-1]["time_h"].iloc[-1])],
                "dt_s_min_med_max": [
                    float(all_dt_s.min()),
                    float(np.median(all_dt_s)),
                    float(all_dt_s.max()),
                ],
                "voltage_v_min_mean_std_max": [
                    float(all_v.min()),
                    float(all_v.mean()),
                    float(all_v.std()),
                    float(all_v.max()),
                ],
                "current_a_min_mean_std_max": [
                    float(all_i.min()),
                    float(all_i.mean()),
                    float(all_i.std()),
                    float(all_i.max()),
                ],
                "nonfinite_count": 0,
                "hourly_full_bins_per_segment": hourly_full_bins,
                "hourly_full_bins_total": int(sum(hourly_full_bins)),
                "hourly_tail_rows_per_segment": hourly_tail_rows,
                "hourly_unavailable_reasons": hourly_unavailable_reasons,
            }
        tr_end = ds_info["train"]["time_h_range"][1]
        va_start = ds_info["validation"]["time_h_range"][0]
        ds_info["train_val_gap_h"] = float(va_start - tr_end)
        summary["datasets"][ds] = ds_info
    return summary
