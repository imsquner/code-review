


def canonical(frame, name, split, segment, spec):
    if split not in ("train", "validation") or type(segment) is not int or segment < 1:
        raise ValueError("MSG_025")
    fields = ["time_h", "signal_value", *spec["channels"]]
    allowed = set(fields) | {"segment_id", "source_end_h"}
    if not frame.columns.is_unique or not set(fields).issubset(frame.columns) or not set(frame.columns).issubset(allowed):
        raise ValueError(f"{name} MSG_026")
    values = frame[[*fields, *[key for key in ("segment_id", "source_end_h") if key in frame]]].astype(
        {key: "float64" for key in fields}
    ).reset_index(drop=True)
    if "segment_id" not in values:
        values["segment_id"] = segment
    if "source_end_h" not in values:
        values["source_end_h"] = values["time_h"]
    return values.assign(dataset_id=name, split=split, segment_id=segment)
