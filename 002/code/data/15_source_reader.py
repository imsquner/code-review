
import pandas as pd
from pandas.api.types import is_float_dtype, is_integer_dtype


def read(modules, mode, limits, datasets, name, split, segment, parts, start, stop, max_gap_h,
         *, expected=None, processed=None):
    modules["boundaries"].require_synthetic(mode, limits)
    modules["boundaries"].interval(name, split, segment, start, stop)
    modules["dataset_config"].validate(datasets)
    spec = datasets[name]
    fields = {"time", "primary_value" if name == "DSC" else "raw_group_value", *spec["channels"]}
    if len(parts) != (1 if name == "DSC" else spec["raw_files"]):
        raise ValueError("MSG_185_MSG_018_MSG_035_MSG_012_MSG_157_")
    for part in parts:
        if set(part) != fields or any(not (is_float_dtype(dtype) or is_integer_dtype(dtype)) for dtype in part.dtypes):
            raise ValueError("MSG_075_MSG_076_MSG_163_MSG_018_MSG_022_MSG_186_MSG_187_MSG_105_MSG_106_")
    if (processed is None) != (name == "DSC"):
        raise ValueError("MSG_188_MSG_189_MSG_094_MSG_037_MSG_038_MSG_035_MSG_091_MSG_105_MSG_106_")
    manifest = modules["source_manifest"]
    tagged = manifest.identify(name, split, segment, parts)
    manifest.verify(manifest.payloads(tagged, processed), expected)
    options = {"offset_h": start, "segment": segment} if name == "DSC" else {"max_gap_h": max_gap_h}
    raw = modules[name.lower()+"_reader"].normalize(tagged, **options)
    frame = modules["schema"].canonical(raw, name, split, segment, spec)
    identity = ["source_file", "source_row", "raw_time"]
    if not frame[identity].equals(pd.concat(tagged, ignore_index=True)[identity]):
        raise ValueError("MSG_190_MSG_055_MSG_191_MSG_126_MSG_089_MSG_037_MSG_038_MSG_147_")
    frame["source_sha256"] = frame.source_file.map(expected)
    if processed is not None:
        modules["integrity_check"].compare(frame, processed, ["time_h", "signal_value", *spec["channels"]], atol=0)
        frame["processed_sha256"] = expected["processed"]
    modules["raw_validator"].validate(frame, spec["channels"])
    modules["boundaries"].check(frame.time_h, start, stop)
    modules["timebase"].inspect(frame.time_h, max_gap_h=max_gap_h)
    return frame
