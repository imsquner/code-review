
import numpy as np


UPPER = {"DSA": PARAM_034, "DSB": PARAM_035, "DSC": None}


def require_synthetic(mode, limits):
    if (mode != "synthetic" or limits.get("mode") != "synthetic_only"
            or limits.get("approved_prefixes") != [] or limits.get("exclusive_upper_h") != UPPER
            or limits.get("dsc_segment_origins_reviewed") is not False
            or any(limits.get(name.lower()+"_boundary", False) is not None for name in UPPER)):
        raise PermissionError("MSG_134_MSG_138_MSG_139_MSG_099_MSG_127_MSG_166_MSG_167_MSG_002_MSG_003_")


def interval(name, split, segment, start, stop):
    if name not in UPPER or split not in ("train", "validation"):
        raise PermissionError("MSG_035_MSG_036_MSG_109_MSG_022_MSG_039_MSG_017_MSG_044_MSG_168_MSG_169_")
    if type(segment) is not int or not 1 <= segment <= (PARAM_018 if name == "DSC" else 1):
        raise ValueError("MSG_018_MSG_165_MSG_170_MSG_133_")
    if not np.isfinite([start, stop]).all() or not 0 <= start < stop:
        raise ValueError("MSG_025_MSG_008_MSG_171_MSG_008_MSG_004_MSG_005_")
    if UPPER[name] is not None and stop > UPPER[name]:
        raise ValueError("MSG_172_MSG_124_MSG_173_MSG_174_MSG_018_MSG_175_MSG_176_MSG_177_MSG_178_")


def reject_real(mode):
    if mode != "synthetic":
        raise PermissionError("MSG_130_MSG_131_MSG_035_MSG_036_MSG_031_MSG_096_MSG_145_MSG_044_MSG_131_MSG_179_MSG_022_MSG_168_MSG_169_")


def require_reviewed_split(split, limits):
    if split not in ("train", "validation"):
        raise PermissionError("MSG_180_MSG_086_MSG_007_MSG_181_MSG_035_MSG_036_MSG_032_MSG_033_MSG_182_MSG_183_")
    if not limits.get("dsc_segment_origins_reviewed", False):
        raise PermissionError("DSC MSG_017_MSG_018_MSG_130_MSG_131_MSG_025_MSG_008_MSG_143_MSG_144_MSG_145_MSG_044_MSG_137_MSG_131_")
    raise PermissionError("MSG_075_MSG_076_MSG_147_MSG_184_MSG_148_MSG_112_MSG_132_MSG_133_MSG_145_MSG_044_MSG_060_MSG_167_MSG_101_MSG_102_MSG_137_MSG_146_")


def check(times, start, stop):
    if not np.isfinite([start, stop]).all() or not start < stop or not len(times) or not ((times >= start) & (times < stop)).all():
        raise ValueError("MSG_025_MSG_008_MSG_170_MSG_124_MSG_138_MSG_139_MSG_171_MSG_008_")
