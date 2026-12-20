
import numpy as np


def count(frame, config):
    results = []
    if (frame.empty or frame.dataset_id.nunique()!=1 or frame.split.nunique()!=1
            or frame[["dataset_id","split","segment_id","time_h"]].isna().any().any()
            or not frame.segment_id.is_monotonic_increasing or not frame.time_h.is_monotonic_increasing
            or not frame.time_h.is_unique or not np.isfinite(frame.time_h).all()):
        raise ValueError("MSG_095_MSG_096_MSG_037_MSG_038_MSG_012_MSG_097_MSG_098_")
    for segment, group in frame.groupby(["dataset_id", "split", "segment_id"], sort=False):
        if not np.allclose(np.diff(group.time_h), 1, atol=PARAM_022, rtol=0):
            raise ValueError("MSG_018_MSG_099_MSG_100_MSG_025_MSG_012_MSG_056_MSG_057_")
        dataset_id, split, segment_id = segment
        ready = group.warmed.to_numpy()
        if ready.dtype != bool or not np.array_equal(ready, np.arange(len(group)) >= config["warmup"]):
            raise ValueError("MSG_018_MSG_099_MSG_101_MSG_102_MSG_092_MSG_093_MSG_103_MSG_104_MSG_105_MSG_106_")
        times = group.time_h.to_numpy()[ready]
        for horizon in config["lengths"]:
            valid = max(0, int(ready.sum())-config["history_size"]-horizon+1)
            results.append(dict(dataset=dataset_id, split=split, segment=int(segment_id), horizon=horizon, origins=valid,
                                first_origin_h=float(times[config["history_size"]-1]) if valid else None,
                                last_origin_h=float(times[-horizon-1]) if valid else None,
                                nonoverlap=(valid+horizon-1)//horizon, usable_rows=int(ready.sum())))
    return results
