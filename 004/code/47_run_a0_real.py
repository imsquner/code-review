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


def load_analysis_config() -> dict[str, Any]:
    cfg_path = CODE_DIR.parent / "configs/A0/analysis.json"
    return json.loads(cfg_path.read_text(encoding="utf-8"))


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
        target = bins.voltage_v.to_numpy(dtype=np.float64)
        variance = float(source.var()) if np.ptp(source) else 0.0
        if sparse:
            source_bands: dict[str, Any] = {"unavailable": "稀疏采样"}
            bands: dict[str, Any] = {"unavailable": "稀疏采样"}
        else:
            source_bands = spectrum_fn(source, step, span) if uniform else {"unavailable": "非等间隔"}
            bands = spectrum_fn(target, minutes / 60.0, span)
        peak_label = float(bins.time_h.iloc[int(target.argmax())])
        source_peak = float(raw.time_h.iloc[int(source.argmax())])
        source_bin = int(np.searchsorted(bins.samples.to_numpy().cumsum(), int(source.argmax()), side="right"))
        source_label = float(bins.time_h.iloc[source_bin])
        info = dict(info)
        info.update(
            count=int(len(bins)),
            variance_ratio=float(target.var() / variance) if (variance and not sparse) else None,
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
            slope=float(np.polyfit(bins.time_h, target, 1)[0]),
            source_slope=float(np.polyfit(raw.time_h, source, 1)[0]),
            bands=bands,
            source_bands=source_bands,
            sparse=sparse,
            coverage_h=float(len(bins) * minutes / 60.0),
            source_conditions=conditions_fn(raw, channels),
            conditions=conditions_fn(bins, channels),
        )
        if sparse or not variance:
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
) -> dict[str, Any]:
    channels = spec["channels"]
    aggregate = modules["resampling"].aggregate
    spectrum_fn = modules["sampling_scales"].spectrum
    base_conditions = modules["operating_conditions"].summarize
    cond_fn = lambda f, ch: conditions_real(f, ch, base_conditions)

    if not frames:
        raise ValueError("无可用连续段")
    modules["assertions"].check_segments(frames, reference[0], str(frames[0]["split"].iloc[0]))
    segments, hourly, missing = [], [], []
    for frame in frames:
        view = modules["safe_views"].transform(frame, reference)
        hour, detail = aggregate(frame, 60, channels)
        if hour is None or len(hour) < 2:
            missing.append(int(frame["segment_id"].iloc[0]))
        else:
            hourly.append(hour.iloc[1:].copy())
        segments.append(
            dict(
                dataset=str(frame["dataset_id"].iloc[0]),
                split=str(frame["split"].iloc[0]),
                segment=int(frame["segment_id"].iloc[0]),
                hour_check=detail,
                statistics=modules["basic_statistics"].summarize(view, [*channels, "relative_pct", "standardized"]),
                conditions=cond_fn(frame, channels),
                scales=compare_scales_real(frame, config, channels, aggregate, spectrum_fn, cond_fn),
            )
        )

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
    lines = ["# test33 A0 三数据集真实 `raw` 基础诊断摘要", ""]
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
                lines.append(
                    f"- `{ds}/{split}/seg{ev['segment_id']}` t={ev['time_h']:.6f}h action=`{ev['action']}` | "
                    f"raw=[{raw_desc}] -> kept=[{resolved_desc}]"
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
    lines.append("## 2. 窗口可行性（1 h 协议：H=24, P={3,6,12}, warmup=27）")
    for split in ("train", "validation"):
        lines.append(f"### {split}")
        for ds in ("FC1", "FC2", "FC3"):
            rep = reports[split][ds]
            w_s3 = rep["reset"]["windows"]
            by_h: dict[int, tuple[int, int]] = {}
            for w in w_s3:
                h = int(w["horizon"])
                o_w, o_nw = by_h.get(h, (0, 0))
                by_h[h] = (o_w + int(w["origins"]), o_nw + int(w["origins_no_warmup"]))
            parts = [f"P{h}: warmup={o_w} / no_warmup={o_nw}" for h, (o_w, o_nw) in sorted(by_h.items())]
            line = f"- `{ds}` S3 逐段重置: " + "; ".join(parts)
            cum = rep["cumulative_carry_diagnostic"]
            if "windows" in cum:
                c_parts = [
                    f"P{w['horizon']}={w['origins']}(内{w['within_segment_origins']}/跨{w['seam_crossing_origins']}, 段内非重叠{w['within_segment_nonoverlap']}/块级{w['nonoverlap_per_block']})"
                    for w in cum["windows"]
                ]
                line += " | S2 完整小时箱索引诊断: " + ", ".join(c_parts)
            lines.append(line)
        lines.append("")
    meta = reports.get("metadata", {})
    dt_map = meta.get("native_median_dt_s", {})
    dt_desc = ", ".join(f"{ds}={dt_map[ds]:.3f} s" for ds in ("FC1", "FC2", "FC3") if ds in dt_map)
    lines.append("## 3. 跨数据集无量纲方差比（train / validation）")
    lines.append(
        "> 注：`variance_ratio` 是各数据集相对自身原生采样步长的方差保留率"
        + (f"（train 原生中位步长：{dt_desc}）" if dt_desc else "")
        + "，跨数据集差异包含原生采样密度因素。"
    )
    lines.append("")
    for split in ("train", "validation"):
        lines.append(f"### {split}")
        lines.append(comp_tables[split].to_string(index=False))
        lines.append("")
    return "\n".join(lines) + "\n"


def _median_dt_s(frames: list[pd.DataFrame]) -> float:
    return float(
        np.median(
            np.concatenate([np.diff(f["time_h"].to_numpy(dtype=np.float64)) * 3600.0 for f in frames])
        )
    )


def run_a0_real(safe_copy_dir: Path | str, output_dir: Path | str) -> dict[str, Any]:
    out = Path(output_dir)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"禁止覆盖非空输出目录: {out}")

    loader = _load_local("test33_46_loader", CODE_DIR / "46_a0_real_loader.py")
    modules = load_core_modules()
    config = load_analysis_config()
    loaded = loader.load_safe_dev_datasets(safe_copy_dir)

    native_median_dt_s = {ds: _median_dt_s(loaded["train"][ds]) for ds in ("FC1", "FC2", "FC3")}
    val_native_median_dt_s = {ds: _median_dt_s(loaded["validation"][ds]) for ds in ("FC1", "FC2", "FC3")}
    dt_desc = ", ".join(f"{ds}={native_median_dt_s[ds]:.3f} s" for ds in ("FC1", "FC2", "FC3"))
    reports: dict[str, Any] = {
        "metadata": {
            "native_median_dt_s": native_median_dt_s,
            "validation_native_median_dt_s": val_native_median_dt_s,
            "variance_ratio_note": (
                f"variance_ratio 为各数据集相对自身原生采样步长的方差保留率"
                f"（train 原生中位步长：{dt_desc}），跨数据集差异包含原生采样密度因素。"
            ),
        },
        "train": {},
        "validation": {},
    }
    references: dict[str, tuple[Any, ...]] = {}
    for ds in ("FC1", "FC2", "FC3"):
        tr_frames = loaded["train"][ds]
        # 严格仅在 train 拟合参考统计量，validation 仅 transform
        references[ds] = modules["safe_views"].fit(pd.concat(tr_frames, ignore_index=True))
        spec = loader.DATASET_SPECS[ds]
        reports["train"][ds] = summarize_dataset_real(
            modules,
            tr_frames,
            spec,
            config,
            references[ds],
            cleaning_logs=loaded["cleaning_log"][ds]["train"],
        )
        reports["validation"][ds] = summarize_dataset_real(
            modules,
            loaded["validation"][ds],
            spec,
            config,
            references[ds],
            cleaning_logs=loaded["cleaning_log"][ds]["validation"],
        )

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
        figs[split] = modules["figures"].variance_curve(table)

    # 先在内存中完成严格 JSON 序列化，避免 allow_nan=False 失败时遗留半成品文件
    cleaning_json = json.dumps(loaded["cleaning_log"], ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report_json = json.dumps(reports, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    md = _render_summary_md(reports, loaded["cleaning_log"], comp_tables)

    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "validation"):
        comp_tables[split].to_csv(out / f"{split}_comparability.csv", index=False)
        FigureCanvasAgg(figs[split])
        figs[split].savefig(out / f"{split}_variance_curve.png", dpi=150)

    (out / "cleaning_log.json").write_text(cleaning_json, encoding="utf-8")
    (out / "a0_real_report.json").write_text(report_json, encoding="utf-8")
    (out / "A0诊断摘要.md").write_text(md, encoding="utf-8")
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
    args = parser.parse_args()

    if args.health_check:
        if args.output_dir is not None:
            parser.error("--health-check 不接受 --output-dir")
        loader = _load_local("test33_46_loader", CODE_DIR / "46_a0_real_loader.py")
        modules = load_core_modules()
        summary = loader.inspect_dev_copies_health(args.safe_copy_dir, modules["resampling"].aggregate)
        print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))
        return 0

    if args.output_dir is None:
        parser.error("--run-a0-real 需要指定 --output-dir")
    result = run_a0_real(args.safe_copy_dir, args.output_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
