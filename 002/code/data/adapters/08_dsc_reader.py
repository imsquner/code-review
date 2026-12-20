
import numpy as np


def normalize(parts, *, offset_h, segment=1):
    if len(parts) != 1 or parts[0].empty or not np.isfinite(offset_h):
        raise ValueError("DSC MSG_110_MSG_111_MSG_199_MSG_018_MSG_188_MSG_189_MSG_200_MSG_201_MSG_086_MSG_025_MSG_008_MSG_202_MSG_203_")
    raw = parts[0]
    seconds = raw["time"].astype(float)
    delta=seconds.diff().dropna()
    if not np.isfinite(seconds).all() or delta.empty or (delta<=0).any():
        raise ValueError("DSC MSG_062_MSG_109_MSG_018_MSG_025_MSG_008_MSG_004_MSG_005_")
    frame = raw.drop(columns="time").rename(columns={"primary_value": "signal_value"}).assign(
        time_h=offset_h + (seconds - seconds.iloc[0]) / PARAM_002
    )
    frame["raw_time"] = raw["time"]
    frame["segment_id"] = segment
    frame["source_end_h"] = frame.time_h
    return frame
