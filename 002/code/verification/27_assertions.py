
import numpy as np


def check_segments(frames, name, split):
    previous, end = 0, -np.inf
    for frame in frames:
        if frame.empty or frame[["dataset_id", "split", "segment_id", "time_h"]].isna().any().any():
            raise ValueError("MSG_016_MSG_018_MSG_022_MSG_021_MSG_245_MSG_149_MSG_150_")
        segment = frame.segment_id.iloc[0]
        if (segment <= previous or not frame.segment_id.eq(segment).all()
                or not frame.dataset_id.eq(name).all() or not frame.split.eq(split).all()):
            raise ValueError("MSG_018_MSG_193_MSG_029_MSG_022_MSG_149_MSG_150_MSG_012_MSG_098_MSG_122_")
        if (not np.isfinite(frame.time_h).all() or frame.time_h.iloc[0] <= end
                or not frame.time_h.is_monotonic_increasing or not frame.time_h.is_unique):
            raise ValueError("MSG_018_MSG_025_MSG_008_MSG_195_MSG_244_MSG_022_MSG_208_MSG_023_")
        previous, end = segment, frame.time_h.iloc[-1]
    if not previous:
        raise ValueError("MSG_004_MSG_246_MSG_129_MSG_056_MSG_057_MSG_018_")
