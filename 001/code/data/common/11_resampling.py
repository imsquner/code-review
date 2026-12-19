
import numpy as np


def aggregate(frame, minutes, channels):
    if type(minutes) is not int or minutes <= 0 or frame.segment_id.nunique() != 1:
        raise ValueError("MSG_046")
    start = frame.time_h.iloc[0]
    bin_clock = frame.get("source_end_h", frame.time_h).to_numpy()
    clock = np.rint((bin_clock - start) * PARAM_032).astype(np.int64)
    width = minutes * PARAM_033
    if np.any(np.diff(clock) <= 0):
        raise ValueError("MSG_047")
    if np.median(np.diff(clock)) > width:
        return None, {"reason": "MSG_048"}
    bins = (clock + width - 1) // width
    full = clock[-1] // width
    keep = bins <= full
    groups = frame.loc[keep].groupby(bins[keep], sort=True)
    out = groups[["signal_value", *channels]].mean()
    if not np.array_equal(out.index, np.arange(full + 1)):
        raise ValueError("MSG_049")
    out["time_h"] = start + out.index * minutes / PARAM_000
    source_time = frame.get("source_end_h", frame.time_h)
    out["source_end_h"] = source_time.loc[keep].groupby(bins[keep], sort=True).max()
    out["samples"] = groups.size()
    for key in ("dataset_id", "split", "segment_id"):
        if frame[key].nunique() != 1:
            raise ValueError(f"MSG_050 {key}")
        out[key] = frame[key].iloc[0]
    if (out.source_end_h > out.time_h + PARAM_017).any():
        raise ValueError("MSG_051")
    return out.reset_index(drop=True), {"tail_rows": int((~keep).sum()), "first_rows": int(out.samples.iloc[0])}
