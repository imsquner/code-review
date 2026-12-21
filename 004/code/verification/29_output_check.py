"""检查覆盖范围、各段各跨度以及 JSON 有限性。"""
import json
from math import isclose, isfinite
from hashlib import sha256


def digest(report):
    payload = {key: value for key, value in report.items() if key != "sha256"}
    return sha256(json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def coverage_available(detail):
    if not isinstance(detail, dict) or set(detail) not in (
            {"count", "max_gap_h"}, {"count", "max_gap_h", "unavailable"}):
        raise ValueError("覆盖字段不完整")
    count, gap = detail["count"], detail["max_gap_h"]
    if type(count) is not int or count < 0 or (gap is not None and (
            type(gap) not in (int, float) or not isfinite(gap) or gap <= 0)):
        raise ValueError("覆盖数值无效")
    if "unavailable" in detail:
        if detail["unavailable"] != "覆盖不足":
            raise ValueError("覆盖原因无效")
        return False
    if not count or gap is None or gap > 1+1e-12:
        raise ValueError("覆盖与可用状态矛盾")
    return True


def verify_unavailable_scale(scale):
    reason = scale["unavailable"]
    full = scale.get("full_bins")
    if (not isinstance(reason, str) or "variance_ratio" in scale
            or type(full) is not int or full < 0 or scale.get("first_rows") != 1
            or type(scale.get("tail_rows")) is not int or scale["tail_rows"] < 0):
        raise ValueError("缺少尺度不可用依据")
    if reason == "完整采样箱不足":
        if full != 1 or "reason" in scale or scale.get("source_rows", 0) < 1:
            raise ValueError("完整箱数与不可用原因矛盾")
    elif reason != scale.get("reason") or reason not in ("存在空采样箱", "采样密度不足"):
        raise ValueError("尺度不可用原因无效")
    elif reason == "存在空采样箱":
        missing = scale.get("empty_bins")
        if type(missing) is not int or not 0 < missing <= full:
            raise ValueError("空箱数无效")


def verify_restart(report, available, warmup):
    entries = report["restart"]
    if [entry["segment"] for entry in entries] != [segment for segment in available if segment > 1]:
        raise ValueError("重启标记缺失")
    checks = {row["segment"]: row["hour_check"] for row in report["segments"]}
    effects = {row["segment"]: row for row in report["reset"]["effects"]}
    for entry in entries:
        segment = entry["segment"]
        hours = entry.get("marked_hours")
        expected = min(warmup, checks[segment]["full_bins"])
        if (not isinstance(hours, list) or not hours or len(hours) != expected
                or effects.get(segment, {}).get("restart_rows") != expected
                or any(type(hour) not in (int, float) or not isfinite(hour) for hour in hours)
                or any(not isclose(right-left, 1, rel_tol=0, abs_tol=1e-9)
                       for left, right in zip(hours, hours[1:]))):
            raise ValueError("重启标记与小时序列不符")


def verify(reports, config):
    if set(reports) != {"FC1", "FC2", "FC3"}:
        raise ValueError("缺少数据集")
    for name, report in reports.items():
        if report.get("sha256") != digest(report):
            raise ValueError("报告内容已改变")
        rows = report["segments"]
        if not rows or len(report["continuity"]) != len(rows):
            raise ValueError("段记录缺失")
        ids = [row["segment"] for row in rows]
        if ids != [entry["segment"] for entry in report["continuity"]] or len(set(ids)) != len(ids):
            raise ValueError("段身份不匹配")
        pairs = [(item["segment"], item["hours"]) for item in report["recovery"]]
        if pairs != [(segment, duration) for segment in ids[1:] for duration in config["recovery_hours"]]:
            raise ValueError("重启比较缺失")
        boundaries = {}
        for item in report["recovery"]:
            fields = set(rows[0]["conditions"]["delta_correlation"]) | {"voltage_v"}
            for key in ("instant_changes", "cumulative_changes", "last_hour_changes"):
                if key not in item:
                    raise ValueError("缺失重启变化字段")
                changes = item[key]
                if changes is None and key != "instant_changes":
                    continue
                if not isinstance(changes, dict) or set(changes) != fields or not all(
                        type(value) in (float,int) and isfinite(value) for value in changes.values()):
                    raise ValueError("重启变化字段无效")
            before = coverage_available(item.get("before_coverage"))
            cumulative = coverage_available(item.get("cumulative_coverage"))
            last = coverage_available(item.get("last_hour_coverage"))
            identity = (item["instant_changes"], item["before_coverage"])
            if boundaries.setdefault(item["segment"], identity) != identity:
                raise ValueError("同一重启点跨时长结果不一致")
            if (item.get("changes") != item["cumulative_changes"]
                    or (item["last_hour_changes"] is not None) != (before and last)
                    or (item["cumulative_changes"] is not None) != (before and cumulative)):
                raise ValueError("重启覆盖信息不完整")
            if item["hours"] == 1 and (item["last_hour_coverage"] != item["cumulative_coverage"]
                                       or item["last_hour_changes"] != item["cumulative_changes"]):
                raise ValueError("首小时变化不一致")
            if item["downtime_h"] is not None or bool(item.get("changes")) == bool(item.get("unavailable")):
                raise ValueError("重启结果无效")
        for row in rows:
            if row["dataset"] != name or not row.get("statistics") or not row.get("conditions"):
                raise ValueError("分段统计缺失")
            if set(row["scales"]) != set(map(str, config["minutes"])):
                raise ValueError("尺度不完整")
            for scale in row["scales"].values():
                required = {"variance_ratio","count","source_rows","bands","source_bands","slope","conditions"}
                if "unavailable" in scale:
                    verify_unavailable_scale(scale)
                    continue
                if not required.issubset(scale) or any(scale[key] is None for key in required-{"variance_ratio"}):
                    raise ValueError("尺度内容缺失")
                ratio = scale["variance_ratio"]
                if (not all(isinstance(scale[key], dict) and scale[key] for key in ("bands","source_bands","conditions"))
                        or type(scale["count"]) is not int or scale["count"] < 2
                        or type(scale["source_rows"]) is not int or scale["source_rows"] < scale["count"]
                        or type(scale["slope"]) not in (int, float)
                        or (ratio is None and not scale.get("ratio_reason"))
                        or (ratio is not None and (type(ratio) not in (int,float) or ratio < 0))):
                    raise ValueError("尺度值无效")
        missing = report["reset"]["missing_segments"]
        available = [segment for segment in ids if segment not in missing]
        verify_restart(report, available, config["warmup"])
        expected = {(row["dataset"], row["split"], row["segment"], horizon)
                    for row in rows if row["segment"] in available for horizon in config["horizons"]}
        for key in ("carry", "reset"):
            windows = report[key]["windows"]
            effects = report[key]["effects"]
            if key == "carry" and report[key].get("unavailable"):
                if windows or effects or (not missing and len(ids)==1):
                    raise ValueError("跨段不可用标记冲突")
                continue
            if [entry["segment"] for entry in effects] != available:
                raise ValueError("滤波统计缺失")
            counts = {entry["segment"]: entry["warmed"] for entry in effects}
            for item in windows:
                horizon = item["horizon"]
                usable = counts[item["segment"]]
                origins = max(0, usable-config["lookback"]-horizon+1)
                if (item["usable_rows"], item["origins"], item["nonoverlap"]) != (
                        usable, origins, (origins+horizon-1)//horizon):
                    raise ValueError("窗口数错误")
            actual = {(row["dataset"], row["split"], row["segment"], row["horizon"]) for row in windows}
            if len(windows)!=len(expected) or actual!=expected:
                raise ValueError("窗口清单不匹配")
    json.dumps(reports, allow_nan=False)
