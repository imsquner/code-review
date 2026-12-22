from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

views = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()["safe_views"]


def test_training_reference():
    frame = pd.DataFrame(dict(voltage_v=[1,3], split="train", dataset_id="FC1", time_h=[0,1], segment_id=1))
    with pytest.raises(ValueError):
        views.fit(frame.iloc[::-1])
    reference = views.fit(frame)
    validation = frame.assign(split="validation", voltage_v=5, time_h=[2,3])
    for times in ([0,1], [1,2], [-2,-1]):
        with pytest.raises(ValueError):
            views.transform(validation.assign(time_h=times), reference)
    assert views.transform(validation, reference).standardized.tolist()==[3,3]
    with pytest.raises(ValueError):
        views.fit(validation)
    for bad in (validation.assign(dataset_id="FC2"), validation.assign(split="test")):
        with pytest.raises(ValueError):
            views.transform(bad, reference)
