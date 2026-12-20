
import numpy as np


def validate(frame, channels):
    fields = ["time_h", "signal_value", *channels, *[key for key in ("raw_time", "source_end_h") if key in frame]]
    bad = np.argwhere(~np.isfinite(frame[fields].to_numpy(dtype=float)))
    if len(bad):
        row, column = bad[0]
        location = (f"{frame.source_file.iloc[row]} MSG_147_ {frame.source_row.iloc[row]}"
                    if "source_file" in frame else f"MSG_147_ {row}")
        raise ValueError(f"MSG_064_MSG_116_MSG_178_MSG_070_MSG_071_{location}MSG_071_MSG_079_ {fields[column]}")
    if "source_end_h" in frame and not frame.source_end_h.eq(frame.time_h).all():
        raise ValueError("MSG_075_MSG_076_MSG_006_MSG_007_MSG_025_MSG_077_MSG_012_MSG_098_MSG_122_")
    if len(frame) < 2 or frame[["dataset_id", "split", "segment_id"]].drop_duplicates().shape[0] != 1:
        raise ValueError("MSG_056_MSG_057_MSG_018_MSG_192_MSG_016_MSG_204_MSG_124_MSG_205_MSG_022_MSG_206_MSG_031_MSG_207_MSG_176_MSG_037_MSG_038_")
