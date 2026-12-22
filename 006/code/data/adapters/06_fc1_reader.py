"""FC1 仅在已证实时间连续时衔接三份片段。"""
import pandas as pd


def normalize(parts, *, max_gap_h):
    if len(parts) != 3 or any(part.empty for part in parts):
        raise ValueError("FC1 片段不完整")
    import numpy as np
    merged = []
    for index, part in enumerate(parts):
        if part.empty or part.columns.has_duplicates:
            raise ValueError("FC1 片段为空或字段重复")
        values = part["time"].astype(float).to_numpy()
        if len(values)<2 or not np.isfinite(values).all() or (np.diff(values)<=0).any():
            raise ValueError("FC1 时间戳无效")
        if index:
            gap = values[0]-parts[index-1]["time"].iloc[-1]
            if not 0<gap<=max_gap_h:
                raise ValueError("FC1 文件交界不连续")
        merged.append(part)
    for left,right in zip(merged,merged[1:]):
        if not left.columns.equals(right.columns):
            raise ValueError("FC1 字段顺序不一致")
    frame = pd.concat(merged, ignore_index=True).rename(columns={"time": "time_h", "stack_voltage": "voltage_v"})
    frame["segment_id"] = 1
    return frame
