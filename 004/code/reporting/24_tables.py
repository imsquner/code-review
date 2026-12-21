"""使用已汇总结果生成长表。"""
import pandas as pd


def comparison(summary):
    return pd.DataFrame([dict(minutes=int(scale), dataset=name, variance_ratio=value,
                              equal_mean=entry.get("equal_mean"), complete=entry.get("complete"),
                              **entry.get("coverage", {}).get(name, {}))
                         for scale, entry in summary.items()
                         for name, value in entry["per_dataset"].items()])
