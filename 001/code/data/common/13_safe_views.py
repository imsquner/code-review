
import numpy as np


def fit(train):
    if not train.split.eq("train").all() or train.dataset_id.nunique() != 1:
        raise ValueError("MSG_055")
    primary_value = train.signal_value
    reference, mean, scale = primary_value.iloc[0], primary_value.mean(), primary_value.std(ddof=0)
    if not np.isfinite([reference, mean, scale]).all() or reference == 0 or scale <= 0:
        raise ValueError("MSG_056")
    return train.dataset_id.iloc[0], reference, mean, scale


def transform(frame, stats):
    name, reference, mean, scale = stats
    if not frame.dataset_id.eq(name).all() or not frame.split.isin(["train", "validation"]).all():
        raise ValueError("MSG_057")
    return frame.assign(relative_pct=PARAM_034 * (frame.signal_value/reference - 1),
                        standardized=(frame.signal_value-mean)/scale)
