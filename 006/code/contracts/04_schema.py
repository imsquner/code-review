"""连续段以数据集、划分、段号共同标识。"""


def canonical(frame, name, split, segment, spec):
    if split not in ("train", "validation") or type(segment) is not int or segment < 1:
        raise ValueError("划分或段号非法")
    fields = ["time_h", "voltage_v", *spec["channels"]]
    required = [*fields, "source_file", "source_row", "raw_time", "segment_id"]
    if not frame.columns.is_unique or not set(required) <= set(frame) <= set(required) | {"source_end_h"}:
        raise ValueError(f"{name} 字段不匹配")
    if frame.segment_id.isna().any() or not frame.segment_id.eq(segment).all():
        raise ValueError("段号不匹配")
    values = frame.astype({key: "float64" for key in fields}).reset_index(drop=True)
    if "source_end_h" not in values:
        values["source_end_h"] = values["time_h"]
    return values.assign(dataset_id=name, split=split)
