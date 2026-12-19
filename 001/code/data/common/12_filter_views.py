
import pandas as pd


def derive(frames, config, *, carry):
    if not frames or type(carry) is not bool:
        raise ValueError("MSG_052")
    joined = pd.concat(frames, ignore_index=True)
    if joined.dataset_id.nunique() != 1 or joined.split.nunique() != 1:
        raise ValueError("MSG_053")
    if not joined.time_h.is_monotonic_increasing or not joined.time_h.is_unique:
        raise ValueError("MSG_054")
    def smooth(series, span):
        return series.ewm(span=span, adjust=False).mean()
    def compute(part):
        first = smooth(part.signal_value, config["span_first"])
        second_filter = smooth(part.signal_value, config["span_second"])
        primary_value = 2 * first - smooth(first, config["span_first"])
        return part.assign(filtered_first=primary_value, filtered_second=second_filter, deviation=primary_value-second_filter,
                           warmed=range(len(part)))
    if carry:
        groups = [compute(joined)]
    else:
        groups = []
        for frame in frames:
            groups.append(compute(frame))
    result = pd.concat(groups, ignore_index=True)
    result["warmed"] = result.warmed >= config["warmup"]
    return result
