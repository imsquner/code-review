"""原生单位下的分布与变化速率。"""
import numpy as np


def describe(values):
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or not len(array) or not np.isfinite(array).all():
        raise ValueError("统计样本无效")
    low, median, high = np.quantile(array, [0.25, 0.5, 0.75])
    return dict(count=len(array), mean=float(array.mean()), median=float(median),
                min=float(array.min()), max=float(array.max()), std=float(array.std()),
                iqr=float(high-low), mad=float(np.median(np.abs(array-median))))


def summarize(frame, channels):
    result = {key: describe(frame[key]) for key in ["voltage_v", *channels]}
    delta = np.diff(frame.voltage_v.to_numpy(dtype=float))
    steps = np.diff(frame.time_h.to_numpy(dtype=float))
    if not np.isfinite(steps).all() or np.any(steps <= 0):
        raise ValueError("观测间隔异常")
    result["delta_v"] = describe(delta) if len(delta) else {"unavailable": "不足两点"}
    result["rate_v_per_h"] = describe(delta/steps) if len(delta) else {"unavailable": "不足两点"}
    result["thirds"] = [describe(part) if len(part) else {"unavailable": "空分段"}
                        for part in np.array_split(frame.voltage_v.to_numpy(), 3)]
    return result
