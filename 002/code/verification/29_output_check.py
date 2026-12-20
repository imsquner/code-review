
import json
from math import isclose, isfinite
from hashlib import sha256


def digest(report):
    payload = {key: value for key, value in report.items() if key != "sha256"}
    return sha256(json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def coverage_available(detail):
    if not isinstance(detail, dict) or set(detail) not in (
            {"count", "max_gap_h"}, {"count", "max_gap_h", "unavailable"}):
        raise ValueError("MSG_026_MSG_027_MSG_163_MSG_018_MSG_012_MSG_060_MSG_061_")
    count, gap = detail["count"], detail["max_gap_h"]
    if type(count) is not int or count < 0 or (gap is not None and (
            type(gap) not in (int, float) or not isfinite(gap) or gap <= 0)):
        raise ValueError("MSG_026_MSG_027_MSG_035_MSG_070_MSG_004_MSG_005_")
    if "unavailable" in detail:
        if detail["unavailable"] != "MSG_026_MSG_027_MSG_012_MSG_013_":
            raise ValueError("MSG_026_MSG_027_MSG_075_MSG_247_MSG_004_MSG_005_")
        return False
    if not count or gap is None or gap > 1+PARAM_014:
        raise ValueError("MSG_026_MSG_027_MSG_052_MSG_246_MSG_129_MSG_103_MSG_104_MSG_248_MSG_249_")
    return True


def verify_unavailable_scale(scale):
    reason = scale["unavailable"]
    full = scale.get("full_bins")
    if (not isinstance(reason, str) or "variance_ratio" in scale
            or type(full) is not int or full < 0 or scale.get("first_rows") != 1
            or type(scale.get("tail_rows")) is not int or scale["tail_rows"] < 0):
        raise ValueError("MSG_021_MSG_241_MSG_211_MSG_058_MSG_012_MSG_246_MSG_129_MSG_250_MSG_036_")
    if reason == "MSG_060_MSG_061_MSG_062_MSG_002_MSG_063_MSG_012_MSG_013_":
        if full != 1 or "reason" in scale or scale.get("source_rows", 0) < 1:
            raise ValueError("MSG_060_MSG_061_MSG_063_MSG_035_MSG_052_MSG_012_MSG_246_MSG_129_MSG_075_MSG_247_MSG_248_MSG_249_")
    elif reason != scale.get("reason") or reason not in ("MSG_215_MSG_216_MSG_016_MSG_062_MSG_002_MSG_063_", "MSG_062_MSG_002_MSG_217_MSG_058_MSG_012_MSG_013_"):
        raise ValueError("MSG_211_MSG_058_MSG_012_MSG_246_MSG_129_MSG_075_MSG_247_MSG_004_MSG_005_")
    elif reason == "MSG_215_MSG_216_MSG_016_MSG_062_MSG_002_MSG_063_":
        missing = scale.get("empty_bins")
        if type(missing) is not int or not 0 < missing <= full:
            raise ValueError("MSG_016_MSG_063_MSG_035_MSG_004_MSG_005_")


def verify_restart(report, available, warmup):
    entries = report["restart"]
    if [entry["segment"] for entry in entries] != [segment for segment in available if segment > 1]:
        raise ValueError("MSG_193_MSG_128_MSG_019_MSG_251_MSG_021_MSG_245_")
    checks = {row["segment"]: row["hour_check"] for row in report["segments"]}
    effects = {row["segment"]: row for row in report["reset"]["effects"]}
    for entry in entries:
        segment = entry["segment"]
        hours = entry.get("marked_hours")
        expected = min(warmup, checks[segment]["full_bins"])
        if (not isinstance(hours, list) or not hours or len(hours) != expected
                or effects.get(segment, {}).get("restart_rows") != expected
                or any(type(hour) not in (int, float) or not isfinite(hour) for hour in hours)
                or any(not isclose(right-left, 1, rel_tol=0, abs_tol=PARAM_022)
                       for left, right in zip(hours, hours[1:]))):
            raise ValueError("MSG_193_MSG_128_MSG_019_MSG_251_MSG_052_MSG_100_MSG_025_MSG_023_MSG_079_MSG_012_MSG_157_")


def verify(reports, config):
    if set(reports) != {"DSA", "DSB", "DSC"}:
        raise ValueError("MSG_021_MSG_241_MSG_035_MSG_036_MSG_109_")
    for name, report in reports.items():
        if report.get("sha256") != digest(report):
            raise ValueError("MSG_114_MSG_115_MSG_099_MSG_240_MSG_243_MSG_126_MSG_089_")
        rows = report["segments"]
        if not rows or len(report["continuity"]) != len(rows):
            raise ValueError("MSG_018_MSG_251_MSG_252_MSG_021_MSG_245_")
        ids = [row["segment"] for row in rows]
        if ids != [entry["segment"] for entry in report["continuity"]] or len(set(ids)) != len(ids):
            raise ValueError("MSG_018_MSG_149_MSG_150_MSG_012_MSG_054_MSG_055_")
        pairs = [(item["segment"], item["hours"]) for item in report["boundary_changes"]]
        if pairs != [(segment, duration) for segment in ids[1:] for duration in config["boundary_changes_hours"]]:
            raise ValueError("MSG_193_MSG_128_MSG_040_MSG_041_MSG_021_MSG_245_")
        boundaries = {}
        for item in report["boundary_changes"]:
            fields = set(rows[0]["conditions"]["delta_correlation"]) | {"signal_value"}
            for key in ("instant_changes", "cumulative_changes", "last_hour_changes"):
                if key not in item:
                    raise ValueError("MSG_021_MSG_245_MSG_193_MSG_128_MSG_089_MSG_090_MSG_163_MSG_018_")
                changes = item[key]
                if changes is None and key != "instant_changes":
                    continue
                if not isinstance(changes, dict) or set(changes) != fields or not all(
                        type(value) in (float,int) and isfinite(value) for value in changes.values()):
                    raise ValueError("MSG_193_MSG_128_MSG_089_MSG_090_MSG_163_MSG_018_MSG_004_MSG_005_")
            before = coverage_available(item.get("before_coverage"))
            cumulative = coverage_available(item.get("cumulative_coverage"))
            last = coverage_available(item.get("last_hour_coverage"))
            identity = (item["instant_changes"], item["before_coverage"])
            if boundaries.setdefault(item["segment"], identity) != identity:
                raise ValueError("MSG_253_MSG_098_MSG_193_MSG_128_MSG_015_MSG_034_MSG_025_MSG_051_MSG_254_MSG_255_MSG_012_MSG_098_MSG_122_")
            if (item.get("changes") != item["cumulative_changes"]
                    or (item["last_hour_changes"] is not None) != (before and last)
                    or (item["cumulative_changes"] is not None) != (before and cumulative)):
                raise ValueError("MSG_193_MSG_128_MSG_026_MSG_027_MSG_256_MSG_257_MSG_012_MSG_060_MSG_061_")
            if item["hours"] == 1 and (item["last_hour_coverage"] != item["cumulative_coverage"]
                                       or item["last_hour_changes"] != item["cumulative_changes"]):
                raise ValueError("MSG_047_MSG_100_MSG_025_MSG_089_MSG_090_MSG_012_MSG_098_MSG_122_")
            if item["downtime_h"] is not None or bool(item.get("changes")) == bool(item.get("unavailable")):
                raise ValueError("MSG_193_MSG_128_MSG_254_MSG_255_MSG_004_MSG_005_")
        for row in rows:
            if row["dataset"] != name or not row.get("statistics") or not row.get("conditions"):
                raise ValueError("MSG_017_MSG_018_MSG_000_MSG_001_MSG_021_MSG_245_")
            if set(row["scales"]) != set(map(str, config["minutes"])):
                raise ValueError("MSG_211_MSG_058_MSG_012_MSG_060_MSG_061_")
            for scale in row["scales"].values():
                required = {"variance_ratio","count","source_rows","bands","source_bands","slope","conditions"}
                if "unavailable" in scale:
                    verify_unavailable_scale(scale)
                    continue
                if not required.issubset(scale) or any(scale[key] is None for key in required-{"variance_ratio"}):
                    raise ValueError("MSG_211_MSG_058_MSG_099_MSG_240_MSG_021_MSG_245_")
                ratio = scale["variance_ratio"]
                if (not all(isinstance(scale[key], dict) and scale[key] for key in ("bands","source_bands","conditions"))
                        or type(scale["count"]) is not int or scale["count"] < 2
                        or type(scale["source_rows"]) is not int or scale["source_rows"] < scale["count"]
                        or type(scale["slope"]) not in (int, float)
                        or (ratio is None and not scale.get("ratio_reason"))
                        or (ratio is not None and (type(ratio) not in (int,float) or ratio < 0))):
                    raise ValueError("MSG_211_MSG_058_MSG_070_MSG_004_MSG_005_")
        missing = report["reset"]["missing_segments"]
        available = [segment for segment in ids if segment not in missing]
        verify_restart(report, available, config["warmup"])
        expected = {(row["dataset"], row["split"], row["segment"], horizon)
                    for row in rows if row["segment"] in available for horizon in config["lengths"]}
        for key in ("carry", "reset"):
            windows = report[key]["windows"]
            effects = report[key]["effects"]
            if key == "carry" and report[key].get("unavailable"):
                if windows or effects or (not missing and len(ids)==1):
                    raise ValueError("MSG_034_MSG_018_MSG_012_MSG_246_MSG_129_MSG_019_MSG_251_MSG_258_MSG_259_")
                continue
            if [entry["segment"] for entry in effects] != available:
                raise ValueError("MSG_220_MSG_221_MSG_000_MSG_001_MSG_021_MSG_245_")
            counts = {entry["segment"]: entry["warmed"] for entry in effects}
            for item in windows:
                horizon = item["horizon"]
                usable = counts[item["segment"]]
                origins = max(0, usable-config["history_size"]-horizon+1)
                if (item["usable_rows"], item["origins"], item["nonoverlap"]) != (
                        usable, origins, (origins+horizon-1)//horizon):
                    raise ValueError("MSG_095_MSG_096_MSG_035_MSG_105_MSG_106_")
            actual = {(row["dataset"], row["split"], row["segment"], row["horizon"]) for row in windows}
            if len(windows)!=len(expected) or actual!=expected:
                raise ValueError("MSG_095_MSG_096_MSG_164_MSG_153_MSG_012_MSG_054_MSG_055_")
    json.dumps(reports, allow_nan=False)
