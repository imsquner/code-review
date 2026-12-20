


def canonical(frame, name, split, segment, spec):
    if split not in ("train", "validation") or type(segment) is not int or segment < 1:
        raise ValueError("MSG_039_MSG_017_MSG_022_MSG_018_MSG_165_MSG_064_MSG_117_")
    fields = ["time_h", "signal_value", *spec["channels"]]
    required = [*fields, "source_file", "source_row", "raw_time", "segment_id"]
    if not frame.columns.is_unique or not set(required) <= set(frame) <= set(required) | {"source_end_h"}:
        raise ValueError(f"{name} MSG_163_MSG_018_MSG_012_MSG_054_MSG_055_")
    if frame.segment_id.isna().any() or not frame.segment_id.eq(segment).all():
        raise ValueError("MSG_018_MSG_165_MSG_012_MSG_054_MSG_055_")
    values = frame.astype({key: "float64" for key in fields}).reset_index(drop=True)
    if "source_end_h" not in values:
        values["source_end_h"] = values["time_h"]
    return values.assign(dataset_id=name, split=split)
