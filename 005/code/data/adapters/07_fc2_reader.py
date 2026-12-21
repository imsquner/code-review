"""FC2 单文件片段保持采集顺序。"""
import numpy as np


def normalize(parts, *, max_gap_h):
    if len(parts) != 1 or parts[0].empty or not max_gap_h > 0:
        raise ValueError("FC2 必须提供一个有效片段")
    values=parts[0]["time"].astype(float).to_numpy()
    if len(values)<2 or not np.isfinite(values).all() or (np.diff(values)<=0).any():
        raise ValueError("FC2 时间戳无效")
    frame = parts[0].rename(columns={"time": "time_h", "stack_voltage": "voltage_v"}).copy()
    frame["segment_id"] = 1
    return frame
