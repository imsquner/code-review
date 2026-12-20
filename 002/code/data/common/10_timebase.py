
import numpy as np


def inspect(times, *, max_gap_h):
    delta = np.diff(times)
    if not len(delta) or not np.isfinite(delta).all() or not np.isfinite(max_gap_h):
        raise ValueError("MSG_025_MSG_008_MSG_118_MSG_035_MSG_004_MSG_005_")
    bad = np.flatnonzero((delta <= 0) | (delta > max_gap_h))
    if len(bad):
        raise ValueError(f"MSG_025_MSG_008_MSG_208_MSG_023_MSG_204_MSG_193_MSG_029_MSG_022_MSG_209_MSG_210_MSG_071_MSG_162_MSG_127_ {bad[0]}")
    return dict(min_h=float(delta.min()), median_h=float(np.median(delta)), max_h=float(delta.max()))
