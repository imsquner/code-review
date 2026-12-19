
import numpy as np


def compare(raw, processed, fields, *, atol):
    if not fields or len(raw) != len(processed) or not len(raw):
        raise ValueError("MSG_062")
    for field in fields:
        left = raw[field].to_numpy(float)
        right = processed[field].to_numpy(float)
        if not np.isfinite(left).all() or not np.isfinite(right).all():
            raise ValueError("MSG_063")
        mismatch = np.flatnonzero(~np.isclose(left, right, rtol=0, atol=atol))
        if mismatch.size:
            raise ValueError(f"{field} MSG_064 {mismatch[0]}")
    return len(raw)
