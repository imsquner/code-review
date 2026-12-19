
def summarize(modules, frames, spec, config, reference):
    channels = spec["channels"]
    compare = modules["sampling_scales"]
    aggregate = modules["resampling"].aggregate
    conditions = modules["auxiliary_stats"].summarize
    segments, hourly = [], []
    for frame in frames:
        view = modules["safe_views"].transform(frame, reference)
        for split, part in frame.groupby("split", sort=False):
            hour, detail = aggregate(part, PARAM_000, channels)
            if hour is None or len(hour)<2:
                raise ValueError("MSG_059")
            hourly.append(hour)
        segments.append(dict(dataset=frame.dataset_id.iloc[0], split=frame.split.iloc[0],
                             segment=int(frame.segment_id.iloc[0]), hour_check=detail,
                             statistics=modules["basic_statistics"].summarize(view, [*channels,"relative_pct","standardized"]),
                             conditions=conditions(frame, channels),
                             scales=compare.compare(frame, config, channels, aggregate, conditions)))
    report = dict(segments=segments, continuity=modules["continuity"].summarize(frames),
                  transitions=modules["transitions"].compare(frames, config["transitions_hours"], channels))
    for strategy, carry in (("carry", True), ("reset", False)):
        filtered = modules["filter_views"].derive(hourly, config, carry=carry)
        effected = modules["filter_effects"].summarize(filtered, compare.spectrum, config["welch_hours"])
        windows = modules["window_feasibility"].count(filtered, config)
        report[strategy] = dict(effects=effected, windows=windows)
    return report
