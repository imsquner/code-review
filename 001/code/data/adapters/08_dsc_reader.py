
import numpy as np


def normalize(parts, *, offset_h):
    if len(parts) != 1 or parts[0].empty or not np.isfinite(offset_h):
        raise ValueError("DSC MSG_039")
    raw = parts[0]
    seconds = raw["time"].astype(float)
    delta=seconds.diff().dropna()
    if not np.isfinite(seconds).all() or delta.empty or (delta<=0).any():
        raise ValueError("DSC MSG_040")
    frame = raw.drop(columns="time").rename(columns={"primary_value": "signal_value"}).assign(
        time_h=offset_h + (seconds - seconds.iloc[0]) / PARAM_002
    )
    frame["segment_id"] = 1
    frame["source_end_h"] = frame.time_h
    return frame
