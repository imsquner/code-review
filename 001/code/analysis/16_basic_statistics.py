
import numpy as np


def describe(values):
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or not len(array) or not np.isfinite(array).all():
        raise ValueError("MSG_000")
    low, median, high = np.quantile(array, [PARAM_010, PARAM_011, PARAM_012])
    return dict(count=len(array), mean=float(array.mean()), median=float(median),
                min=float(array.min()), max=float(array.max()), std=float(array.std()),
                iqr=float(high-low), mad=float(np.median(np.abs(array-median))))


def summarize(frame, channels):
    result = {key: describe(frame[key]) for key in ["signal_value", *channels]}
    delta = np.diff(frame.signal_value)
    result["delta_value"] = describe(delta)
    result["rate_value_per_h"] = describe(delta/np.diff(frame.time_h))
    result["thirds"] = [describe(part) for part in np.array_split(frame.signal_value.to_numpy(), PARAM_007)]
    return result
