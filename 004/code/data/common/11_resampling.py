"""整数纳秒划箱，首点单列，未满尾箱计数。"""
import numpy as np


def aggregate(frame, minutes, channels):
    if type(minutes) is not int or minutes <= 0 or frame.segment_id.nunique() != 1:
        raise ValueError("采样尺度或段号非法")
    for key in ("dataset_id", "split", "segment_id"):
        if frame[key].isna().any() or frame[key].nunique() != 1:
            raise ValueError(f"混合 {key}")
    times = frame.time_h.to_numpy(dtype=float)
    start = times[0]
    bin_clock = frame.get("source_end_h", frame.time_h).to_numpy(dtype=float)
    if (not np.isfinite([times, bin_clock]).all() or np.any(np.diff(times) <= 0)
            or bin_clock[0] != start or np.any(bin_clock > times)):
        raise ValueError("时间或来源边界异常")
    if len(times) < 2:
        return None, {"reason": "连续长度不足", "first_rows": 1, "tail_rows": 0}
    elapsed = bin_clock - start
    clock = np.rint(elapsed * 3_600_000_000_000).astype(np.int64)
    width = minutes * 60_000_000_000
    if np.any(np.diff(clock) <= 0):
        raise ValueError("采样时钟不递增")
    bins = (clock + width - 1) // width
    bins += (bin_clock > start + bins * minutes / 60).astype(np.int64)
    bins -= (bin_clock <= start + (bins-1) * minutes / 60).astype(np.int64)
    full = int(bins[-1]) - int(bin_clock[-1] < start + bins[-1]*minutes/60)
    keep = bins <= full
    info = dict(tail_rows=int((~keep).sum()), first_rows=1, full_bins=int(full),
                tail_h=float(bin_clock[-1]-(start+full*minutes/60)),
                max_gap_h=float(np.diff(clock).max()/3_600_000_000_000))
    missing = int(full + 1 - len(np.unique(bins[keep])))
    if missing:
        return None, dict(info, reason="存在空采样箱", empty_bins=missing)
    if not full or np.median(np.diff(clock)) > width + 1:
        return None, dict(info, reason="采样密度不足")
    groups = frame.loc[keep].groupby(bins[keep], sort=True)
    out = groups[["voltage_v", *channels]].mean()
    out["time_h"] = start + out.index * minutes / 60
    source_time = frame.get("source_end_h", frame.time_h)
    out["source_end_h"] = source_time.loc[keep].groupby(bins[keep], sort=True).max()
    out["samples"] = groups.size()
    for key in ("dataset_id", "split", "segment_id"):
        out[key] = frame[key].iloc[0]
    if (out.source_end_h > out.time_h).any():
        raise ValueError("采样箱时间戳早于其输入")
    counts = out.samples.iloc[1:]
    info.update(source_rows=int(counts.sum()), min_samples=int(counts.min()),
                max_samples=int(counts.max()), singleton_bins=int((counts == 1).sum()))
    return out.reset_index(drop=True), info
