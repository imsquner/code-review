"""仅在同一划分内比较相邻段的电压和工况，不能据此认定性能恢复。"""
import numpy as np


def _window(frame, lower, upper, keys):
    clock = frame.time_h.to_numpy(dtype=float)
    subset = frame.loc[(clock > lower) & (clock <= upper), keys]
    gaps = np.diff(clock)[(clock[:-1] < upper) & (clock[1:] > lower)]
    gap = float(gaps.max()) if len(gaps) else None
    detail = dict(count=len(subset), max_gap_h=gap)
    if clock[0] > lower or clock[-1] < upper or subset.empty or gap is None or gap > 1+1e-12:
        return None, dict(detail, unavailable="覆盖不足")
    return subset.mean(), detail


def compare(frames, hours, channels):
    results = []
    keys = ["voltage_v", *channels]
    for frame in frames:
        if (frame.empty or any(frame[key].isna().any() or frame[key].nunique() != 1
                              for key in ("dataset_id", "split", "segment_id"))
                or not np.isfinite(frame[["time_h", *keys]].to_numpy(dtype=float)).all()
                or np.any(np.diff(frame.time_h) <= 0)):
            raise ValueError("恢复统计输入异常")
    for left, right in zip(frames, frames[1:]):
        if any(left[key].iloc[-1] != right[key].iloc[0] for key in ("dataset_id", "split")):
            raise ValueError("禁止跨数据来源或划分")
        previous_end = left.time_h.iloc[-1]
        if right.segment_id.iloc[0] != left.segment_id.iloc[0]+1:
            raise ValueError("禁止跨缺段比较")
        before, baseline = _window(left, previous_end-1, previous_end, keys)
        start = right.time_h.iloc[0]
        instant = {key: float(right[key].iloc[0])-float(left[key].iloc[-1]) for key in keys}
        if right.time_h.iloc[0] <= previous_end:
            raise ValueError("累计坐标未对齐")
        for duration in hours:
            row = dict(segment=int(right.segment_id.iloc[0]), hours=duration,
                       reference="本段首条观测", downtime_h=None)
            after, cumulative = _window(right, start, start+duration, keys)
            last, final = _window(right, start+(duration-1), start+duration, keys)
            row.update(instant_changes=instant, before_coverage=baseline,
                       cumulative_coverage=cumulative, last_hour_coverage=final,
                       last_hour_changes=None, cumulative_changes=None)
            if before is not None and last is not None:
                row["last_hour_changes"] = (last-before).to_dict()
            if before is None or after is None:
                row["unavailable"] = "覆盖不足"
            else:
                row["changes"] = row["cumulative_changes"] = (after-before).to_dict()
            results.append(row)
    return results
