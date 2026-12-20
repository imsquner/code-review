
import numpy as np


def normalize(parts, *, max_gap_h):
    if len(parts) != 1 or parts[0].empty or not max_gap_h > 0:
        raise ValueError("DSB MSG_110_MSG_111_MSG_197_MSG_198_MSG_098_MSG_108_MSG_116_MSG_005_MSG_185_MSG_018_")
    values=parts[0]["time"].astype(float).to_numpy()
    if len(values)<2 or not np.isfinite(values).all() or (np.diff(values)<=0).any():
        raise ValueError("DSB MSG_025_MSG_008_MSG_194_MSG_004_MSG_005_")
    frame = parts[0].rename(columns={"time": "time_h", "raw_group_value": "signal_value"}).copy()
    frame["segment_id"] = 1
    return frame
