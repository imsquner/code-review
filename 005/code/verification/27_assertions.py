"""所有检查使用显式异常，优化模式下仍生效。"""
import numpy as np


def check_segments(frames, name, split):
    previous, end = 0, -np.inf
    for frame in frames:
        if frame.empty or frame[["dataset_id", "split", "segment_id", "time_h"]].isna().any().any():
            raise ValueError("空段或缺失身份")
        segment = frame.segment_id.iloc[0]
        if (segment <= previous or not frame.segment_id.eq(segment).all()
                or not frame.dataset_id.eq(name).all() or not frame.split.eq(split).all()):
            raise ValueError("段重复或身份不一致")
        if (not np.isfinite(frame.time_h).all() or frame.time_h.iloc[0] <= end
                or not frame.time_h.is_monotonic_increasing or not frame.time_h.is_unique):
            raise ValueError("段时间交叠或倒序")
        previous, end = segment, frame.time_h.iloc[-1]
    if not previous:
        raise ValueError("无可用连续段")
