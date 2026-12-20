
import numpy as np


def compare(raw, processed, fields, *, atol):
    if not fields or len(raw) != len(processed) or not len(raw):
        raise ValueError("MSG_075_MSG_076_MSG_052_MSG_188_MSG_189_MSG_094_MSG_147_MSG_035_MSG_012_MSG_054_MSG_055_")
    if not np.isfinite(atol) or atol < 0 or not raw.columns.is_unique or not processed.columns.is_unique:
        raise ValueError("MSG_163_MSG_018_MSG_022_MSG_240_MSG_082_MSG_064_MSG_117_")
    identity = ["source_file", "source_row", "raw_time"]
    if set(processed) != set(fields) | set(identity) or not set(processed) <= set(raw):
        raise ValueError("MSG_188_MSG_189_MSG_094_MSG_163_MSG_018_MSG_012_MSG_054_MSG_055_")
    if (raw.duplicated(identity[:2]).any() or raw[identity].isna().any().any()
            or not raw[identity].reset_index(drop=True).equals(processed[identity].reset_index(drop=True))):
        raise ValueError("MSG_188_MSG_189_MSG_094_MSG_037_MSG_038_MSG_147_MSG_012_MSG_054_MSG_055_")
    for field in fields:
        if atol == 0 and not raw[field].reset_index(drop=True).eq(processed[field].reset_index(drop=True)).all():
            raise ValueError(f"{field} MSG_035_MSG_036_MSG_012_MSG_098_MSG_122_")
        left = raw[field].to_numpy(float)
        right = processed[field].to_numpy(float)
        if not np.isfinite(left).all() or not np.isfinite(right).all():
            raise ValueError("MSG_215_MSG_216_MSG_064_MSG_116_MSG_178_MSG_070_")
        mismatch = np.flatnonzero(~np.isclose(left, right, rtol=0, atol=atol))
        if mismatch.size:
            raise ValueError(f"{field} MSG_047_MSG_108_MSG_082_MSG_010_MSG_147_ {mismatch[0]}")
    return len(raw)
