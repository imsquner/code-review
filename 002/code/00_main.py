
import argparse
from pathlib import Path
from types import ModuleType
import tokenize

import numpy as np
import pandas as pd


GROUPS = {
    "config": "analysis_config dataset_config",
    "contracts": "source_manifest schema boundaries",
    "data/adapters": "dsa_reader dsb_reader dsc_reader",
    "data/common": "raw_validator timebase resampling filter_views safe_views artifact_store",
    "data": "source_reader",
    "analysis": "basic_statistics continuity boundary_changes sampling_scales auxiliary_stats filter_effects window_feasibility comparability",
    "reporting": "tables figures report_data",
    "verification": "assertions integrity_check output_check",
}


def load_modules():
    modules = {}
    for directory, names in GROUPS.items():
        for name in names.split():
            path = Path(__file__).parent / directory / f"{len(modules)+1:02d}_{name}.py"
            module = ModuleType(name)
            module.__file__ = str(path)
            with tokenize.open(path) as stream:
                source = stream.read()
            exec(compile(source, str(path), "exec"), module.__dict__)
            modules[name] = module
    return modules


def synthetic_parts(name, spec, start, rng):
    hours = np.arange(PARAM_000*PARAM_001+1)/PARAM_000
    raw = pd.DataFrame({"time": hours*PARAM_002 if name=="DSC" else start+hours,
                        "primary_value" if name=="DSC" else "raw_group_value":
                        PARAM_003-PARAM_004*hours+PARAM_005*np.sin(hours)+rng.normal(0, PARAM_004, len(hours))})
    for channel in spec["channels"]:
        raw[channel] = rng.integers(1, PARAM_006, len(hours))
    if name == "DSA":
        return [raw.iloc[index].copy() for index in np.array_split(np.arange(len(raw)), PARAM_007)]
    return [raw]


def self_check():
    modules = load_modules()
    config, datasets, limits = modules["analysis_config"].load()
    modules["dataset_config"].validate(datasets)
    rng = np.random.default_rng(config["synthetic_seed"])
    reports = {}
    for name, spec in datasets.items():
        frames = []
        segment_count = 2 if name=="DSC" else 1
        for segment in range(1, segment_count+1):
            start = (segment - 1) * PARAM_008
            parts = synthetic_parts(name, spec, start, rng)
            evidence = modules["source_manifest"].synthetic(name, "train", segment, parts)
            frame = modules["source_reader"].read(modules, "synthetic", limits, datasets, name,
                                                   "train", segment, parts, start, start+PARAM_009, PARAM_010, **evidence)
            frames.append(frame)
        modules["assertions"].check_segments(frames, name, "train")
        reference = modules["safe_views"].fit(pd.concat(frames, ignore_index=True))
        reports[name] = modules["report_data"].summarize(modules, frames, spec, config, reference)
    modules["output_check"].verify(reports, config)
    summary = modules["comparability"].compare(
        {name: entry["segments"] for name, entry in reports.items()}, config)
    return reports, modules["tables"].comparison(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--synthetic-check", action="store_true", required=True)
    parser.parse_args()
    self_check()
    print("bundle_cfg synthetic checks passed. Real data disabled.")
