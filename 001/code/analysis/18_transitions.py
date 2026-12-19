


def compare(frames, hours, channels):
    results = []
    for left, right in zip(frames, frames[1:]):
        if any(left[key].iloc[-1] != right[key].iloc[0] for key in ("dataset_id", "split")):
            raise ValueError("MSG_002")
        previous_end = left.time_h.iloc[-1]
        before = left[left.time_h > previous_end-1]
        elapsed = right.time_h-right.time_h.iloc[0]
        if right.time_h.iloc[0] <= previous_end:
            raise ValueError("MSG_003")
        for duration in hours:
            row = dict(segment=int(right.segment_id.iloc[0]), hours=duration,
                       reference="MSG_004", downtime_h=None)
            after = right[(elapsed > 0) & (elapsed <= duration)]
            if elapsed.iloc[-1] < duration or left.time_h.iloc[-1]-left.time_h.iloc[0] < 1 or after.empty:
                row["unavailable"] = "MSG_005"
            else:
                row["changes"] = {key: float(after[key].mean()-before[key].mean())
                                  for key in ["signal_value", *channels]}
            results.append(row)
    return results
