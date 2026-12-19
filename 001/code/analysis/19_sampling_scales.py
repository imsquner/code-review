
import numpy as np
from scipy.signal import welch


def spectrum(values, step_h, hours):
    size = round(hours/step_h)
    if size < PARAM_013 or len(values) < size:
        return {"unavailable": "MSG_006"}
    frequency, power = welch(values, fs=1/step_h, window="hann", nperseg=size,
                             noverlap=size//2, nfft=size, detrend="linear",
                             scaling="density", average="mean")
    bands = {}
    for lower, upper in ((0, 1/PARAM_014), (1/PARAM_014, 1/PARAM_015), (1/PARAM_015, 1/PARAM_013)):
        mask = (frequency > lower) & (frequency <= upper)
        bands[str(upper)] = float(power[mask].sum() * (frequency[1]-frequency[0]))
    return bands


def compare(frame, config, channels, aggregate, conditions):
    results = {}
    interval = np.diff(frame.time_h)
    step = float(np.median(interval))
    uniform = np.allclose(interval, step, rtol=PARAM_016, atol=PARAM_017)
    span = config["welch_hours"]
    for minutes in config["minutes"]:
        sampled, info = aggregate(frame, minutes, channels)
        if sampled is None or len(sampled) < PARAM_007:
            results[str(minutes)] = {"unavailable": info.get("reason", "MSG_007")}
            continue
        bins = sampled.iloc[1:]
        raw = frame.iloc[1:].copy()
        cutoff = float(bins.time_h.iloc[-1])
        raw = raw[raw.time_h <= cutoff]
        source = raw.signal_value.to_numpy()
        target = bins.signal_value.to_numpy()
        variance = source.var()
        info.update(count=len(bins), variance_ratio=float(target.var()/variance) if variance else None,
                    range_value=float(np.ptp(target)), source_range_value=float(np.ptp(source)),
                    peak_shift_h=float(bins.time_h.iloc[target.argmax()]-raw.time_h.iloc[source.argmax()]),
                    delta_std=float(np.diff(target).std()), source_delta_std=float(np.diff(source).std()),
                    slope=float(np.polyfit(bins.time_h, target, 1)[0]),
                    source_slope=float(np.polyfit(raw.time_h, source, 1)[0]),
                    bands=spectrum(target, minutes/PARAM_000, span),
                    source_bands=spectrum(source, step, span) if uniform else {"unavailable": "MSG_008"},
                    conditions=conditions(bins, channels))
        results[str(minutes)] = info
    return results
