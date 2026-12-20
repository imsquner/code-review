
import numpy as np


def summarize(frame, channels):
    if frame.empty or not np.isfinite(frame[["signal_value", "auxiliary", *channels]].to_numpy(dtype=float)).all():
        raise ValueError("MSG_087_MSG_088_MSG_030_MSG_031_MSG_010_MSG_011_")
    primary_value = np.diff(frame.signal_value.to_numpy(dtype=float))
    changes = {}
    for key in channels:
        delta = np.diff(frame[key].to_numpy(dtype=float))
        changes[key] = (float(np.corrcoef(delta, primary_value)[0, 1])
                        if len(delta) > 1 and np.ptp(delta) and np.ptp(primary_value) else None)
    auxiliary = np.abs(np.diff(frame.auxiliary.to_numpy(dtype=float)))
    low, high = map(float, np.quantile(auxiliary, [PARAM_011, PARAM_013])) if len(auxiliary) else (None, None)
    groups = {}
    if len(auxiliary) and np.ptp(auxiliary):
        active = auxiliary >= high if high > low or high == auxiliary.max() else auxiliary > high
        for name, mask in (("quiet", (auxiliary <= low) & ~active), ("active", active)):
            groups[name] = dict(count=int(mask.sum()), delta_value_std=float(primary_value[mask].std()),
                                delta_value_mean=float(primary_value[mask].mean()),
                                mean_abs_delta_auxiliary=float(auxiliary[mask].mean()))
    level_low, level_high = map(float, np.quantile(frame.auxiliary, [PARAM_020, PARAM_021]))
    level_groups = {}
    for name, mask in (("low", frame.auxiliary < level_low),
                       ("middle", frame.auxiliary.between(level_low, level_high)),
                       ("high", frame.auxiliary > level_high)):
        subset = frame.loc[mask]
        level_groups[name] = dict(count=len(subset),
                                  mean_value=float(subset.signal_value.mean()) if len(subset) else None,
                                  std_v=float(subset.signal_value.std(ddof=0)) if len(subset) else None)
    levels = {}
    for value, subset in frame.groupby("auxiliary"):
        if len(subset) >= PARAM_007:
            levels[str(value)] = dict(count=len(subset), mean_value=float(subset.signal_value.mean()))
    return dict(delta_correlation=changes, load_groups=groups, repeated_auxiliary=levels,
                auxiliary_level_q25=level_low, auxiliary_level_q75=level_high,
                auxiliary_level_groups=level_groups,
                transitions=len(auxiliary), auxiliary_q25=low, auxiliary_q75=high,
                group_reason=None if groups else "MSG_089_MSG_090_MSG_091_MSG_012_MSG_013_MSG_022_MSG_085_MSG_086_",
                ungrouped=len(auxiliary)-sum(group["count"] for group in groups.values()),
                repeated_rows=sum(group["count"] for group in levels.values()))
