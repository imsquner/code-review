
import json
from pathlib import Path


def load():
    root = Path(__file__).resolve().parents[2] / "configs/bundle_cfg"
    analysis, datasets, limits = [
        json.loads((root / name).read_text(encoding="utf-8"))
        for name in ("analysis.json", "datasets.json", "safe_boundaries.json")
    ]
    if analysis != dict(minutes=[1, PARAM_023, PARAM_006, PARAM_024, PARAM_025, PARAM_000, PARAM_026], boundary_changes_hours=[1, PARAM_007, PARAM_027, PARAM_028, PARAM_029],
                        history_size=PARAM_029, lengths=[PARAM_007, PARAM_027, PARAM_028], warmup=PARAM_030, welch_hours=PARAM_031,
                        span_first=PARAM_023, span_second=PARAM_032, synthetic_seed=PARAM_033):
        raise ValueError("bundle_cfg MSG_118_MSG_035_MSG_052_MSG_119_MSG_120_MSG_121_MSG_003_MSG_012_MSG_098_MSG_122_")
    if (limits["mode"] != "synthetic_only" or limits["approved_prefixes"] != []
            or limits.get("exclusive_upper_h") != {"DSA": PARAM_034, "DSB": PARAM_035, "DSC": None}):
        raise PermissionError("MSG_032_MSG_033_MSG_123_MSG_124_MSG_125_MSG_126_MSG_055_MSG_127_MSG_128_MSG_129_MSG_130_MSG_131_MSG_035_MSG_036_")
    if any(limits.get(f"{name.lower()}_boundary") is not None for name in ("DSA", "DSB", "DSC")):
        raise ValueError("MSG_132_MSG_133_MSG_134_MSG_135_MSG_037_MSG_136_MSG_101_MSG_102_MSG_029_MSG_137_MSG_071_MSG_012_MSG_138_MSG_139_MSG_140_MSG_141_MSG_142_MSG_031_MSG_055_MSG_127_")
    if limits.get("dsc_segment_origins_reviewed") is not False:
        raise ValueError("DSC MSG_017_MSG_018_MSG_025_MSG_008_MSG_143_MSG_144_MSG_145_MSG_044_MSG_137_MSG_146_")
    return analysis, datasets, limits


def require_reviewed_bounds(boundaries):
    for name in ("DSA", "DSB", "DSC"):
        entry = boundaries.get(name, {})
        required = {"start_row", "stop_row", "timestamp_origin_row", "approved_sha256"}
        if set(entry) != required or entry["start_row"] < 0 or entry["stop_row"] <= entry["start_row"]:
            raise PermissionError(f"{name} MSG_075_MSG_076_MSG_147_MSG_148_MSG_112_MSG_132_MSG_133_MSG_145_MSG_044_MSG_029_MSG_137_")
        if len(entry["approved_sha256"]) != PARAM_036:
            raise PermissionError(f"{name} MSG_037_MSG_038_MSG_149_MSG_150_MSG_145_MSG_044_MSG_029_MSG_137_")
    raise PermissionError("MSG_132_MSG_133_MSG_029_MSG_137_MSG_094_MSG_151_MSG_152_MSG_153_MSG_101_MSG_154_MSG_146_MSG_155_MSG_156_MSG_130_MSG_131_MSG_035_MSG_036_MSG_031_MSG_096_")
