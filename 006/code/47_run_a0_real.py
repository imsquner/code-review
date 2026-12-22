"""test33 A0 精简真实数据诊断运行器（复用 002 科学计算核心，零修改冻结基线）。

相对 002 离线版的 3 处实测数据适配：
1. compare_scales_real：原始微秒/秒级抖动只标 `source_bands` 为"非等间隔"，保留重采样后等距 `bands`；
2. conditions_real：`repeated_current` 仅保留 Top-20 高频值，避免真实浮点电流撑爆 JSON；
3. summarize_dataset_real：并列输出 S3 严格逐段重置窗口（含/不含 27h 预热）与 S2/S4 完整小时箱索引诊断。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg

CODE_DIR = Path(__file__).resolve().parent


def _load_local(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载模块: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_core_modules() -> dict[str, Any]:
    main_mod = _load_local("test33_002_main", CODE_DIR / "00_main.py")
    return main_mod.load_modules()


def load_analysis_config(modules: dict[str, Any] | None = None) -> dict[str, Any]:
    mods = modules if modules is not None else load_core_modules()
    analysis_cfg, _, _ = mods["analysis_config"].load()
    return dict(analysis_cfg)


def _weighted_var(values: np.ndarray, weights: np.ndarray) -> float:
    if values.size == 0 or np.ptp(values) == 0.0:
        return 0.0
    w_sum = float(np.sum(weights))
    if not np.isfinite(w_sum) or w_sum <= 0.0:
        raise ValueError("加权方差权重非法")
    w = weights / w_sum
    mu = float(np.sum(w * values))
    return float(np.sum(w * (values - mu) ** 2))


def _weighted_slope(times: np.ndarray, values: np.ndarray, weights: np.ndarray) -> float | None:
    if times.size < 2:
        return None
    w_sum = float(np.sum(weights))
    if not np.isfinite(w_sum) or w_sum <= 0.0:
        raise ValueError("加权斜率权重非法")
    w = weights / w_sum
    t_mu = float(np.sum(w * times))
    v_mu = float(np.sum(w * values))
    dt = times - t_mu
    denom = float(np.sum(w * dt * dt))
    if not np.isfinite(denom) or denom <= 0.0:
        return None
    return float(np.sum(w * dt * (values - v_mu)) / denom)


def _weighted_quantiles(values: np.ndarray, weights: np.ndarray, qs: tuple[float, ...]) -> list[float]:
    order = np.argsort(values, kind="mergesort")
    v_sorted = values[order]
    w_sorted = weights[order]
    cdf = np.cumsum(w_sorted) / float(np.sum(w_sorted))
    return [float(np.interp(q, cdf, v_sorted)) for q in qs]


def _weighted_desc(values: np.ndarray, weights: np.ndarray) -> dict[str, Any]:
    w_sum = float(np.sum(weights))
    if values.size == 0 or not np.isfinite(w_sum) or w_sum <= 0.0:
        raise ValueError("时间加权描述统计输入非法")
    w = weights / w_sum
    mu = float(np.sum(w * values))
    var = 0.0 if np.ptp(values) == 0.0 else float(np.sum(w * (values - mu) ** 2))
    q25, med, q75 = _weighted_quantiles(values, weights, (0.25, 0.5, 0.75))
    return {
        "count": int(values.size),
        "weight_total_h": w_sum,
        "mean": mu,
        "std": float(np.sqrt(max(0.0, var))),
        "min": float(values.min()),
        "q25": q25,
        "median": med,
        "q75": q75,
        "max": float(values.max()),
    }


def _time_weighted_segment_summary(frame: pd.DataFrame) -> dict[str, Any]:
    times = frame["time_h"].to_numpy(dtype=np.float64)
    dt_h = np.diff(times)
    if dt_h.size == 0 or not np.all(np.isfinite(dt_h)) or np.any(dt_h <= 0.0):
        raise ValueError("时间加权统计观测间隔非法")
    dt_s = dt_h * 3600.0
    median_dt_s = float(np.median(dt_s))
    burst_threshold_s = float(min(5.0, 0.5 * median_dt_s))
    burst_mask = dt_s < burst_threshold_s
    v_tail = frame["voltage_v"].iloc[1:].to_numpy(dtype=np.float64)
    i_tail = frame["current"].iloc[1:].to_numpy(dtype=np.float64)
    total_h = float(np.sum(dt_h))
    burst_h = float(np.sum(dt_h[burst_mask])) if np.any(burst_mask) else 0.0
    return {
        "weighting": "backward_dt_hours_rows_1_to_end",
        "voltage_v": _weighted_desc(v_tail, dt_h),
        "current": _weighted_desc(i_tail, dt_h),
        "burst_sampling": {
            "median_dt_s": median_dt_s,
            "burst_threshold_s": burst_threshold_s,
            "burst_rule": "dt_s < min(5.0, 0.5 * median_dt_s)",
            "burst_rows": int(np.sum(burst_mask)),
            "total_intervals": int(dt_h.size),
            "burst_row_share": float(np.mean(burst_mask)),
            "burst_duration_h": burst_h,
            "total_duration_h": total_h,
            "burst_time_share": float(burst_h / total_h) if total_h > 0.0 else 0.0,
            "burst_voltage_mean_v": float(np.mean(v_tail[burst_mask])) if np.any(burst_mask) else None,
            "non_burst_voltage_mean_v": float(np.mean(v_tail[~burst_mask])) if np.any(~burst_mask) else None,
        },
    }


def conditions_real(
    frame: pd.DataFrame,
    channels: list[str],
    base_conditions_fn: Any,
    *,
    top_k: int = 20,
) -> dict[str, Any]:
    result = dict(base_conditions_fn(frame, channels))
    raw_repeated = result.get("repeated_current", {})
    total_unique = len(raw_repeated)
    top_items = sorted(raw_repeated.items(), key=lambda kv: (-kv[1]["count"], kv[0]))[:top_k]
    result["repeated_current"] = dict(top_items)
    result["repeated_current_total_unique"] = int(total_unique)
    return result


def compare_scales_real(
    frame: pd.DataFrame,
    config: dict[str, Any],
    channels: list[str],
    aggregate: Any,
    spectrum_fn: Any,
    conditions_fn: Any,
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    span = config["welch_hours"]
    for minutes in config["minutes"]:
        sampled, info = aggregate(frame, minutes, channels)
        if sampled is None or len(sampled) < 3:
            results[str(minutes)] = dict(info, unavailable=info.get("reason", "完整采样箱不足"))
            continue
        bins = sampled.iloc[1:]
        raw = frame.iloc[1 : 1 + int(bins.samples.sum())]
        end_idx = len(raw) + 1
        interval = np.diff(frame.time_h.iloc[:end_idx].to_numpy(dtype=np.float64))
        step = float(interval.mean())
        uniform = bool(np.allclose(interval, step, rtol=1e-8, atol=1e-12))
        if end_idx < len(frame) and float(frame.time_h.iloc[end_idx - 1]) < float(bins.time_h.iloc[-1]):
            edge_times = frame.time_h.iloc[: min(len(frame), end_idx + 1)].to_numpy(dtype=np.float64)
        else:
            edge_times = frame.time_h.iloc[:end_idx].to_numpy(dtype=np.float64)
        sparse = bool(np.diff(edge_times).max() > minutes / 60.0 + 1e-12)
        source = raw.voltage_v.to_numpy(dtype=np.float64)
        source_times = raw.time_h.to_numpy(dtype=np.float64)
        target = bins.voltage_v.to_numpy(dtype=np.float64)
        bin_times = bins.time_h.to_numpy(dtype=np.float64)
        counts = bins.samples.to_numpy(dtype=np.int64)
        dt_raw = np.diff(frame.time_h.iloc[:end_idx].to_numpy(dtype=np.float64))
        if dt_raw.size != source.size or not np.all(np.isfinite(dt_raw)) or np.any(dt_raw <= 0.0):
            raise ValueError("多尺度时间加权间隔异常")
        b_idx = np.repeat(np.arange(len(counts)), counts)
        bin_dt = np.bincount(b_idx, weights=dt_raw, minlength=len(counts))
        v_bins_tw = np.bincount(b_idx, weights=dt_raw * source, minlength=len(counts)) / bin_dt

        var_raw_tw = _weighted_var(source, dt_raw)
        var_bin_tw = _weighted_var(v_bins_tw, bin_dt)
        if var_raw_tw > 0.0:
            if var_bin_tw > var_raw_tw * (1.0 + 1e-9) + 1e-15:
                raise ValueError(f"双边时间加权方差比越界: scale={minutes}m {var_bin_tw} > {var_raw_tw}")
            vr_tw = None if sparse else min(1.0, float(var_bin_tw / var_raw_tw))
        else:
            vr_tw = None

        w_bin = np.repeat(1.0 / counts, counts)
        var_raw_bin_w = _weighted_var(source, w_bin)
        var_bin_row = 0.0 if np.ptp(target) == 0.0 else float(target.var())
        if var_raw_bin_w > 0.0:
            if var_bin_row > var_raw_bin_w * (1.0 + 1e-9) + 1e-15:
                raise ValueError(f"箱等权方差比越界: scale={minutes}m {var_bin_row} > {var_raw_bin_w}")
            vr_bin_w = None if sparse else min(1.0, float(var_bin_row / var_raw_bin_w))
        else:
            vr_bin_w = None

        var_raw_sample = float(source.var()) if np.ptp(source) else 0.0
        vr_sample = float(var_bin_row / var_raw_sample) if (var_raw_sample and not sparse) else None

        if sparse:
            source_bands: dict[str, Any] = {"unavailable": "稀疏采样"}
            bands: dict[str, Any] = {"unavailable": "稀疏采样"}
        else:
            source_bands = spectrum_fn(source, step, span) if uniform else {"unavailable": "非等间隔"}
            bands = spectrum_fn(target, minutes / 60.0, span)
        peak_label = float(bins.time_h.iloc[int(target.argmax())])
        source_peak = float(raw.time_h.iloc[int(source.argmax())])
        source_bin = int(np.searchsorted(counts.cumsum(), int(source.argmax()), side="right"))
        source_label = float(bins.time_h.iloc[source_bin])
        diff_row_vs_tw = np.abs(target - v_bins_tw)
        info = dict(info)
        info.update(
            count=int(len(bins)),
            variance_ratio=vr_tw,
            variance_ratio_basis="time_weighted_dual_dt",
            bin_weighted_variance_ratio=vr_bin_w,
            sample_weighted_variance_ratio=vr_sample,
            range_v=float(np.ptp(target)),
            source_range_v=float(np.ptp(source)),
            peak_shift_h=peak_label - source_peak,
            peak_right_h=peak_label,
            source_peak_h=source_peak,
            source_peak_right_h=source_label,
            peak_right_shift_h=peak_label - source_label,
            peak_basis="首次最大值，箱均值右标减原始时刻，另列双方右标差",
            delta_std=float(np.diff(target).std()),
            source_delta_std=float(np.diff(source).std()),
            slope=_weighted_slope(bin_times, v_bins_tw, bin_dt),
            source_slope=_weighted_slope(source_times, source, dt_raw),
            slope_basis="time_weighted_dual_dt",
            row_mean_bin_slope=float(np.polyfit(bin_times, target, 1)[0]),
            bin_weighted_source_slope=_weighted_slope(source_times, source, w_bin),
            sample_weighted_source_slope=float(np.polyfit(source_times, source, 1)[0]),
            row_mean_vs_time_weighted_max_abs_diff_v=float(np.max(diff_row_vs_tw)),
            row_mean_vs_time_weighted_mean_abs_diff_v=float(np.mean(diff_row_vs_tw)),
            bands=bands,
            source_bands=source_bands,
            sparse=sparse,
            coverage_h=float(len(bins) * minutes / 60.0),
            source_conditions=conditions_fn(raw, channels),
            conditions=conditions_fn(bins, channels),
        )
        if sparse or not var_raw_tw:
            info["ratio_reason"] = "稀疏采样" if sparse else "原始电压恒定"
        results[str(minutes)] = info
    return results


def _cumulative_carry_diagnostic(
    hourly: list[pd.DataFrame],
    config: dict[str, Any],
) -> dict[str, Any]:
    """在同一划分内沿连续相邻段群的完整小时箱索引计算跨段 DEMA5/EMA9 诊断（缺段必断，不声称零停机）。"""
    ordered = sorted(hourly, key=lambda h: int(h["segment_id"].iloc[0]))
    runs: list[list[pd.DataFrame]] = [[ordered[0]]]
    discontinuity_breaks: list[list[int]] = []
    for hour in ordered[1:]:
        prev_seg = int(runs[-1][-1]["segment_id"].iloc[-1])
        cur_seg = int(hour["segment_id"].iloc[0])
        if cur_seg == prev_seg + 1:
            runs[-1].append(hour)
        else:
            discontinuity_breaks.append([prev_seg, cur_seg])
            runs.append([hour])

    warmup = int(config["warmup"])
    lookback = int(config["lookback"])
    horizons = [int(h) for h in config["horizons"]]

    seam_coordinate_gaps_h: list[dict[str, Any]] = []
    restart_transient: list[dict[str, Any]] = []
    blocks_out: list[dict[str, Any]] = []
    win_totals = {
        h: {
            "origins": 0,
            "within_segment_origins": 0,
            "seam_crossing_origins": 0,
            "nonoverlap_per_block": 0,
            "within_segment_nonoverlap": 0,
        }
        for h in horizons
    }
    total_hours = 0
    total_warmed = 0
    all_segs: list[int] = []

    for run in runs:
        run_segs = [int(h["segment_id"].iloc[0]) for h in run]
        all_segs.extend(run_segs)
        joined = pd.concat(run, ignore_index=True)
        n = len(joined)
        total_hours += n
        total_warmed += max(0, n - warmup)
        seg_ids = joined["segment_id"].to_numpy(dtype=np.int64)

        v = joined["voltage_v"]
        first = v.ewm(span=config["span_input"], adjust=False).mean()
        dema5 = 2.0 * first - first.ewm(span=config["span_input"], adjust=False).mean()
        ema9 = v.ewm(span=config["span_anchor"], adjust=False).mean()
        deviation = (dema5 - ema9).to_numpy(dtype=np.float64)

        for left, right in zip(run, run[1:]):
            left_last = float(left["time_h"].iloc[-1])
            right_first = float(right["time_h"].iloc[0])
            seam_coordinate_gaps_h.append({
                "left_segment": int(left["segment_id"].iloc[-1]),
                "right_segment": int(right["segment_id"].iloc[0]),
                "left_last_h": left_last,
                "right_first_h": right_first,
                "gap_h": float(right_first - left_last),
            })

        run_restart: list[dict[str, Any]] = []
        for seg_id in run_segs[1:]:
            idx = np.flatnonzero(seg_ids == seg_id)
            seg_abs_dev = np.abs(deviation[idx])
            per_h: dict[str, Any] = {}
            for h in config["recovery_hours"]:
                if len(seg_abs_dev) >= h:
                    win = seg_abs_dev[:h]
                    per_h[str(h)] = {
                        "count": int(h),
                        "mean_abs_deviation_v": float(win.mean()),
                        "max_abs_deviation_v": float(win.max()),
                    }
                else:
                    per_h[str(h)] = {"count": int(len(seg_abs_dev)), "unavailable": "覆盖不足"}
            entry = {
                "segment": int(seg_id),
                "hours_available": int(len(idx)),
                "post_restart_deviation": per_h,
            }
            run_restart.append(entry)
            restart_transient.append(entry)

        run_windows: list[dict[str, Any]] = []
        for horizon in horizons:
            first_origin = warmup + lookback - 1
            last_origin = n - horizon - 1
            total_origins = max(0, last_origin - first_origin + 1)
            within_seg = 0
            seam_crossing = 0
            within_by_seg: dict[int, int] = {}
            for origin in range(first_origin, last_origin + 1):
                span_segs = seg_ids[origin - lookback + 1 : origin + horizon + 1]
                if span_segs[0] == span_segs[-1]:
                    within_seg += 1
                    seg_key = int(span_segs[0])
                    within_by_seg[seg_key] = within_by_seg.get(seg_key, 0) + 1
                else:
                    seam_crossing += 1
            nonoverlap = int((total_origins + horizon - 1) // horizon) if total_origins else 0
            within_nonoverlap = sum((cnt + horizon - 1) // horizon for cnt in within_by_seg.values())
            win_totals[horizon]["origins"] += total_origins
            win_totals[horizon]["within_segment_origins"] += within_seg
            win_totals[horizon]["seam_crossing_origins"] += seam_crossing
            win_totals[horizon]["nonoverlap_per_block"] += nonoverlap
            win_totals[horizon]["within_segment_nonoverlap"] += within_nonoverlap
            run_windows.append({
                "horizon": int(horizon),
                "total_hours": int(n),
                "warmed_rows": int(max(0, n - warmup)),
                "origins": int(total_origins),
                "within_segment_origins": int(within_seg),
                "seam_crossing_origins": int(seam_crossing),
                "nonoverlap_per_block": int(nonoverlap),
                "within_segment_nonoverlap": int(within_nonoverlap),
            })

        blocks_out.append({
            "segments": run_segs,
            "total_full_hours": int(n),
            "restart_transient": run_restart,
            "windows": run_windows,
        })

    windows = []
    for horizon in horizons:
        s3_single_seg_nonoverlap = 0
        for hour in ordered:
            seg_valid = max(0, len(hour) - warmup - lookback - horizon + 1)
            s3_single_seg_nonoverlap += (seg_valid + horizon - 1) // horizon if seg_valid else 0
        t = win_totals[horizon]
        windows.append({
            "horizon": int(horizon),
            "total_hours": int(total_hours),
            "warmed_rows": int(total_warmed),
            "origins": int(t["origins"]),
            "within_segment_origins": int(t["within_segment_origins"]),
            "seam_crossing_origins": int(t["seam_crossing_origins"]),
            "nonoverlap_per_block": int(t["nonoverlap_per_block"]),
            "within_segment_nonoverlap": int(t["within_segment_nonoverlap"]),
            "s3_reset_single_segment_nonoverlap": int(s3_single_seg_nonoverlap),
            "nonoverlap_basis": "cumulative_block_nonoverlap_not_pure_single_segment",
            "within_segment_note": "S2 续态下段内起点与非重叠块仍使用跨缝延续的 DEMA5/EMA9 状态；严格逐段独立预热见 s3_reset_single_segment_nonoverlap",
        })

    return {
        "coordinate_type": "full_hour_bin_index_diagnostic_not_wall_clock",
        "downtime_h": None,
        "missing_segments_break_carry": True,
        "discontinuity_breaks": discontinuity_breaks,
        "seam_coordinate_gaps_h": seam_coordinate_gaps_h,
        "total_full_hours": int(total_hours),
        "cum_hour_range": [1, int(total_hours)] if len(blocks_out) == 1 else None,
        "block_hour_lengths": [int(b["total_full_hours"]) for b in blocks_out],
        "segments": all_segs,
        "blocks": blocks_out,
        "restart_transient": restart_transient,
        "windows": windows,
    }


def summarize_dataset_real(
    modules: dict[str, Any],
    frames: list[pd.DataFrame],
    spec: dict[str, Any],
    config: dict[str, Any],
    reference: tuple[Any, ...],
    *,
    cleaning_logs: list[dict[str, Any]] | None = None,
    progress=None,
) -> dict[str, Any]:
    channels = spec["channels"]
    aggregate = modules["resampling"].aggregate
    spectrum_fn = modules["sampling_scales"].spectrum
    base_conditions = modules["operating_conditions"].summarize
    cond_fn = lambda f, ch: conditions_real(f, ch, base_conditions)

    if not frames:
        raise ValueError("无可用连续段")
    modules["assertions"].check_segments(frames, reference[0], str(frames[0]["split"].iloc[0]))
    def analyze_segment(frame, detail):
        view = modules["safe_views"].transform(frame, reference)
        return dict(
            dataset=str(frame["dataset_id"].iloc[0]),
            split=str(frame["split"].iloc[0]),
            segment=int(frame["segment_id"].iloc[0]),
            hour_check=detail,
            statistics_weighting="sample_equal_weighted",
            statistics=modules["basic_statistics"].summarize(view, [*channels, "relative_pct", "standardized"]),
            time_weighted_statistics=_time_weighted_segment_summary(frame),
            conditions=cond_fn(frame, channels),
            scales=compare_scales_real(frame, config, channels, aggregate, spectrum_fn, cond_fn),
        )

    segments, hourly, missing = [], [], []
    for position, frame in enumerate(frames, 1):
        hour, detail = aggregate(frame, 60, channels)
        if hour is None or len(hour) < 2:
            missing.append(int(frame["segment_id"].iloc[0]))
        else:
            hourly.append(hour.iloc[1:].copy())
        if progress is None:
            segments.append(analyze_segment(frame, detail))
        else:
            dataset_split = f"{frame['dataset_id'].iloc[0]}_{frame['split'].iloc[0]}"
            segment_id = int(frame["segment_id"].iloc[0])
            label = f"{dataset_split} 第 {position}/{len(frames)} 段（seg{segment_id:02d}）"
            segments.append(progress.run_segment(
                f"{dataset_split}_seg{segment_id:02d}", label, lambda: analyze_segment(frame, detail)
            ))

    if progress is not None:
        progress.show(f"{dataset_split} 汇总滤波、窗口和重启统计")
    effects, windows = [], []
    for hour in hourly:
        filtered = modules["filter_views"].derive([hour], config, carry=False)
        effects.extend(modules["filter_effects"].summarize(filtered, spectrum_fn, config["welch_hours"]))
        seg_windows = modules["window_feasibility"].count(filtered, config)
        for item in seg_windows:
            h = int(item["horizon"])
            item["full_hours"] = int(len(hour))
            item["origins_no_warmup"] = int(max(0, len(hour) - int(config["lookback"]) - h + 1))
        windows.extend(seg_windows)

    recovery = []
    for item in modules["recovery"].compare(frames, config["recovery_hours"], channels):
        enriched = dict(item)
        enriched["time_reference"] = "本段首条观测"
        enriched["instant_baseline"] = "上段末条观测"
        enriched["window_baseline"] = "上段最后一小时均值"
        recovery.append(enriched)

    regime_conflicts: list[dict[str, Any]] = []
    neg_voltage_events: list[dict[str, Any]] = []
    for log_item in cleaning_logs or ():
        seg_id = int(log_item["segment_id"])
        for ev in log_item.get("events", ()):
            if ev.get("regime_conflict"):
                regime_conflicts.append({"segment_id": seg_id, **ev})
        neg = log_item.get("negative_voltage_events")
        if neg and (int(neg.get("raw_count", neg.get("count", 0))) > 0 or int(neg.get("count", 0)) > 0):
            neg_voltage_events.append({"segment_id": seg_id, **neg})

    restart_marks = []
    for hour in hourly:
        seg_id = int(hour.segment_id.iloc[0])
        if seg_id > 1:
            marked = hour.time_h.iloc[: config["warmup"]].tolist()
            restart_marks.append({
                "segment": seg_id,
                "marked_hours": marked,
                "note": f"段内独立冷启动前 {len(marked)} 个完整小时标记（不继承跨划分状态）",
            })

    report: dict[str, Any] = dict(
        segments=segments,
        scope="descriptive_train_reference",
        continuity=modules["continuity"].summarize(frames),
        recovery=recovery,
        reset=dict(effects=effects, windows=windows, missing_segments=missing),
        restart=restart_marks,
        data_anomalies={
            "regime_conflicts": regime_conflicts,
            "negative_voltage_events": neg_voltage_events,
        },
    )
    if len(hourly) > 1:
        report["cumulative_carry_diagnostic"] = _cumulative_carry_diagnostic(hourly, config)
    else:
        report["cumulative_carry_diagnostic"] = {
            "unavailable": "单段序列无需跨段累计诊断",
            "coordinate_type": "full_hour_bin_index_diagnostic_not_wall_clock",
            "downtime_h": None,
            "missing_segments_break_carry": True,
            "discontinuity_breaks": [],
        }
    return report


def _validate_report_consistency(reports: dict[str, Any]) -> None:
    expected = {"FC1", "FC2", "FC3"}
    for split in ("train", "validation"):
        if set(reports.get(split, {})) != expected:
            raise ValueError(f"报告缺失数据集: split={split}, actual={sorted(reports.get(split, {}))}")
        for ds in expected:
            for seg in reports[split][ds].get("segments", ()):
                seg_id = seg.get("segment")
                for scale_key, scale in seg.get("scales", {}).items():
                    for field in ("variance_ratio", "bin_weighted_variance_ratio"):
                        val = scale.get(field)
                        if val is not None and not (0.0 <= float(val) <= 1.0 + 1e-9):
                            raise ValueError(
                                f"方差比越界: {ds}/{split}/seg{seg_id}/{scale_key}m {field}={val}"
                            )
            cum = reports[split][ds].get("cumulative_carry_diagnostic", {})
            for w in cum.get("windows", ()):
                if w["origins"] != w["within_segment_origins"] + w["seam_crossing_origins"]:
                    raise ValueError(f"S2 起点分解不一致: {ds}/{split}/P{w['horizon']}")
                if (w["within_segment_origins"] > 0) != (w["within_segment_nonoverlap"] > 0):
                    raise ValueError(f"S2 段内起点与非重叠块矛盾: {ds}/{split}/P{w['horizon']}")
                if w["nonoverlap_per_block"] < w["within_segment_nonoverlap"]:
                    raise ValueError(f"S2 块级非重叠数小于段内非重叠数: {ds}/{split}/P{w['horizon']}")


def _render_summary_md(
    reports: dict[str, Any],
    cleaning_log: dict[str, Any],
    comp_tables: dict[str, pd.DataFrame],
) -> str:
    meta = reports.get("metadata", {})
    scope = meta.get("input_scope", {})
    is_full = scope.get("mode") == "full_22_safe_dev_copies"
    if is_full:
        lines = [
            "# test33 A0 三数据集真实 `raw` 基础诊断摘要（完整 22 份 Stage 3B 安全副本）",
            "",
            f"> 输入范围：`full_22_safe_dev_copies` | 文件数：`{scope.get('file_count')}` | 总原始行数：`{scope.get('total_raw_rows')}`",
            "",
        ]
    else:
        lines = [
            "# test33 A0 三数据集真实 `raw` 基础诊断摘要 [审阅切片验收产物 · 非完整 22 份正式结果]",
            "",
            f"> **[审阅切片验收产物 · 非完整 22 份正式结果]** 输入范围：`{scope.get('mode', 'review_slice')}` | "
            f"文件数：`{scope.get('file_count')}` | 总原始行数：`{scope.get('total_raw_rows')}`",
            *(
                [f"> 切片说明：{scope['slice_notice']}"]
                if scope.get("slice_notice")
                else []
            ),
            "",
        ]
    lines.append("## 1. 清洗留痕汇总")
    for ds in ("FC1", "FC2", "FC3"):
        for split in ("train", "validation"):
            logs = cleaning_log[ds][split]
            raw_r = sum(x["raw_rows"] for x in logs)
            cln_r = sum(x["clean_rows"] for x in logs)
            dups = sum(x["duplicate_groups"] for x in logs)
            seams = sum(x["seam_overlaps"] for x in logs)
            conflicts = sum(x.get("regime_conflicts", 0) for x in logs)
            neg_cnt = sum(x.get("negative_voltage_events", {}).get("count", 0) for x in logs)
            neg_raw = sum(x.get("negative_voltage_events", {}).get("raw_count", 0) for x in logs)
            lines.append(
                f"- `{ds}/{split}`: raw={raw_r}, clean={cln_r}, removed={raw_r - cln_r}, "
                f"dup_groups={dups}, seam_overlaps={seams}, regime_conflicts={conflicts}, "
                f"neg_voltage(clean/raw)={neg_cnt}/{neg_raw}"
            )
    lines.append("")
    lines.append("## 1b. 同刻 (dt=0) 工况冲突处置")
    any_conflict = False
    for ds in ("FC1", "FC2", "FC3"):
        for split in ("train", "validation"):
            for ev in reports[split][ds].get("data_anomalies", {}).get("regime_conflicts", []):
                any_conflict = True
                raw_desc = "; ".join(
                    "({sf}:{sr} t={t:.6f}h {vals})".format(
                        sf=r["source_file"],
                        sr=r["source_row"],
                        t=r["time_h"],
                        vals=" ".join(
                            f"{k}={v}" for k, v in r.items() if k not in ("source_file", "source_row", "time_h", "raw_time")
                        ),
                    )
                    for r in ev.get("raw_rows_verbatim", [])
                )
                resolved_desc = " ".join(f"{k}={v}" for k, v in ev.get("resolved_values", {}).items())
                ch_desc = ",".join(ev.get("conflict_channels", []))
                sev = ev.get("conflict_severity")
                sev_desc = f" severity={sev:.2f}" if sev is not None else ""
                lines.append(
                    f"- `{ds}/{split}/seg{ev['segment_id']}` t={ev['time_h']:.6f}h action=`{ev['action']}`"
                    + (f" channels=[{ch_desc}]" if ch_desc else "")
                    + sev_desc
                    + f" | raw=[{raw_desc}] -> kept=[{resolved_desc}]"
                )
    if not any_conflict:
        lines.append("- 无同刻工况冲突。")
    lines.append("")
    lines.append("## 1c. 负电压观测记录")
    any_neg = False
    for ds in ("FC1", "FC2", "FC3"):
        for split in ("train", "validation"):
            for neg in reports[split][ds].get("data_anomalies", {}).get("negative_voltage_events", []):
                any_neg = True
                preview_desc = "; ".join(
                    f"{r['source_file']}:{r['source_row']} t={r['time_h']:.6f}h V={r['voltage_v']} I={r['current']}"
                    for r in neg.get("raw_preview", neg.get("preview", []))[:3]
                )
                lines.append(
                    f"- `{ds}/{split}/seg{neg['segment_id']}` clean_count={neg['count']} raw_count={neg['raw_count']} "
                    f"modified_by_dedup={neg['modified_by_dedup_count']}（{neg['note']}）| {preview_desc}"
                )
    if not any_neg:
        lines.append("- 无负电压观测。")
    lines.append("")
    lines.append("## 1d. 突发高频采样与首行参考基准（`safe_views.fit`）")
    lines.append("> 冻结 `16_basic_statistics.py` 描述统计为 `sample_equal_weighted`（按样本行等权）；下表 `burst` 汇总全部 `train` 段，`V_mean/V_std` 仅列首段示例（全段明细见 `a0_real_report.json`），突发规则为 `dt < min(5.0, 0.5*median_dt_s)`。")
    ref_map = meta.get("train_reference_first_row", {})
    for ds in ("FC1", "FC2", "FC3"):
        segs = reports["train"][ds].get("segments", [])
        b_rows = sum(s["time_weighted_statistics"]["burst_sampling"]["burst_rows"] for s in segs)
        b_total = sum(s["time_weighted_statistics"]["burst_sampling"]["total_intervals"] for s in segs)
        b_dur = sum(s["time_weighted_statistics"]["burst_sampling"]["burst_duration_h"] for s in segs)
        t_dur = sum(s["time_weighted_statistics"]["burst_sampling"]["total_duration_h"] for s in segs)
        b_row_pct = (100.0 * b_rows / b_total) if b_total else 0.0
        b_time_pct = (100.0 * b_dur / t_dur) if t_dur > 0 else 0.0
        seg0 = segs[0]
        sw_v = seg0["statistics"]["voltage_v"]
        tw_v = seg0["time_weighted_statistics"]["voltage_v"]
        r0 = ref_map.get(ds, {})
        ocv_flag = " ⚠️ 近零电流开路/OCV 态，relative_pct 相对满载运行电压存在系统性偏置" if r0.get("near_zero_current_ocv_like") else ""
        lines.append(
            f"- `{ds}` train: burst={b_rows}/{b_total} 行 ({b_row_pct:.2f}%), "
            f"burst_dur={b_dur:.4f}/{t_dur:.2f} h ({b_time_pct:.3f}%) | "
            f"seg{seg0['segment']} V_mean(sample/time)={sw_v['mean']:.4f}/{tw_v['mean']:.4f} V, "
            f"V_std(sample/time)={sw_v['std']:.4f}/{tw_v['std']:.4f} V | "
            f"first_row=(t={r0.get('time_h', 0.0):.4f}h, V0={r0.get('voltage_v', 0.0):.4f}V, I0={r0.get('current_a', 0.0):.4f}A){ocv_flag}"
        )
    lines.append("")
    lines.append("## 2. 窗口可行性（1 h 协议：H=24, P={3,6,12}, warmup=27）")
    for split in ("train", "validation"):
        lines.append(f"### {split}")
        for ds in ("FC1", "FC2", "FC3"):
            rep = reports[split][ds]
            w_s3 = rep["reset"]["windows"]
            missing_segs = rep["reset"].get("missing_segments", [])
            if w_s3:
                by_h: dict[int, tuple[int, int]] = {}
                for w in w_s3:
                    h = int(w["horizon"])
                    o_w, o_nw = by_h.get(h, (0, 0))
                    by_h[h] = (o_w + int(w["origins"]), o_nw + int(w["origins_no_warmup"]))
                parts = [f"P{h}: warmup={o_w} / no_warmup={o_nw}" for h, (o_w, o_nw) in sorted(by_h.items())]
                line = f"- `{ds}` S3 逐段重置: " + "; ".join(parts)
            else:
                reason_by_seg = {
                    int(s["segment"]): s.get("hour_check", {}).get("reason", "完整小时箱不足")
                    for s in rep.get("segments", ())
                    if int(s["segment"]) in missing_segs
                }
                miss_desc = ", ".join(
                    f"seg{seg}({reason_by_seg.get(int(seg), '完整小时箱不足')})" for seg in missing_segs
                ) or "无有效窗口"
                line = f"- `{ds}` S3 逐段重置: 无有效完整小时段（missing_segments={miss_desc}）"
            cum = rep["cumulative_carry_diagnostic"]
            if "windows" in cum:
                c_parts = [
                    f"P{w['horizon']}={w['origins']}(内{w['within_segment_origins']}/跨{w['seam_crossing_origins']}, 段内非重叠{w['within_segment_nonoverlap']}/块级{w['nonoverlap_per_block']})"
                    for w in cum["windows"]
                ]
                line += " | S2 完整小时箱索引诊断: " + ", ".join(c_parts)
            lines.append(line)
        lines.append("")
    if is_full and meta.get("native_median_dt_s"):
        dt_map = meta["native_median_dt_s"]
        dt_label = "train 原生中位步长"
    else:
        dt_map = meta.get("observed_median_dt_s", {})
        dt_label = "train 审阅切片观测中位步长（非完整原生步长）"
    dt_desc = ", ".join(f"{ds}={dt_map[ds]:.3f} s" for ds in ("FC1", "FC2", "FC3") if ds in dt_map)
    lines.append("## 3. 跨数据集无量纲方差比（train / validation · 双边时间加权主口径）")
    lines.append(
        "> 注：主表/主图 `variance_ratio` 采用**双边时间加权（`time_weighted_dual_dt`）**，即原始方差/斜率与各尺度箱均值均按后向 `dt` 加权，"
        "确保**各尺度内**原始序列与重采样箱共享同一后向 `dt` 时间测度与覆盖分母（各尺度仍对齐自身完整箱前缀，受尾部未满箱影响上限略有差异；非嵌套尺度不作跨尺度单调性保证）"
        + (f"（{dt_label}：{dt_desc}）" if dt_desc else "")
        + "。同时在下方与 JSON 中并列保留 `bin_weighted`（冻结 `11_resampling.py` 行均值箱）与旧式 `sample_weighted` 对照（`range_v`/`peak_*`/`delta_std`/`bands` 仍基于冻结 `11_resampling.py` 行均值箱）。"
    )
    lines.append("")
    for split in ("train", "validation"):
        lines.append(f"### {split}")
        lines.append(comp_tables[split].to_string(index=False))
        lines.append("")
    for split in ("train", "validation"):
        lines.append(f"### 60 min 三口径方差比与斜率对照（{split}；`source_slope` 见 `a0_real_report.json`）")
        lines.append("| dataset | seg | vr_time_weighted | vr_bin_weighted | vr_sample_weighted | slope_tw (V/h) | row_mean_bin_slope (V/h) | max_abs_diff_row_vs_tw (V) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for ds in ("FC1", "FC2", "FC3"):
            for seg in reports[split][ds].get("segments", []):
                sc = seg.get("scales", {}).get("60", {})
                if "unavailable" in sc or sc.get("variance_ratio") is None:
                    reason = sc.get("unavailable") or sc.get("ratio_reason") or "unavailable"
                    lines.append(f"| {ds} | {seg['segment']} | {reason} | - | - | - | - | - |")
                    continue
                fmt = lambda v, p=4: f"{v:.{p}f}" if v is not None else "None"
                fmte = lambda v: f"{v:+.3e}" if v is not None else "None"
                lines.append(
                    f"| {ds} | {seg['segment']} | {fmt(sc.get('variance_ratio'))} | "
                    f"{fmt(sc.get('bin_weighted_variance_ratio'))} | {fmt(sc.get('sample_weighted_variance_ratio'))} | "
                    f"{fmte(sc.get('slope'))} | {fmte(sc.get('row_mean_bin_slope'))} | "
                    f"{fmt(sc.get('row_mean_vs_time_weighted_max_abs_diff_v'), 5)} |"
                )
        lines.append("")
    return "\n".join(lines) + "\n"


def _median_dt_s(frames: list[pd.DataFrame]) -> float:
    return float(
        np.median(
            np.concatenate([np.diff(f["time_h"].to_numpy(dtype=np.float64)) * 3600.0 for f in frames])
        )
    )


def run_a0_real(
    safe_copy_dir: Path | str,
    output_dir: Path | str,
    *,
    allow_slice: bool = False,
) -> dict[str, Any]:
    out = Path(output_dir)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"禁止覆盖非空输出目录: {out}")

    tracker = _load_local("test33_49_progress", CODE_DIR / "49_run_progress.py")
    with tracker.RunProgress(out) as progress:
        return _run_with_progress(Path(safe_copy_dir), out, allow_slice, progress)


def _run_with_progress(safe_copy_dir: Path, out: Path, allow_slice: bool, progress) -> dict[str, Any]:
    progress.show("加载安全开发副本")
    loader = _load_local("test33_46_loader", CODE_DIR / "46_a0_real_loader.py")
    modules = load_core_modules()
    config = load_analysis_config(modules)
    loaded = loader.load_safe_dev_datasets(safe_copy_dir, allow_slice=allow_slice)
    input_scope = loaded["input_scope"]
    progress.prepare(safe_copy_dir, input_scope, config)
    is_full_22 = input_scope["mode"] == "full_22_safe_dev_copies"

    observed_median_dt_s = {ds: _median_dt_s(loaded["train"][ds]) for ds in ("FC1", "FC2", "FC3")}
    val_observed_median_dt_s = {ds: _median_dt_s(loaded["validation"][ds]) for ds in ("FC1", "FC2", "FC3")}
    dt_desc = ", ".join(f"{ds}={observed_median_dt_s[ds]:.3f} s" for ds in ("FC1", "FC2", "FC3"))
    dt_kind = "train 原生中位步长" if is_full_22 else "train 审阅切片观测中位步长（非完整原生步长）"

    references: dict[str, tuple[Any, ...]] = {}
    train_first_row_info: dict[str, dict[str, Any]] = {}
    for ds in ("FC1", "FC2", "FC3"):
        tr_frames = loaded["train"][ds]
        # 严格仅在 train 拟合参考统计量，validation 仅 transform
        references[ds] = modules["safe_views"].fit(pd.concat(tr_frames, ignore_index=True))
        r0 = tr_frames[0].iloc[0]
        i0 = float(r0["current"])
        train_first_row_info[ds] = {
            "segment_id": int(r0["segment_id"]),
            "source_file": str(r0["source_file"]),
            "source_row": int(r0["source_row"]),
            "time_h": float(r0["time_h"]),
            "voltage_v": float(r0["voltage_v"]),
            "current_a": i0,
            "train_mean_voltage_v": float(references[ds][2]),
            "train_std_voltage_v": float(references[ds][3]),
            "near_zero_current_ocv_like": bool(abs(i0) < 0.5),
        }

    reports: dict[str, Any] = {
        "metadata": {
            "input_scope": input_scope,
            "observed_median_dt_s": observed_median_dt_s,
            "validation_observed_median_dt_s": val_observed_median_dt_s,
            "native_median_dt_s": observed_median_dt_s if is_full_22 else None,
            "validation_native_median_dt_s": val_observed_median_dt_s if is_full_22 else None,
            "variance_ratio_basis": "time_weighted_dual_dt",
            "variance_ratio_note": (
                "主 variance_ratio 与多尺度 slope/source_slope 采用双边时间加权（time_weighted_dual_dt），"
                "确保各尺度内原始序列与重采样箱共享同一后向 dt 时间测度与覆盖分母（各尺度仍对齐自身完整箱前缀，非嵌套尺度不作跨尺度单调性保证）；"
                "并列保留 bin_weighted_variance_ratio（冻结 11_resampling.py 行均值箱）与旧式 sample_weighted_variance_ratio"
                f"；range_v/peak_*/delta_std/bands 仍基于冻结 11_resampling.py 行均值箱（{dt_kind}：{dt_desc}）。"
            ),
            "train_reference_first_row": train_first_row_info,
            "relative_pct_baseline_note": (
                "safe_views.fit 取各数据集 train 首条观测电压作 relative_pct 基准；"
                "若首行处于近零电流开路/OCV 态（如 FC3 I0≈0 A），relative_pct 相对满载电压存在系统性整体偏置。"
            ),
        },
        "train": {},
        "validation": {},
    }
    for ds in ("FC1", "FC2", "FC3"):
        spec = loader.DATASET_SPECS[ds]
        for split in ("train", "validation"):
            frames = loaded[split][ds]
            key = f"{ds}_{split}"
            report = progress.restore(key, key, len(frames))
            if report is None:
                progress.show(f"{key} 开始分析")
                report = summarize_dataset_real(
                    modules, frames, spec, config, references[ds],
                    cleaning_logs=loaded["cleaning_log"][ds][split],
                    progress=progress,
                )
                progress.save(key, report)
                progress.show(f"{key} 分析完成")
            reports[split][ds] = report

    progress.show("汇总三组数据，生成对照表和图")
    _validate_report_consistency(reports)

    comp_tables: dict[str, pd.DataFrame] = {}
    figs: dict[str, Any] = {}
    for split in ("train", "validation"):
        summary = modules["comparability"].compare(
            {ds: reports[split][ds]["segments"] for ds in ("FC1", "FC2", "FC3")},
            config,
        )
        table = modules["tables"].comparison(summary)
        comp_tables[split] = table
        fig = modules["figures"].variance_curve(table)
        scope_tag = "full_22_safe_dev_copies" if is_full_22 else "REVIEW SLICE (not full 22)"
        fig.suptitle(f"{split} · variance_ratio (time_weighted_dual_dt) · {scope_tag}", fontsize=9)
        figs[split] = fig

    # 先在内存中完成严格 JSON 序列化，避免 allow_nan=False 失败时遗留半成品文件
    cleaning_json = json.dumps(loaded["cleaning_log"], ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_json = json.dumps(reports, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    md = _render_summary_md(reports, loaded["cleaning_log"], comp_tables)

    progress.show("写出七份诊断结果")
    with TemporaryDirectory(dir=progress.root, prefix="export_") as directory:
        staging = Path(directory)
        for split in ("train", "validation"):
            comp_tables[split].to_csv(staging / f"{split}_comparability.csv", index=False)
            FigureCanvasAgg(figs[split])
            figs[split].savefig(staging / f"{split}_variance_curve.png", dpi=150)

        (staging / "cleaning_log.json").write_text(cleaning_json, encoding="utf-8")
        (staging / "a0_real_report.json").write_text(report_json, encoding="utf-8")
        (staging / "A0诊断摘要.md").write_text(md, encoding="utf-8")
        if out.exists():
            out.rmdir()
        staging.rename(out)
    return {
        "output_dir": str(out),
        "files": [
            "a0_real_report.json",
            "cleaning_log.json",
            "train_comparability.csv",
            "validation_comparability.csv",
            "train_variance_curve.png",
            "validation_variance_curve.png",
            "A0诊断摘要.md",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--health-check", action="store_true")
    mode.add_argument("--run-a0-real", action="store_true")
    parser.add_argument("--safe-copy-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--allow-slice", action="store_true", help="显式允许审阅切片（非完整 22 份正式副本）")
    args = parser.parse_args()

    if args.health_check:
        if args.output_dir is not None:
            parser.error("--health-check 不接受 --output-dir")
        loader = _load_local("test33_46_loader", CODE_DIR / "46_a0_real_loader.py")
        modules = load_core_modules()
        summary = loader.inspect_dev_copies_health(
            args.safe_copy_dir, modules["resampling"].aggregate, allow_slice=args.allow_slice
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))
        return 0

    if args.output_dir is None:
        parser.error("--run-a0-real 需要指定 --output-dir")
    result = run_a0_real(args.safe_copy_dir, args.output_dir, allow_slice=args.allow_slice)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
