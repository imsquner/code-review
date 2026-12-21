"""未核准物理截断位置时禁止打开任何真实来源。"""
import numpy as np


UPPER = {"FC1": 925, "FC2": 818, "FC3": None}


def require_synthetic(mode, limits):
    if (mode != "synthetic" or limits.get("mode") != "synthetic_only"
            or limits.get("approved_prefixes") != [] or limits.get("exclusive_upper_h") != UPPER
            or limits.get("fc3_segment_origins_reviewed") is not False
            or any(limits.get(name.lower()+"_boundary", False) is not None for name in UPPER)):
        raise PermissionError("只允许内置合成样本")


def interval(name, split, segment, start, stop):
    if name not in UPPER or split not in ("train", "validation"):
        raise PermissionError("数据集或划分未授权")
    if type(segment) is not int or not 1 <= segment <= (16 if name == "FC3" else 1):
        raise ValueError("段号越界")
    if not np.isfinite([start, stop]).all() or not 0 <= start < stop:
        raise ValueError("时间区间无效")
    if UPPER[name] is not None and stop > UPPER[name]:
        raise ValueError("超过开发段排他上限")


def reject_real(mode):
    if mode != "synthetic":
        raise PermissionError("真实数据入口尚未实现或授权")


def require_reviewed_split(split, limits):
    if split not in ("train", "validation"):
        raise PermissionError("锁定测试数据禁止读取")
    if not limits.get("fc3_segment_origins_reviewed", False):
        raise PermissionError("FC3 分段真实时间关系尚未核实")
    raise PermissionError("原始行级安全边界尚未完成独立核准")


def check(times, start, stop):
    if not np.isfinite([start, stop]).all() or not start < stop or not len(times) or not ((times >= start) & (times < stop)).all():
        raise ValueError("时间越过允许区间")
