
import numpy as np


def summarize(frame, channels):
    primary_value = np.diff(frame.signal_value)
    changes = {}
    for key in channels:
        delta = np.diff(frame[key])
        changes[key] = (float(np.corrcoef(delta, primary_value)[0, 1])
                        if len(delta) > 1 and delta.std() and primary_value.std() else None)
    auxiliary = np.abs(np.diff(frame.auxiliary))
    low, high = np.quantile(auxiliary, [PARAM_010, PARAM_012])
    groups = {}
    if high > low:
        for name, mask in (("quiet", auxiliary <= low), ("active", auxiliary >= high)):
            groups[name] = dict(count=int(mask.sum()), delta_value_std=float(primary_value[mask].std()))
    levels = {}
    for value, subset in frame.groupby("auxiliary"):
        if len(subset) >= PARAM_007:
            levels[str(value)] = dict(count=len(subset), mean_value=float(subset.signal_value.mean()))
    return dict(delta_correlation=changes, load_groups=groups, repeated_auxiliary=levels)
