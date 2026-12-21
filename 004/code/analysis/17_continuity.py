"""累计运行坐标的间隔不能解释为真实休息时长。"""
import numpy as np


def summarize(frames):
    rows = []
    previous = None
    previous_id = None
    for frame in frames:
        if frame.empty or frame.segment_id.nunique() != 1:
            raise ValueError("段标识异常")
        segment = int(frame.segment_id.iloc[0])
        if previous_id is not None and segment != previous_id + 1:
            raise ValueError("缺段或段序异常")
        start, end = frame.time_h.iloc[[0, -1]]
        delta = np.diff(frame.time_h)
        if not np.isfinite(frame.time_h).all() or (previous is not None and start <= previous) or not (delta > 0).all():
            raise ValueError("段次或时间异常")
        rows.append(dict(segment=int(frame.segment_id.iloc[0]), duration_h=float(end-start),
                         min_step_h=float(delta.min()) if len(delta) else None,
                         max_step_h=float(delta.max()) if len(delta) else None,
                         median_step_h=float(np.median(delta)) if len(delta) else None,
                         intervals=len(delta),
                         coordinate_gap_h=None if previous is None else float(start-previous)))
        previous = end
        previous_id = segment
    return rows
