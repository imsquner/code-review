"""逐段构建同一口径的结果，严禁混合原始观测。"""
import numpy as np
import pandas as pd


def continuous_hours(frames, hourly, channels, aggregate, reviewed_edges):
    blocks = [hourly[0]]
    for left, right in zip(frames, frames[1:]):
        end = left.time_h.iloc[-1]
        edge = (left.dataset_id.iloc[0], left.split.iloc[0], left.segment_id.iloc[-1],
                right.segment_id.iloc[0], end, end+1)
        intervals = np.diff(np.r_[end, right.time_h.to_numpy()])
        if (edge not in reviewed_edges or blocks[-1].time_h.iloc[-1] != end
                or not 0 < intervals[0] <= 1
                or not np.allclose(intervals, intervals[0], atol=1e-9, rtol=0)
                or abs(left.time_h.diff().iloc[-1]-intervals[0]) > 1e-9):
            return None
        columns = ["time_h","voltage_v",*channels,"dataset_id","split","segment_id"]
        anchor = left[columns].iloc[[-1]].assign(segment_id=right.segment_id.iloc[0])
        aligned, _ = aggregate(pd.concat([anchor, right[columns]], ignore_index=True), 60, channels)
        if aligned is None:
            return None
        blocks.append(aligned.iloc[1:].copy())
    return blocks


def summarize(modules, frames, spec, config, reference, *, reviewed_edges=()):
    channels = spec["channels"]
    compare = modules["sampling_scales"]
    aggregate = modules["resampling"].aggregate
    conditions = modules["operating_conditions"].summarize
    segments, hourly, missing = [], [], []
    modules["assertions"].check_segments(frames, reference[0], frames[0].split.iloc[0])
    for frame in frames:
        view = modules["safe_views"].transform(frame, reference)
        hour, detail = aggregate(frame, 60, channels)
        if hour is None or len(hour)<2:
            missing.append(int(frame.segment_id.iloc[0]))
        else:
            hourly.append(hour.iloc[1:].copy())
        segments.append(dict(dataset=frame.dataset_id.iloc[0], split=frame.split.iloc[0],
                             segment=int(frame.segment_id.iloc[0]), hour_check=detail,
                             statistics=modules["basic_statistics"].summarize(view, [*channels,"relative_pct","standardized"]),
                             conditions=conditions(frame, channels),
                             scales=compare.compare(frame, config, channels, aggregate, conditions)))
    report = dict(segments=segments, scope="descriptive_train_reference",
                  continuity=modules["continuity"].summarize(frames),
                  recovery=modules["recovery"].compare(frames, config["recovery_hours"], channels))
    for strategy, carry in (("carry", True), ("reset", False)):
        aligned = continuous_hours(frames, hourly, channels, aggregate, reviewed_edges) if carry and not missing else None
        if carry and aligned is None:
            report[strategy] = dict(unavailable="缺少完整小时段或连续性核准", effects=[], windows=[])
            continue
        result = dict(effects=[], windows=[], missing_segments=missing)
        blocks = [aligned] if carry else [[hour] for hour in hourly]
        for block in blocks:
            filtered = modules["filter_views"].derive(block, config, carry=carry, reviewed_edges=reviewed_edges)
            result["effects"].extend(modules["filter_effects"].summarize(filtered, compare.spectrum, config["welch_hours"]))
            result["windows"].extend(modules["window_feasibility"].count(filtered, config))
        report[strategy] = result
    report["restart"] = [dict(segment=int(hour.segment_id.iloc[0]),
                              marked_hours=hour.time_h.iloc[:config["warmup"]].tolist())
                         for hour in hourly if hour.segment_id.iloc[0]>1]
    report["sha256"] = modules["output_check"].digest(report)
    return report
