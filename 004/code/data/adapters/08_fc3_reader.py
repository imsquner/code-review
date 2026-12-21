"""FC3 每段单独换算秒，起始偏移由已核实的时间映射给出。"""
import numpy as np


def normalize(parts, *, offset_h, segment=1):
    if len(parts) != 1 or parts[0].empty or not np.isfinite(offset_h):
        raise ValueError("FC3 必须逐段处理并指定时间偏移")
    raw = parts[0]
    seconds = raw["time"].astype(float)
    delta=seconds.diff().dropna()
    if not np.isfinite(seconds).all() or delta.empty or (delta<=0).any():
        raise ValueError("FC3 采集段时间无效")
    frame = raw.drop(columns="time").rename(columns={"voltage": "voltage_v"}).assign(
        time_h=offset_h + (seconds - seconds.iloc[0]) / 3600
    )
    frame["raw_time"] = raw["time"]
    frame["segment_id"] = segment
    frame["source_end_h"] = frame.time_h
    return frame
