from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

views = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()["safe_views"]


def test_training_reference():
    frame = pd.DataFrame(dict(signal_value=[1,PARAM_007], split="train", dataset_id="DSA"))
    reference = views.fit(frame)
    validation = frame.assign(split="validation", signal_value=PARAM_020)
    assert views.transform(validation, reference).standardized.tolist()==[PARAM_007,PARAM_007]
    with pytest.raises(ValueError):
        views.fit(validation)
    for bad in (validation.assign(dataset_id="DSB"), validation.assign(split="test")):
        with pytest.raises(ValueError):
            views.transform(bad, reference)
