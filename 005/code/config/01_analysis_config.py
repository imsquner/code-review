"""只接受本轮候选参数，变更须重新审核。"""
import json
from pathlib import Path


def load():
    root = Path(__file__).resolve().parents[2] / "configs/A0"
    analysis, datasets, limits = [
        json.loads((root / name).read_text(encoding="utf-8"))
        for name in ("analysis.json", "datasets.json", "safe_boundaries.json")
    ]
    if analysis != dict(minutes=[1, 5, 10, 15, 30, 60, 120], recovery_hours=[1, 3, 6, 12, 24],
                        lookback=24, horizons=[3, 6, 12], warmup=27, welch_hours=32,
                        span_input=5, span_anchor=9, synthetic_seed=2026):
        raise ValueError("A0 参数与待审版本不一致")
    if (limits["mode"] != "synthetic_only" or limits["approved_prefixes"] != []
            or limits.get("exclusive_upper_h") != {"FC1": 925, "FC2": 818, "FC3": None}):
        raise PermissionError("禁止通过修改配置启用真实数据")
    if any(limits.get(f"{name.lower()}_boundary") is not None for name in ("FC1", "FC2", "FC3")):
        raise ValueError("边界只能来自独立复核，不允许直接写入配置")
    if limits.get("fc3_segment_origins_reviewed") is not False:
        raise ValueError("FC3 分段时间关系尚未核准")
    return analysis, datasets, limits


def require_reviewed_bounds(boundaries):
    for name in ("FC1", "FC2", "FC3"):
        entry = boundaries.get(name, {})
        required = {"start_row", "stop_row", "timestamp_origin_row", "approved_sha256"}
        if set(entry) != required or entry["start_row"] < 0 or entry["stop_row"] <= entry["start_row"]:
            raise PermissionError(f"{name} 原始行安全边界尚未复核")
        if len(entry["approved_sha256"]) != 64:
            raise PermissionError(f"{name} 来源身份尚未复核")
    raise PermissionError("边界复核后仍需单独批准受控真实数据入口")
