"""先检查来源授权，再调用对应适配器，返回独立连续段。"""
import pandas as pd
from pandas.api.types import is_float_dtype, is_integer_dtype


def read(modules, mode, limits, datasets, name, split, segment, parts, start, stop, max_gap_h,
         *, expected=None, processed=None):
    modules["boundaries"].require_synthetic(mode, limits)
    modules["boundaries"].interval(name, split, segment, start, stop)
    modules["dataset_config"].validate(datasets)
    spec = datasets[name]
    fields = {"time", "voltage" if name == "FC3" else "stack_voltage", *spec["channels"]}
    if len(parts) != (1 if name == "FC3" else spec["raw_files"]):
        raise ValueError("片段数不符")
    for part in parts:
        if set(part) != fields or any(not (is_float_dtype(dtype) or is_integer_dtype(dtype)) for dtype in part.dtypes):
            raise ValueError("原始字段或类型错误")
    if (processed is None) != (name == "FC3"):
        raise ValueError("处理后来源数量错误")
    manifest = modules["source_manifest"]
    tagged = manifest.identify(name, split, segment, parts)
    manifest.verify(manifest.payloads(tagged, processed), expected)
    options = {"offset_h": start, "segment": segment} if name == "FC3" else {"max_gap_h": max_gap_h}
    raw = modules[name.lower()+"_reader"].normalize(tagged, **options)
    frame = modules["schema"].canonical(raw, name, split, segment, spec)
    identity = ["source_file", "source_row", "raw_time"]
    if not frame[identity].equals(pd.concat(tagged, ignore_index=True)[identity]):
        raise ValueError("适配器改变来源行")
    frame["source_sha256"] = frame.source_file.map(expected)
    if processed is not None:
        modules["integrity_check"].compare(frame, processed, ["time_h", "voltage_v", *spec["channels"]], atol=0)
        frame["processed_sha256"] = expected["processed"]
    modules["raw_validator"].validate(frame, spec["channels"])
    modules["boundaries"].check(frame.time_h, start, stop)
    modules["timebase"].inspect(frame.time_h, max_gap_h=max_gap_h)
    return frame
