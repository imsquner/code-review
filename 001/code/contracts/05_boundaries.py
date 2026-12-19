


def require_synthetic(mode, limits):
    if mode != "synthetic" or limits["mode"] != "synthetic_only" or limits["approved_prefixes"]:
        raise PermissionError("MSG_027")


def reject_real(mode):
    if mode != "synthetic":
        raise PermissionError("MSG_028")


def require_reviewed_split(split, limits):
    if split not in ("train", "validation"):
        raise PermissionError("MSG_029")
    if not limits.get("dsc_segment_origins_reviewed", False):
        raise PermissionError("DSC MSG_030")
    raise PermissionError("MSG_031")


def check(times, start, stop):
    if not start < stop or not len(times) or not ((times >= start) & (times < stop)).all():
        raise ValueError("MSG_032")
