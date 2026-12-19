
import numpy as np


def summarize(frames):
    rows = []
    previous = None
    for frame in frames:
        start, end = frame.time_h.iloc[[0, -1]]
        delta = np.diff(frame.time_h)
        if (previous is not None and start <= previous) or not (delta > 0).all():
            raise ValueError("MSG_001")
        rows.append(dict(segment=int(frame.segment_id.iloc[0]), duration_h=float(end-start),
                         min_step_h=float(delta.min()), max_step_h=float(delta.max()),
                         median_step_h=float(np.median(delta)),
                         coordinate_gap_h=None if previous is None else float(start-previous)))
        previous = end
    return rows
