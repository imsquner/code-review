"""逐尺度对齐原始覆盖范围，只比较共同可分辨频带。"""
import numpy as np
from scipy.signal import welch


def spectrum(values, step_h, hours):
    if not np.isfinite([step_h, hours]).all() or min(step_h, hours) <= 0 or not np.isfinite(values).all():
        raise ValueError("频谱输入异常")
    size = round(hours/step_h)
    if not np.isclose(size*step_h, hours, rtol=1e-8, atol=1e-10):
        return {"unavailable": "频谱时长与步长不匹配"}
    if size < 4 or len(values) < size:
        return {"unavailable": "连续长度不足"}
    frequency, power = welch(values, fs=1/step_h, window="hann", nperseg=size,
                             noverlap=size//2, nfft=size, detrend="linear",
                             scaling="density", average="mean")
    bands = {}
    for lower, upper in ((0, 1/16), (1/16, 1/8), (1/8, 1/4)):
        mask = (frequency > lower+1e-12) & (frequency <= upper+1e-12)
        if frequency[-1] < upper-1e-12 or not mask.any():
            return {"unavailable": "频带覆盖不足"}
        bands[str(upper)] = float(power[mask].sum() * (frequency[1]-frequency[0]))
    return bands


def compare(frame, config, channels, aggregate, conditions):
    results = {}
    span = config["welch_hours"]
    for minutes in config["minutes"]:
        sampled, info = aggregate(frame, minutes, channels)
        if sampled is None or len(sampled) < 3:
            results[str(minutes)] = dict(info, unavailable=info.get("reason", "完整采样箱不足"))
            continue
        bins = sampled.iloc[1:]
        raw = frame.iloc[1:1+int(bins.samples.sum())]
        interval = np.diff(frame.time_h.iloc[:len(raw)+1])
        step = float(interval.mean())
        uniform = np.allclose(interval, step, rtol=1e-8, atol=1e-12)
        sparse = bool(interval.max() > minutes/60 + 1e-12)
        source = raw.voltage_v.to_numpy()
        target = bins.voltage_v.to_numpy()
        variance = source.var() if np.ptp(source) else 0
        source_bands = spectrum(source, step, span) if uniform else {"unavailable": "非等间隔"}
        bands = spectrum(target, minutes/60, span)
        if sparse or "unavailable" in source_bands or "unavailable" in bands:
            reason = "稀疏采样" if sparse else source_bands.get("unavailable", bands.get("unavailable"))
            bands = source_bands = {"unavailable": reason}
        peak_label = float(bins.time_h.iloc[target.argmax()])
        source_peak = float(raw.time_h.iloc[source.argmax()])
        source_bin = int(np.searchsorted(bins.samples.to_numpy().cumsum(), source.argmax(), side="right"))
        source_label = float(bins.time_h.iloc[source_bin])
        info.update(count=len(bins), variance_ratio=float(target.var()/variance) if variance else None,
                    range_v=float(np.ptp(target)), source_range_v=float(np.ptp(source)),
                    peak_shift_h=peak_label-source_peak, peak_right_h=peak_label,
                    source_peak_h=source_peak, source_peak_right_h=source_label,
                    peak_right_shift_h=peak_label-source_label,
                    peak_basis="首次最大值，箱均值右标减原始时刻，另列双方右标差",
                    delta_std=float(np.diff(target).std()), source_delta_std=float(np.diff(source).std()),
                    slope=float(np.polyfit(bins.time_h, target, 1)[0]),
                    source_slope=float(np.polyfit(raw.time_h, source, 1)[0]),
                    bands=bands, source_bands=source_bands, sparse=sparse,
                    coverage_h=len(bins)*minutes/60, source_conditions=conditions(raw, channels),
                    conditions=conditions(bins, channels))
        if sparse or not variance:
            info.update(variance_ratio=None, ratio_reason="稀疏采样" if sparse else "原始电压恒定")
        results[str(minutes)] = info
    return results
