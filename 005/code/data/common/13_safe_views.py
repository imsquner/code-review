"""每个数据集单独拟合训练参考，不读取验证段统计量。"""
import numpy as np


def fit(train):
    if (train.empty or train[["dataset_id", "split", "segment_id", "time_h", "voltage_v"]].isna().any().any()
            or not train.split.eq("train").all() or train.dataset_id.nunique() != 1):
        raise ValueError("只允许单数据集训练段拟合")
    if (not np.isfinite(train.time_h).all() or not train.time_h.is_monotonic_increasing
            or not train.time_h.is_unique or not train.segment_id.is_monotonic_increasing):
        raise ValueError("训练时间或段号顺序非法")
    voltage = train.voltage_v
    reference, mean, scale = voltage.iloc[0], voltage.mean(), voltage.std(ddof=0)
    if not np.isfinite([reference, mean, scale]).all() or reference == 0 or scale <= 0:
        raise ValueError("无法标准化")
    return train.dataset_id.iloc[0], reference, mean, scale, float(train.time_h.iloc[-1])


def transform(frame, stats):
    name, reference, mean, scale, train_end = stats
    if (not np.isfinite(train_end) or not np.isfinite(frame.time_h).all()
            or not frame.time_h.is_monotonic_increasing or not frame.time_h.is_unique
            or (frame.split.eq("validation") & (frame.time_h <= train_end)).any()
            or (frame.split.eq("train") & (frame.time_h > train_end)).any()):
        raise ValueError("训练与开发时间边界不符")
    if (frame.empty or frame.dataset_id.isna().any() or not frame.dataset_id.eq(name).all()
            or frame.split.nunique() != 1 or not frame.split.isin(["train", "validation"]).all()
            or not np.isfinite([reference, mean, scale]).all() or reference == 0 or scale <= 0):
        raise ValueError("参考来源不匹配")
    return frame.assign(relative_pct=100 * (frame.voltage_v/reference - 1),
                        standardized=(frame.voltage_v-mean)/scale)
