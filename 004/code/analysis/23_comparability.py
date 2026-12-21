"""只比较无量纲量。段内方差比先按段等权，再按数据集等权。"""
from math import isfinite
from statistics import fmean


def compare(reports, config):
    if set(reports) != {"FC1", "FC2", "FC3"}:
        raise ValueError("三个数据集必须全部报告")
    splits = {row["split"] for segments in reports.values() for row in segments}
    if len(splits) != 1 or not splits <= {"train", "validation"}:
        raise ValueError("禁止跨划分比较")
    result = {}
    for minutes in config["minutes"]:
        values = {}
        coverage = {}
        for name, segments in reports.items():
            ratios, excluded = [], []
            for row in segments:
                scale = row["scales"][str(minutes)]
                ratio = scale.get("variance_ratio")
                if ratio is None or scale.get("unavailable") or scale.get("sparse"):
                    excluded.append(dict(segment=row.get("segment"), split=row.get("split"),
                                         reason=scale.get("unavailable") or scale.get("ratio_reason") or "无有效方差比"))
                elif not isfinite(ratio) or ratio < 0:
                    raise ValueError("方差比非法")
                else:
                    ratios.append(ratio)
            coverage[name] = dict(valid_segments=len(ratios), total_segments=len(segments),
                                  coverage_ratio=len(ratios)/len(segments) if segments else None,
                                  excluded=excluded)
            values[name] = fmean(ratios) if ratios else None
        complete = all(entry["coverage_ratio"] == 1 for entry in coverage.values())
        result[str(minutes)] = dict(per_dataset=values, coverage=coverage, complete=complete,
                                    equal_mean=fmean(values.values()) if complete else None)
    return result
