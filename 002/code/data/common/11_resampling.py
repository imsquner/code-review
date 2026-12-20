
import numpy as np


def aggregate(frame, minutes, channels):
    if type(minutes) is not int or minutes <= 0 or frame.segment_id.nunique() != 1:
        raise ValueError("MSG_062_MSG_002_MSG_211_MSG_058_MSG_022_MSG_018_MSG_165_MSG_064_MSG_117_")
    for key in ("dataset_id", "split", "segment_id"):
        if frame[key].isna().any() or frame[key].nunique() != 1:
            raise ValueError(f"MSG_206_MSG_166_ {key}")
    times = frame.time_h.to_numpy(dtype=float)
    start = times[0]
    bin_clock = frame.get("source_end_h", frame.time_h).to_numpy(dtype=float)
    if (not np.isfinite([times, bin_clock]).all() or np.any(np.diff(times) <= 0)
            or bin_clock[0] != start or np.any(bin_clock > times)):
        raise ValueError("MSG_025_MSG_008_MSG_022_MSG_037_MSG_038_MSG_132_MSG_133_MSG_010_MSG_011_")
    if len(times) < 2:
        return None, {"reason": "MSG_056_MSG_057_MSG_051_MSG_058_MSG_012_MSG_013_", "first_rows": 1, "tail_rows": 0}
    elapsed = bin_clock - start
    clock = np.rint(elapsed * PARAM_038).astype(np.int64)
    width = minutes * PARAM_039
    if np.any(np.diff(clock) <= 0):
        raise ValueError("MSG_062_MSG_002_MSG_025_MSG_212_MSG_012_MSG_213_MSG_214_")
    bins = (clock + width - 1) // width
    bins += (bin_clock > start + bins * minutes / PARAM_000).astype(np.int64)
    bins -= (bin_clock <= start + (bins-1) * minutes / PARAM_000).astype(np.int64)
    full = int(bins[-1]) - int(bin_clock[-1] < start + bins[-1]*minutes/PARAM_000)
    keep = bins <= full
    info = dict(tail_rows=int((~keep).sum()), first_rows=1, full_bins=int(full),
                tail_h=float(bin_clock[-1]-(start+full*minutes/PARAM_000)),
                max_gap_h=float(np.diff(clock).max()/PARAM_038))
    missing = int(full + 1 - len(np.unique(bins[keep])))
    if missing:
        return None, dict(info, reason="MSG_215_MSG_216_MSG_016_MSG_062_MSG_002_MSG_063_", empty_bins=missing)
    if not full or np.median(np.diff(clock)) > width + 1:
        return None, dict(info, reason="MSG_062_MSG_002_MSG_217_MSG_058_MSG_012_MSG_013_")
    groups = frame.loc[keep].groupby(bins[keep], sort=True)
    out = groups[["signal_value", *channels]].mean()
    out["time_h"] = start + out.index * minutes / PARAM_000
    source_time = frame.get("source_end_h", frame.time_h)
    out["source_end_h"] = source_time.loc[keep].groupby(bins[keep], sort=True).max()
    out["samples"] = groups.size()
    for key in ("dataset_id", "split", "segment_id"):
        out[key] = frame[key].iloc[0]
    if (out.source_end_h > out.time_h).any():
        raise ValueError("MSG_062_MSG_002_MSG_063_MSG_025_MSG_008_MSG_194_MSG_218_MSG_219_MSG_207_MSG_030_MSG_031_")
    counts = out.samples.iloc[1:]
    info.update(source_rows=int(counts.sum()), min_samples=int(counts.min()),
                max_samples=int(counts.max()), singleton_bins=int((counts == 1).sum()))
    return out.reset_index(drop=True), info
