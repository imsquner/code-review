


def read(modules, mode, limits, datasets, name, split, segment, parts, start, stop, max_gap_h):
    modules["boundaries"].require_synthetic(mode, limits)
    spec = datasets[name]
    options = {"offset_h": start} if name == "DSC" else {"max_gap_h": max_gap_h}
    raw = modules[name.lower()+"_reader"].normalize(parts, **options)
    frame = modules["schema"].canonical(raw, name, split, segment, spec)
    if name == "DSC":
        frame["segment_id"] = segment
    modules["raw_validator"].validate(frame, spec["channels"])
    modules["boundaries"].check(frame.time_h, start, stop)
    modules["timebase"].inspect(frame.time_h, max_gap_h=max_gap_h)
    return frame
