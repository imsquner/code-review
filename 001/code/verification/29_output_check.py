
import json


def verify(reports, config):
    if set(reports) != {"DSA", "DSB", "DSC"}:
        raise ValueError("MSG_065")
    for report in reports.values():
        rows = report["segments"]
        if not rows or len(report["continuity"]) != len(rows):
            raise ValueError("MSG_066")
        for row in rows:
            if set(row["scales"]) != set(map(str, config["minutes"])):
                raise ValueError("MSG_067")
        expected = {(row["dataset"], row["split"], row["segment"], horizon)
                    for row in rows for horizon in config["lengths"]}
        for key in ("carry", "reset"):
            windows = report[key]["windows"]
            actual = {(row["dataset"], row["split"], row["segment"], row["horizon"]) for row in windows}
            if len(windows)!=len(expected) or actual!=expected:
                raise ValueError("MSG_068")
    json.dumps(reports, allow_nan=False)
