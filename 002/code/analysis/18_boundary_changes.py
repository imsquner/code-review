
import numpy as np


def _window(frame, lower, upper, keys):
    clock = frame.time_h.to_numpy(dtype=float)
    subset = frame.loc[(clock > lower) & (clock <= upper), keys]
    gaps = np.diff(clock)[(clock[:-1] < upper) & (clock[1:] > lower)]
    gap = float(gaps.max()) if len(gaps) else None
    detail = dict(count=len(subset), max_gap_h=gap)
    if clock[0] > lower or clock[-1] < upper or subset.empty or gap is None or gap > 1+PARAM_014:
        return None, dict(detail, unavailable="MSG_026_MSG_027_MSG_012_MSG_013_")
    return subset.mean(), detail


def compare(frames, hours, channels):
    results = []
    keys = ["signal_value", *channels]
    for frame in frames:
        if (frame.empty or any(frame[key].isna().any() or frame[key].nunique() != 1
                              for key in ("dataset_id", "split", "segment_id"))
                or not np.isfinite(frame[["time_h", *keys]].to_numpy(dtype=float)).all()
                or np.any(np.diff(frame.time_h) <= 0)):
            raise ValueError("MSG_028_MSG_029_MSG_000_MSG_001_MSG_030_MSG_031_MSG_010_MSG_011_")
    for left, right in zip(frames, frames[1:]):
        if any(left[key].iloc[-1] != right[key].iloc[0] for key in ("dataset_id", "split")):
            raise ValueError("MSG_032_MSG_033_MSG_034_MSG_035_MSG_036_MSG_037_MSG_038_MSG_022_MSG_039_MSG_017_")
        previous_end = left.time_h.iloc[-1]
        if right.segment_id.iloc[0] != left.segment_id.iloc[0]+1:
            raise ValueError("MSG_032_MSG_033_MSG_034_MSG_021_MSG_018_MSG_040_MSG_041_")
        before, baseline = _window(left, previous_end-1, previous_end, keys)
        start = right.time_h.iloc[0]
        instant = {key: float(right[key].iloc[0])-float(left[key].iloc[-1]) for key in keys}
        if right.time_h.iloc[0] <= previous_end:
            raise ValueError("MSG_042_MSG_001_MSG_043_MSG_019_MSG_044_MSG_045_MSG_046_")
        for duration in hours:
            row = dict(segment=int(right.segment_id.iloc[0]), hours=duration,
                       reference="MSG_003_MSG_018_MSG_047_MSG_048_MSG_006_MSG_007_", downtime_h=None)
            after, cumulative = _window(right, start, start+duration, keys)
            last, final = _window(right, start+(duration-1), start+duration, keys)
            row.update(instant_changes=instant, before_coverage=baseline,
                       cumulative_coverage=cumulative, last_hour_coverage=final,
                       last_hour_changes=None, cumulative_changes=None)
            if before is not None and last is not None:
                row["last_hour_changes"] = (last-before).to_dict()
            if before is None or after is None:
                row["unavailable"] = "MSG_026_MSG_027_MSG_012_MSG_013_"
            else:
                row["changes"] = row["cumulative_changes"] = (after-before).to_dict()
            results.append(row)
    return results
