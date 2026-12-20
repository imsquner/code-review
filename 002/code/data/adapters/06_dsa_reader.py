
import pandas as pd


def normalize(parts, *, max_gap_h):
    if len(parts) != PARAM_007 or any(part.empty for part in parts):
        raise ValueError("DSA MSG_185_MSG_018_MSG_012_MSG_060_MSG_061_")
    import numpy as np
    merged = []
    for index, part in enumerate(parts):
        if part.empty or part.columns.has_duplicates:
            raise ValueError("DSA MSG_185_MSG_018_MSG_192_MSG_016_MSG_022_MSG_163_MSG_018_MSG_193_MSG_029_")
        values = part["time"].astype(float).to_numpy()
        if len(values)<2 or not np.isfinite(values).all() or (np.diff(values)<=0).any():
            raise ValueError("DSA MSG_025_MSG_008_MSG_194_MSG_004_MSG_005_")
        if index:
            gap = values[0]-parts[index-1]["time"].iloc[-1]
            if not 0<gap<=max_gap_h:
                raise ValueError("DSA MSG_158_MSG_159_MSG_195_MSG_133_MSG_012_MSG_056_MSG_057_")
        merged.append(part)
    for left,right in zip(merged,merged[1:]):
        if not left.columns.equals(right.columns):
            raise ValueError("DSA MSG_163_MSG_018_MSG_196_MSG_023_MSG_012_MSG_098_MSG_122_")
    frame = pd.concat(merged, ignore_index=True).rename(columns={"time": "time_h", "raw_group_value": "signal_value"})
    frame["segment_id"] = 1
    return frame
