
import numpy as np


def count(frame, config):
    results = []
    for segment, group in frame.groupby(["dataset_id", "split", "segment_id"], sort=False):
        if not np.allclose(np.diff(group.time_h), 1, atol=PARAM_019, rtol=0):
            raise ValueError("MSG_009")
        dataset_id, split, segment_id = segment
        ready = group.warmed.to_numpy()
        if (np.diff(ready.astype(int)) < 0).any():
            raise ValueError("MSG_010")
        for horizon in config["lengths"]:
            valid = max(0, int(ready.sum())-config["history_size"]-horizon+1)
            results.append(dict(dataset=dataset_id, split=split, segment=int(segment_id), horizon=horizon, origins=valid,
                                nonoverlap=(valid+horizon-1)//horizon, usable_rows=int(ready.sum())))
    return results
