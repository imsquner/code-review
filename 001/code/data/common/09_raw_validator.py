
import numpy as np


def validate(frame, channels):
    fields = ["time_h", "signal_value", *channels]
    bad = np.argwhere(~np.isfinite(frame[fields].to_numpy(dtype=float)))
    if len(bad):
        row, column = bad[0]
        raise ValueError(f"MSG_041 {row}MSG_042 {fields[column]}")
    if len(frame) < 2 or frame[["dataset_id", "split", "segment_id"]].drop_duplicates().shape[0] != 1:
        raise ValueError("MSG_043")
