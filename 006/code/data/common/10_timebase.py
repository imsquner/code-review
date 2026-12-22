"""时序异常必须先定位再处理，不自动排序。"""
import numpy as np


def inspect(times, *, max_gap_h):
    delta = np.diff(times)
    if not len(delta) or not np.isfinite(delta).all() or not np.isfinite(max_gap_h):
        raise ValueError("时间参数无效")
    bad = np.flatnonzero((delta <= 0) | (delta > max_gap_h))
    if len(bad):
        raise ValueError(f"时间倒序、重复或中断，位置 {bad[0]}")
    return dict(min_h=float(delta.min()), median_h=float(np.median(delta)), max_h=float(delta.max()))
