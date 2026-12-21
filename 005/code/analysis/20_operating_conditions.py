"""以电流变化的分位数做段内描述，分组不用于预测。"""
import numpy as np


def summarize(frame, channels):
    if frame.empty or not np.isfinite(frame[["voltage_v", "current", *channels]].to_numpy(dtype=float)).all():
        raise ValueError("工况输入异常")
    voltage = np.diff(frame.voltage_v.to_numpy(dtype=float))
    changes = {}
    for key in channels:
        delta = np.diff(frame[key].to_numpy(dtype=float))
        changes[key] = (float(np.corrcoef(delta, voltage)[0, 1])
                        if len(delta) > 1 and np.ptp(delta) and np.ptp(voltage) else None)
    current = np.abs(np.diff(frame.current.to_numpy(dtype=float)))
    low, high = map(float, np.quantile(current, [0.25, 0.75])) if len(current) else (None, None)
    groups = {}
    if len(current) and np.ptp(current):
        active = current >= high if high > low or high == current.max() else current > high
        for name, mask in (("quiet", (current <= low) & ~active), ("active", active)):
            groups[name] = dict(count=int(mask.sum()), delta_v_std=float(voltage[mask].std()),
                                delta_v_mean=float(voltage[mask].mean()),
                                mean_abs_delta_current=float(current[mask].mean()))
    level_low, level_high = map(float, np.quantile(frame.current, [.25, .75]))
    level_groups = {}
    for name, mask in (("low", frame.current < level_low),
                       ("middle", frame.current.between(level_low, level_high)),
                       ("high", frame.current > level_high)):
        subset = frame.loc[mask]
        level_groups[name] = dict(count=len(subset),
                                  mean_v=float(subset.voltage_v.mean()) if len(subset) else None,
                                  std_v=float(subset.voltage_v.std(ddof=0)) if len(subset) else None)
    levels = {}
    for value, subset in frame.groupby("current"):
        if len(subset) >= 3:
            levels[str(value)] = dict(count=len(subset), mean_v=float(subset.voltage_v.mean()))
    return dict(delta_correlation=changes, load_groups=groups, repeated_current=levels,
                current_level_q25=level_low, current_level_q75=level_high,
                current_level_groups=level_groups,
                transitions=len(current), current_q25=low, current_q75=high,
                group_reason=None if groups else "变化量不足或恒定",
                ungrouped=len(current)-sum(group["count"] for group in groups.values()),
                repeated_rows=sum(group["count"] for group in levels.values()))
