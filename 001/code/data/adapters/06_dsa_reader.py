
import pandas as pd


def normalize(parts, *, max_gap_h):
    if len(parts) != PARAM_007 or any(part.empty for part in parts):
        raise ValueError("DSA MSG_033")
    import numpy as np
    merged = []
    offset = 0.0
    for index, part in enumerate(parts):
        if part.empty or part.columns.has_duplicates:
            raise ValueError("DSA MSG_034")
        values = part["time"].astype(float).to_numpy()
        if len(values)<2 or not np.isfinite(values).all() or (np.diff(values)<=0).any():
            raise ValueError("DSA MSG_035")
        auxiliary = part.copy()
        if index:
            gap = values[0]-parts[index-1]["time"].iloc[-1]
            if not 0<gap<=max_gap_h:
                raise ValueError("DSA MSG_036")
            offset = merged[-1]["time"].iloc[-1] + gap - values[0]
        auxiliary["time"] = values+offset
        merged.append(auxiliary)
        offset=auxiliary["time"].iloc[-1]
    for left,right in zip(merged,merged[1:]):
        if not left.columns.equals(right.columns):
            raise ValueError("DSA MSG_037")
    frame = pd.concat(merged, ignore_index=True).rename(columns={"time": "time_h", "raw_group_value": "signal_value"})
    frame["segment_id"] = 1
    return frame
