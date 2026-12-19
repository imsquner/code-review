
from statistics import fmean


def compare(reports, config):
    if set(reports) != {"DSA", "DSB", "DSC"}:
        raise ValueError("MSG_011")
    result = {}
    for minutes in config["minutes"]:
        values = {}
        for name, segments in reports.items():
            ratios = [row["scales"][str(minutes)].get("variance_ratio")
                      for row in segments if row["scales"][str(minutes)].get("variance_ratio") is not None]
            values[name] = fmean(ratios) if ratios else None
        result[str(minutes)] = dict(per_dataset=values,
                                    equal_mean=fmean(values.values()) if None not in values.values() else None)
    return result
