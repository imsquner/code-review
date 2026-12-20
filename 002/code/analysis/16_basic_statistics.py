
import numpy as np


def describe(values):
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or not len(array) or not np.isfinite(array).all():
        raise ValueError("MSG_000_MSG_001_MSG_002_MSG_003_MSG_004_MSG_005_")
    low, median, high = np.quantile(array, [PARAM_011, PARAM_012, PARAM_013])
    return dict(count=len(array), mean=float(array.mean()), median=float(median),
                min=float(array.min()), max=float(array.max()), std=float(array.std()),
                iqr=float(high-low), mad=float(np.median(np.abs(array-median))))


def summarize(frame, channels):
    result = {key: describe(frame[key]) for key in ["signal_value", *channels]}
    delta = np.diff(frame.signal_value.to_numpy(dtype=float))
    steps = np.diff(frame.time_h.to_numpy(dtype=float))
    if not np.isfinite(steps).all() or np.any(steps <= 0):
        raise ValueError("MSG_006_MSG_007_MSG_008_MSG_009_MSG_010_MSG_011_")
    result["delta_value"] = describe(delta) if len(delta) else {"unavailable": "MSG_012_MSG_013_MSG_014_MSG_015_"}
    result["rate_value_per_h"] = describe(delta/steps) if len(delta) else {"unavailable": "MSG_012_MSG_013_MSG_014_MSG_015_"}
    result["thirds"] = [describe(part) if len(part) else {"unavailable": "MSG_016_MSG_017_MSG_018_"}
                        for part in np.array_split(frame.signal_value.to_numpy(), PARAM_007)]
    return result
