


def check_segments(frames, name, split):
    seen = set()
    for frame in frames:
        segment = frame.segment_id.iloc[0]
        if segment in seen or not frame.dataset_id.eq(name).all() or not frame.split.eq(split).all():
            raise ValueError("MSG_060")
        seen.add(segment)
    if not seen:
        raise ValueError("MSG_061")
