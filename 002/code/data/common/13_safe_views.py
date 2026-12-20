
import numpy as np


def fit(train):
    if (train.empty or train[["dataset_id", "split", "segment_id", "time_h", "signal_value"]].isna().any().any()
            or not train.split.eq("train").all() or train.dataset_id.nunique() != 1):
        raise ValueError("MSG_134_MSG_138_MSG_139_MSG_153_MSG_035_MSG_036_MSG_109_MSG_233_MSG_234_MSG_018_MSG_235_MSG_166_")
    if (not np.isfinite(train.time_h).all() or not train.time_h.is_monotonic_increasing
            or not train.time_h.is_unique or not train.segment_id.is_monotonic_increasing):
        raise ValueError("MSG_233_MSG_234_MSG_025_MSG_008_MSG_022_MSG_018_MSG_165_MSG_196_MSG_023_MSG_064_MSG_117_")
    primary_value = train.signal_value
    reference, mean, scale = primary_value.iloc[0], primary_value.mean(), primary_value.std(ddof=0)
    if not np.isfinite([reference, mean, scale]).all() or reference == 0 or scale <= 0:
        raise ValueError("MSG_004_MSG_117_MSG_019_MSG_146_MSG_090_")
    return train.dataset_id.iloc[0], reference, mean, scale, float(train.time_h.iloc[-1])


def transform(frame, stats):
    name, reference, mean, scale, train_end = stats
    if (not np.isfinite(train_end) or not np.isfinite(frame.time_h).all()
            or not frame.time_h.is_monotonic_increasing or not frame.time_h.is_unique
            or (frame.split.eq("validation") & (frame.time_h <= train_end)).any()
            or (frame.split.eq("train") & (frame.time_h > train_end)).any()):
        raise ValueError("MSG_233_MSG_234_MSG_052_MSG_173_MSG_174_MSG_025_MSG_008_MSG_132_MSG_133_MSG_012_MSG_157_")
    if (frame.empty or frame.dataset_id.isna().any() or not frame.dataset_id.eq(name).all()
            or frame.split.nunique() != 1 or not frame.split.isin(["train", "validation"]).all()
            or not np.isfinite([reference, mean, scale]).all() or reference == 0 or scale <= 0):
        raise ValueError("MSG_118_MSG_236_MSG_037_MSG_038_MSG_012_MSG_054_MSG_055_")
    return frame.assign(relative_pct=PARAM_040 * (frame.signal_value/reference - 1),
                        standardized=(frame.signal_value-mean)/scale)
