"""报告首个非法值位置，不删行、不插值。"""
import numpy as np


def validate(frame, channels):
    fields = ["time_h", "voltage_v", *channels, *[key for key in ("raw_time", "source_end_h") if key in frame]]
    bad = np.argwhere(~np.isfinite(frame[fields].to_numpy(dtype=float)))
    if len(bad):
        row, column = bad[0]
        location = (f"{frame.source_file.iloc[row]} 行 {frame.source_row.iloc[row]}"
                    if "source_file" in frame else f"行 {row}")
        raise ValueError(f"非有限值，{location}，列 {fields[column]}")
    if "source_end_h" in frame and not frame.source_end_h.eq(frame.time_h).all():
        raise ValueError("原始观测时刻不一致")
    if len(frame) < 2 or frame[["dataset_id", "split", "segment_id"]].drop_duplicates().shape[0] != 1:
        raise ValueError("连续段为空、过短或混入其他来源")
