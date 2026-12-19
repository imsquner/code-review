
import pandas as pd


def comparison(summary):
    return pd.DataFrame([dict(minutes=int(scale), dataset=name, variance_ratio=value)
                         for scale, entry in summary.items()
                         for name, value in entry["per_dataset"].items()])
