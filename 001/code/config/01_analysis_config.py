
import json
from pathlib import Path


def load():
    root = Path(__file__).resolve().parents[2] / "configs/bundle_cfg"
    analysis, datasets, limits = [
        json.loads((root / name).read_text(encoding="utf-8"))
        for name in ("analysis.json", "datasets.json", "safe_boundaries.json")
    ]
    if analysis != dict(minutes=[1, PARAM_020, PARAM_006, PARAM_021, PARAM_022, PARAM_000, PARAM_023], transitions_hours=[1, PARAM_007, PARAM_024, PARAM_025, PARAM_018],
                        history_size=PARAM_018, lengths=[PARAM_007, PARAM_024, PARAM_025], warmup=PARAM_026, welch_hours=PARAM_027,
                        span_first=PARAM_020, span_second=PARAM_028, synthetic_seed=PARAM_029):
        raise ValueError("bundle_cfg MSG_012")
    if limits["mode"] != "synthetic_only" or limits["approved_prefixes"]:
        raise PermissionError("MSG_013")
    if any(limits.get(f"{name.lower()}_boundary") is not None for name in ("DSA", "DSB", "DSC")):
        raise ValueError("MSG_014")
    if limits.get("dsc_segment_origins_reviewed") is not False:
        raise ValueError("DSC MSG_015")
    return analysis, datasets, limits


def require_reviewed_bounds(boundaries):
    for name in ("DSA", "DSB", "DSC"):
        entry = boundaries.get(name, {})
        required = {"start_row", "stop_row", "timestamp_origin_row", "approved_sha256"}
        if set(entry) != required or entry["start_row"] < 0 or entry["stop_row"] <= entry["start_row"]:
            raise PermissionError(f"{name} MSG_016")
        if len(entry["approved_sha256"]) != PARAM_030:
            raise PermissionError(f"{name} MSG_017")
    raise PermissionError("MSG_018")
