"""检查已清洗副本和源行配对，禁止静默删行。"""
import numpy as np


def compare(raw, processed, fields, *, atol):
    if not fields or len(raw) != len(processed) or not len(raw):
        raise ValueError("原始与处理后行数不匹配")
    if not np.isfinite(atol) or atol < 0 or not raw.columns.is_unique or not processed.columns.is_unique:
        raise ValueError("字段或容差非法")
    identity = ["source_file", "source_row", "raw_time"]
    if set(processed) != set(fields) | set(identity) or not set(processed) <= set(raw):
        raise ValueError("处理后字段不匹配")
    if (raw.duplicated(identity[:2]).any() or raw[identity].isna().any().any()
            or not raw[identity].reset_index(drop=True).equals(processed[identity].reset_index(drop=True))):
        raise ValueError("处理后来源行不匹配")
    for field in fields:
        if atol == 0 and not raw[field].reset_index(drop=True).eq(processed[field].reset_index(drop=True)).all():
            raise ValueError(f"{field} 数据不一致")
        left = raw[field].to_numpy(float)
        right = processed[field].to_numpy(float)
        if not np.isfinite(left).all() or not np.isfinite(right).all():
            raise ValueError("存在非有限值")
        mismatch = np.flatnonzero(~np.isclose(left, right, rtol=0, atol=atol))
        if mismatch.size:
            raise ValueError(f"{field} 首个差异行 {mismatch[0]}")
    return len(raw)
