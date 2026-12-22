"""S2 延续状态，S3 独立初始化；每次调用限定在一个数据集的一种划分。"""
import numpy as np
import pandas as pd


def derive(frames, config, *, carry, reviewed_edges=()):
    if not frames or type(carry) is not bool:
        raise ValueError("未指定滤波策略")
    for frame in frames:
        if frame.empty or frame.segment_id.nunique(dropna=False) != 1 or frame.segment_id.isna().any():
            raise ValueError("段号不唯一")
        if not np.allclose(np.diff(frame.time_h), 1, atol=1e-9, rtol=0):
            raise ValueError("段内不是连续小时序列")
        if not np.isfinite(frame[["time_h", "voltage_v"]]).all().all():
            raise ValueError("非有限观测")
    joined = pd.concat(frames, ignore_index=True)
    if (joined.dataset_id.nunique() != 1 or joined.split.nunique() != 1
            or joined.dataset_id.isna().any() or not joined.split.isin(["train","validation"]).all()):
        raise ValueError("禁止跨数据集或划分传递状态")
    if not joined.time_h.is_monotonic_increasing or not joined.time_h.is_unique:
        raise ValueError("段时间未映射为单调运行时间")
    for left, right in zip(frames, frames[1:]):
        previous, current = left.segment_id.iloc[-1], right.segment_id.iloc[0]
        if current != previous + 1:
            raise ValueError("段号不相邻")
        edge = (left.dataset_id.iloc[0], left.split.iloc[0], previous, current,
                left.time_h.iloc[-1], right.time_h.iloc[0])
        if carry and (edge not in reviewed_edges or abs(edge[-1]-edge[-2]-1) > 1e-9):
            raise ValueError("未确认连续小时边界，禁止延续状态")
    def smooth(series, span):
        return series.ewm(span=span, adjust=False).mean()
    def compute(part):
        first = smooth(part.voltage_v, config["span_input"])
        anchor = smooth(part.voltage_v, config["span_anchor"])
        voltage = 2 * first - smooth(first, config["span_input"])
        return part.assign(dema5=voltage, ema9=anchor, deviation=voltage-anchor)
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
