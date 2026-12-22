"""原始、平滑和偏差信号按段对齐，峰值位置差只作描述。"""
import numpy as np


def summarize(frame, spectrum, span):
    results = []
    for segment, group in frame.groupby("segment_id", sort=False):
        steady = group.loc[group.warmed]
        raw = steady.voltage_v.to_numpy()
        row = dict(segment=int(segment), warmed=len(steady), signals={},
                   restart_rows=int(group.restart_phase.sum()), scope="warmed_only")
        if steady.empty:
            row["unavailable"] = "无预热后样本"
        for key in ("voltage_v", "dema5", "ema9", "deviation"):
            if steady.empty:
                break
            signal = steady[key].to_numpy()
            row["signals"][key] = dict(variance=float(signal.var()), peak=float(signal.max()),
                                       peak_shift_h=int(signal.argmax()-raw.argmax()),
                                       delta_std=float(np.diff(signal).std()) if len(signal)>1 else None,
                                       bands=spectrum(signal, 1, span))
        row["start_gap_v"] = float(group.deviation.iloc[0])
        initial = group.loc[~group.warmed, "deviation"]
        row["initial_gap_abs_v"] = float(initial.abs().mean()) if len(initial) else None
        row["later_gap_abs_v"] = float(steady.deviation.abs().mean()) if len(steady) else None
        results.append(row)
    return results
