from hashlib import sha256
from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest


modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()
manifest = modules["source_manifest"]


def sample(name="DSB", segment=1, start=0):
    _, datasets, limits = modules["analysis_config"].load()
    parts = []
    for number in range(PARAM_007 if name == "DSA" else 1):
        times = [PARAM_037, PARAM_047] if name == "DSC" else [start+2*number, start+2*number+1]
        part = pd.DataFrame({"time": times, "primary_value" if name == "DSC" else "raw_group_value": [PARAM_069, PARAM_060]},
                            index=[PARAM_006, PARAM_070])
        for channel in datasets[name]["channels"]:
            part[channel] = [1, 2]
        parts.append(part)
    args = [modules, "synthetic", limits, datasets, name, "train", segment, parts, start, start+PARAM_027, 1]
    return args, manifest.synthetic(name, "train", segment, parts)


read = modules["source_reader"].read


@pytest.mark.parametrize("name", ["DSA", "DSB", "DSC"])
def test_identity(name):
    args, evidence = sample(name, 2 if name == "DSC" else 1, PARAM_006)
    frame = read(*args, **evidence)
    assert frame.source_row.tolist() == [PARAM_006, PARAM_070]*len(args[PARAM_045])
    assert not frame.duplicated(["source_file", "source_row"]).any()
    assert frame.source_sha256.eq(frame.source_file.map(evidence["expected"])).all()
    assert frame.time_h.iloc[:2].tolist() == [PARAM_006, PARAM_070]
    assert frame.raw_time.tolist() == [value for part in args[PARAM_045] for value in part.time]
    args[PARAM_045][0].loc[PARAM_006, "auxiliary"] += 1
    with pytest.raises(ValueError, match="SHA-256"):
        read(*args, **evidence)


@pytest.mark.parametrize("field", ["source_row", "raw_time", "auxiliary", "signal_value", "time_h"])
def test_processed_mismatch_even_with_matching_digest(field):
    args, evidence = sample()
    processed = evidence["processed"]
    processed.loc[0, field] += PARAM_023
    with pytest.raises(ValueError, match="SHA-256"):
        read(*args, **evidence)
    evidence["expected"]["processed"] = sha256(manifest.payloads([], processed)["processed"]).hexdigest()
    with pytest.raises(ValueError, match="MSG_037_MSG_038_MSG_147_|MSG_035_MSG_036_MSG_012_MSG_098_MSG_122_"):
        read(*args, **evidence)


@pytest.mark.parametrize("name,start,segment", [("DSA", PARAM_082, 1), ("DSB", PARAM_083, 1), ("DSC", 0, PARAM_084)])
def test_boundaries(name, start, segment):
    args, evidence = sample(name, segment, start)
    with pytest.raises(ValueError, match="MSG_177_MSG_178_|MSG_018_MSG_165_"):
        read(*args, **evidence)


def test_config_and_missing_evidence():
    args, evidence = sample()
    with pytest.raises(ValueError):
        read(*args)
    args[PARAM_007]["DSB"]["channels"][-1] = "other_3"
    with pytest.raises(ValueError, match="MSG_087_MSG_088_"):
        read(*args, **evidence)


def test_overlapping_segments():
    frames = []
    for segment in (1, 2):
        args, evidence = sample("DSC", segment)
        frames.append(read(*args, **evidence))
    with pytest.raises(ValueError, match="MSG_195_MSG_244_"):
        modules["assertions"].check_segments(frames, "DSC", "train")
