from hashlib import sha256
from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest


modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()
manifest = modules["source_manifest"]


def sample(name="FC2", segment=1, start=0):
    _, datasets, limits = modules["analysis_config"].load()
    parts = []
    for number in range(3 if name == "FC1" else 1):
        times = [20, 3620] if name == "FC3" else [start+2*number, start+2*number+1]
        part = pd.DataFrame({"time": times, "voltage" if name == "FC3" else "stack_voltage": [3., 2.]},
                            index=[10, 11])
        for channel in datasets[name]["channels"]:
            part[channel] = [1, 2]
        parts.append(part)
    args = [modules, "synthetic", limits, datasets, name, "train", segment, parts, start, start+6, 1]
    return args, manifest.synthetic(name, "train", segment, parts)


read = modules["source_reader"].read


@pytest.mark.parametrize("name", ["FC1", "FC2", "FC3"])
def test_identity(name):
    args, evidence = sample(name, 2 if name == "FC3" else 1, 10)
    frame = read(*args, **evidence)
    assert frame.source_row.tolist() == [10, 11]*len(args[7])
    assert not frame.duplicated(["source_file", "source_row"]).any()
    assert frame.source_sha256.eq(frame.source_file.map(evidence["expected"])).all()
    assert frame.time_h.iloc[:2].tolist() == [10, 11]
    assert frame.raw_time.tolist() == [value for part in args[7] for value in part.time]
    args[7][0].loc[10, "current"] += 1
    with pytest.raises(ValueError, match="SHA-256"):
        read(*args, **evidence)


@pytest.mark.parametrize("field", ["source_row", "raw_time", "current", "voltage_v", "time_h"])
def test_processed_mismatch_even_with_matching_digest(field):
    args, evidence = sample()
    processed = evidence["processed"]
    processed.loc[0, field] += 5
    with pytest.raises(ValueError, match="SHA-256"):
        read(*args, **evidence)
    evidence["expected"]["processed"] = sha256(manifest.payloads([], processed)["processed"]).hexdigest()
    with pytest.raises(ValueError, match="来源行|数据不一致"):
        read(*args, **evidence)


@pytest.mark.parametrize("name,start,segment", [("FC1", 920, 1), ("FC2", 813, 1), ("FC3", 0, 17)])
def test_boundaries(name, start, segment):
    args, evidence = sample(name, segment, start)
    with pytest.raises(ValueError, match="上限|段号"):
        read(*args, **evidence)


def test_config_and_missing_evidence():
    args, evidence = sample()
    with pytest.raises(ValueError):
        read(*args)
    args[3]["FC2"]["channels"][-1] = "temp_anode_endplate"
    with pytest.raises(ValueError, match="工况"):
        read(*args, **evidence)


def test_overlapping_segments():
    frames = []
    for segment in (1, 2):
        args, evidence = sample("FC3", segment)
        frames.append(read(*args, **evidence))
    with pytest.raises(ValueError, match="交叠"):
        modules["assertions"].check_segments(frames, "FC3", "train")
