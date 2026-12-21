"""统计段内完整窗口与不重叠标签块，不将块数解释为独立样本数。"""
import numpy as np


def count(frame, config):
    results = []
    if (frame.empty or frame.dataset_id.nunique()!=1 or frame.split.nunique()!=1
            or frame[["dataset_id","split","segment_id","time_h"]].isna().any().any()
            or not frame.segment_id.is_monotonic_increasing or not frame.time_h.is_monotonic_increasing
            or not frame.time_h.is_unique or not np.isfinite(frame.time_h).all()):
        raise ValueError("窗口来源不唯一")
    for segment, group in frame.groupby(["dataset_id", "split", "segment_id"], sort=False):
        if not np.allclose(np.diff(group.time_h), 1, atol=1e-9, rtol=0):
            raise ValueError("段内小时不连续")
        dataset_id, split, segment_id = segment
        ready = group.warmed.to_numpy()
        if ready.dtype != bool or not np.array_equal(ready, np.arange(len(group)) >= config["warmup"]):
            raise ValueError("段内独立预热状态错误")
        times = group.time_h.to_numpy()[ready]
        for horizon in config["horizons"]:
            valid = max(0, int(ready.sum())-config["lookback"]-horizon+1)
            results.append(dict(dataset=dataset_id, split=split, segment=int(segment_id), horizon=horizon, origins=valid,
                                first_origin_h=float(times[config["lookback"]-1]) if valid else None,
                                last_origin_h=float(times[-horizon-1]) if valid else None,
                                nonoverlap=(valid+horizon-1)//horizon, usable_rows=int(ready.sum())))
    return results
