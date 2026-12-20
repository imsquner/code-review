
from math import isfinite
from statistics import fmean


def compare(reports, config):
    if set(reports) != {"DSA", "DSB", "DSC"}:
        raise ValueError("MSG_107_MSG_108_MSG_035_MSG_036_MSG_109_MSG_110_MSG_111_MSG_112_MSG_113_MSG_114_MSG_115_")
    splits = {row["split"] for segments in reports.values() for row in segments}
    if len(splits) != 1 or not splits <= {"train", "validation"}:
        raise ValueError("MSG_032_MSG_033_MSG_034_MSG_039_MSG_017_MSG_040_MSG_041_")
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
                                         reason=scale.get("unavailable") or scale.get("ratio_reason") or "MSG_004_MSG_116_MSG_005_MSG_081_MSG_082_MSG_040_"))
                elif not isfinite(ratio) or ratio < 0:
                    raise ValueError("MSG_081_MSG_082_MSG_040_MSG_064_MSG_117_")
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
