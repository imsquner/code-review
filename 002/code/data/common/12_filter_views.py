
import numpy as np
import pandas as pd


def derive(frames, config, *, carry, reviewed_edges=()):
    if not frames or type(carry) is not bool:
        raise ValueError("MSG_044_MSG_201_MSG_086_MSG_220_MSG_221_MSG_222_MSG_223_")
    for frame in frames:
        if frame.empty or frame.segment_id.nunique(dropna=False) != 1 or frame.segment_id.isna().any():
            raise ValueError("MSG_018_MSG_165_MSG_012_MSG_097_MSG_098_")
        if not np.allclose(np.diff(frame.time_h), 1, atol=PARAM_022, rtol=0):
            raise ValueError("MSG_018_MSG_099_MSG_012_MSG_224_MSG_056_MSG_057_MSG_100_MSG_025_MSG_023_MSG_079_")
        if not np.isfinite(frame[["time_h", "signal_value"]]).all().all():
            raise ValueError("MSG_064_MSG_116_MSG_178_MSG_006_MSG_007_")
    joined = pd.concat(frames, ignore_index=True)
    if (joined.dataset_id.nunique() != 1 or joined.split.nunique() != 1
            or joined.dataset_id.isna().any() or not joined.split.isin(["train","validation"]).all()):
        raise ValueError("MSG_032_MSG_033_MSG_034_MSG_035_MSG_036_MSG_109_MSG_022_MSG_039_MSG_017_MSG_225_MSG_213_MSG_103_MSG_104_")
    if not joined.time_h.is_monotonic_increasing or not joined.time_h.is_unique:
        raise ValueError("MSG_018_MSG_025_MSG_008_MSG_044_MSG_160_MSG_161_MSG_192_MSG_153_MSG_226_MSG_227_MSG_147_MSG_025_MSG_008_")
    for left, right in zip(frames, frames[1:]):
        previous, auxiliary = left.segment_id.iloc[-1], right.segment_id.iloc[0]
        if auxiliary != previous + 1:
            raise ValueError("MSG_018_MSG_165_MSG_012_MSG_228_MSG_229_")
        edge = (left.dataset_id.iloc[0], left.split.iloc[0], previous, auxiliary,
                left.time_h.iloc[-1], right.time_h.iloc[0])
        if carry and (edge not in reviewed_edges or abs(edge[-1]-edge[-2]-1) > PARAM_022):
            raise ValueError("MSG_044_MSG_230_MSG_231_MSG_056_MSG_057_MSG_100_MSG_025_MSG_132_MSG_133_MSG_071_MSG_032_MSG_033_MSG_232_MSG_057_MSG_103_MSG_104_")
    def smooth(series, span):
        return series.ewm(span=span, adjust=False).mean()
    def compute(part):
        first = smooth(part.signal_value, config["span_first"])
        second_filter = smooth(part.signal_value, config["span_second"])
        primary_value = 2 * first - smooth(first, config["span_first"])
        return part.assign(filtered_first=primary_value, filtered_second=second_filter, deviation=primary_value-second_filter)
    if carry:
        groups = [compute(joined)]
    else:
        groups = []
        for frame in frames:
            groups.append(compute(frame))
    result = pd.concat(groups, ignore_index=True)
    position = result.groupby("segment_id", sort=False).cumcount()
    result["warmed"] = position >= config["warmup"]
    result["restart_phase"] = (result.segment_id > 1) & (position < config["warmup"])
    return result
