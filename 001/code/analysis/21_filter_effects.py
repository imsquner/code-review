
import numpy as np


def summarize(frame, spectrum, span):
    results = []
    for segment, group in frame.groupby("segment_id", sort=False):
        raw = group.signal_value.to_numpy()
        row = dict(segment=int(segment), warmed=int(group.warmed.sum()), signals={})
        for key in ("signal_value", "filtered_first", "filtered_second", "deviation"):
            signal = group[key].to_numpy()
            row["signals"][key] = dict(variance=float(signal.var()), peak=float(signal.max()),
                                       peak_shift_h=int(signal.argmax()-raw.argmax()),
                                       delta_std=float(np.diff(signal).std()) if len(signal)>1 else None,
                                       bands=spectrum(signal, 1, span))
        row["start_gap_value"] = float(group.deviation.iloc[0])
        row["initial_gap_abs_value"] = float(group.deviation.iloc[:PARAM_018].abs().mean())
        row["later_gap_abs_value"] = float(group.deviation.iloc[PARAM_018:].abs().mean()) if len(group)>PARAM_018 else None
        results.append(row)
    return results
