
import numpy as np
from scipy.signal import welch


def spectrum(values, step_h, hours):
    if not np.isfinite([step_h, hours]).all() or min(step_h, hours) <= 0 or not np.isfinite(values).all():
        raise ValueError("MSG_049_MSG_050_MSG_030_MSG_031_MSG_010_MSG_011_")
    size = round(hours/step_h)
    if not np.isclose(size*step_h, hours, rtol=PARAM_015, atol=PARAM_016):
        return {"unavailable": "MSG_049_MSG_050_MSG_025_MSG_051_MSG_052_MSG_053_MSG_051_MSG_012_MSG_054_MSG_055_"}
    if size < PARAM_017 or len(values) < size:
        return {"unavailable": "MSG_056_MSG_057_MSG_051_MSG_058_MSG_012_MSG_013_"}
    frequency, power = welch(values, fs=1/step_h, window="hann", nperseg=size,
                             noverlap=size//2, nfft=size, detrend="linear",
                             scaling="density", average="mean")
    bands = {}
    for lower, upper in ((0, 1/PARAM_018), (1/PARAM_018, 1/PARAM_019), (1/PARAM_019, 1/PARAM_017)):
        mask = (frequency > lower+PARAM_014) & (frequency <= upper+PARAM_014)
        if frequency[-1] < upper-PARAM_014 or not mask.any():
            return {"unavailable": "MSG_049_MSG_059_MSG_026_MSG_027_MSG_012_MSG_013_"}
        bands[str(upper)] = float(power[mask].sum() * (frequency[1]-frequency[0]))
    return bands


def compare(frame, config, channels, aggregate, conditions):
    results = {}
    span = config["welch_hours"]
    for minutes in config["minutes"]:
        sampled, info = aggregate(frame, minutes, channels)
        if sampled is None or len(sampled) < PARAM_007:
            results[str(minutes)] = dict(info, unavailable=info.get("reason", "MSG_060_MSG_061_MSG_062_MSG_002_MSG_063_MSG_012_MSG_013_"))
            continue
        bins = sampled.iloc[1:]
        raw = frame.iloc[1:1+int(bins.samples.sum())]
        interval = np.diff(frame.time_h.iloc[:len(raw)+1])
        step = float(interval.mean())
        uniform = np.allclose(interval, step, rtol=PARAM_015, atol=PARAM_014)
        sparse = bool(interval.max() > minutes/PARAM_000 + PARAM_014)
        source = raw.signal_value.to_numpy()
        target = bins.signal_value.to_numpy()
        variance = source.var() if np.ptp(source) else 0
        source_bands = spectrum(source, step, span) if uniform else {"unavailable": "MSG_064_MSG_065_MSG_008_MSG_009_"}
        bands = spectrum(target, minutes/PARAM_000, span)
        if sparse or "unavailable" in source_bands or "unavailable" in bands:
            reason = "MSG_066_MSG_067_MSG_062_MSG_002_" if sparse else source_bands.get("unavailable", bands.get("unavailable"))
            bands = source_bands = {"unavailable": reason}
        peak_label = float(bins.time_h.iloc[target.argmax()])
        source_peak = float(raw.time_h.iloc[source.argmax()])
        source_bin = int(np.searchsorted(bins.samples.to_numpy().cumsum(), source.argmax(), side="right"))
        source_label = float(bins.time_h.iloc[source_bin])
        info.update(count=len(bins), variance_ratio=float(target.var()/variance) if variance else None,
                    range_value=float(np.ptp(target)), source_range_value=float(np.ptp(source)),
                    peak_shift_h=peak_label-source_peak, peak_right_h=peak_label,
                    source_peak_h=source_peak, source_peak_right_h=source_label,
                    peak_right_shift_h=peak_label-source_label,
                    peak_basis="MSG_047_MSG_024_MSG_068_MSG_069_MSG_070_MSG_071_MSG_063_MSG_072_MSG_070_MSG_073_MSG_019_MSG_074_MSG_075_MSG_076_MSG_025_MSG_077_MSG_071_MSG_078_MSG_079_MSG_080_MSG_081_MSG_073_MSG_019_MSG_082_",
                    delta_std=float(np.diff(target).std()), source_delta_std=float(np.diff(source).std()),
                    slope=float(np.polyfit(bins.time_h, target, 1)[0]),
                    source_slope=float(np.polyfit(raw.time_h, source, 1)[0]),
                    bands=bands, source_bands=source_bands, sparse=sparse,
                    coverage_h=len(bins)*minutes/PARAM_000, source_conditions=conditions(raw, channels),
                    conditions=conditions(bins, channels))
        if sparse or not variance:
            info.update(variance_ratio=None, ratio_reason="MSG_066_MSG_067_MSG_062_MSG_002_" if sparse else "MSG_075_MSG_076_MSG_083_MSG_084_MSG_085_MSG_086_")
        results[str(minutes)] = info
    return results
