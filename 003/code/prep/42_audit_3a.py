









from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, MAX_EMAX, MIN_EMIN, ROUND_CEILING, localcontext
import io
import json
import math
from pathlib import Path
import sys
from typing import Any

import numpy as np

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

REQUIRED_IEEE_CANONICAL = (
    "time_h",
    "signal_value",
    "auxiliary_val",
    "s1_flow",
    "s2_press",
    "sensor_3",
)

REQUIRED_DSC_CANONICAL = (
    "time",
    "signal_value",
    "auxiliary_val",
    "other_1",
    "other_2",
    "other_3",
)

EXPECTED_DSC_UNITS = {
    "time": "s",
    "signal_value": "V",
    "auxiliary_val": "A",
    "other_1": "U_OTHER1",
    "other_2": "U_OTHER2",
    "other_3": "MSG_081_C",
}


def _import_sibling(stem: str):
    import importlib.util

    name = f"suite_x_prep_{stem}"
    if name in sys.modules:
        return sys.modules[name]
    path = THIS_DIR / f"{stem}.py"
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"MSG_075_MSG_116_MSG_078_MSG_117_MSG_011_MSG_009_MSG_114_MSG_115_: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_local_cfg_and_scanner():
    return _import_sibling("40_prep_config"), _import_sibling("41_stream_boundary")


def _finite_or_none(value: Any) -> float | None:
    if value is None:
        return None
    fval = float(value)
    return fval if math.isfinite(fval) else None


def _parse_decimal_finite(raw: str) -> Decimal | None:
    text = raw.strip()
    if not text:
        return None
    try:
        dec = Decimal(text)
    except InvalidOperation:
        return None
    return dec if dec.is_finite() else None


def _decimal_abs_diff_le(a: Decimal, b: Decimal, tol: Decimal) -> bool:
    """MSG_282_MSG_274_MSG_283_MSG_048_ |a - b| <= tolMSG_012_MSG_022_MSG_182_MSG_284_MSG_285_MSG_286_MSG_231_MSG_164_MSG_116_MSG_287_MSG_164_MSG_288_MSG_075_MSG_289_MSG_085_MSG_290_MSG_291_MSG_013_MSG_101_
    MSG_292_MSG_216_ ROUND_CEILINGMSG_265_MSG_293_ tol MSG_206_MSG_123_MSG_293_MSG_179_MSG_282_MSG_089_MSG_294_MSG_282_MSG_274_MSG_034_MSG_295_MSG_132_MSG_014_ceil(hi - lo) <= tol MSG_293_MSG_070_MSG_140_MSG_293_MSG_282_MSG_274_MSG_288_ <= tolMSG_101_
    """
    if a == b:
        return True
    lo, hi = (a, b) if a <= b else (b, a)
    prec = max(
        PARAM_021,
        len(lo.as_tuple().digits) + len(hi.as_tuple().digits) + len(tol.as_tuple().digits) + PARAM_005,
    )
    with localcontext() as ctx:
        ctx.prec = prec
        ctx.rounding = ROUND_CEILING
        ctx.Emax = MAX_EMAX
        ctx.Emin = MIN_EMIN
        return (hi - lo) <= tol


def _load_locks(dsa2_lock_path: Path, dsc_identity_path: Path, dsc_windows_path: Path) -> dict[str, Any]:
    for lock_path in (dsa2_lock_path, dsc_identity_path, dsc_windows_path):
        if not Path(lock_path).is_file():
            raise FileNotFoundError(f"MSG_296_MSG_297_MSG_189_MSG_104_MSG_105_MSG_106_MSG_107_: {lock_path}")
    dsa2_raw = json.loads(Path(dsa2_lock_path).read_text(encoding="utf-8"))
    dsa2_map = {str(entry["path"]).replace("\\", "/"): entry for entry in dsa2_raw}
    dsc_id_raw = json.loads(Path(dsc_identity_path).read_text(encoding="utf-8"))
    dsc_id_map = {str(entry["name"]): entry for entry in dsc_id_raw["source_pairs"]}
    dsc_win_raw = json.loads(Path(dsc_windows_path).read_text(encoding="utf-8"))
    return {
        "dsa2_map": dsa2_map,
        "dsc_id_map": dsc_id_map,
        "dsc_windows": dsc_win_raw,
        "paths": {
            "dsa2_lock": str(dsa2_lock_path),
            "dsc_identity": str(dsc_identity_path),
            "dsc_windows": str(dsc_windows_path),
        },
    }


def _verify_dsc_historical_splits(dsc_windows: dict[str, Any], cfg_mod: Any) -> dict[str, Any]:
    summary = dsc_windows["summary"]
    per_horizon: dict[str, Any] = {}
    all_test_segs: list[int] = []
    all_val_segs: list[int] = []
    for horizon in ("3", "6", "12"):
        item = summary[horizon]
        tr = [int(x) for x in item["train"]["segments"]]
        va = [int(x) for x in item["validation"]["segments"]]
        te = [int(x) for x in item["test"]["segments"]]
        all_val_segs.extend(va)
        all_test_segs.extend(te)
        per_horizon[horizon] = {
            "train_segments": tr,
            "val_segments": va,
            "test_segments": te,
            "train_origin_range_h": [item["train"]["origin_start_h"], item["train"]["origin_end_h"]],
            "val_origin_range_h": [item["validation"]["origin_start_h"], item["validation"]["origin_end_h"]],
            "test_origin_range_h": [item["test"]["origin_start_h"], item["test"]["origin_end_h"]],
        }
    min_test_seg = min(all_test_segs)
    min_val_seg = min(all_val_segs)
    if min_test_seg != PARAM_006:
        raise RuntimeError(f"DSC MSG_296_MSG_297_MSG_189_MSG_048_MSG_051_MSG_298_MSG_299_MSG_300_MSG_130_MSG_010_MSG_301_ 17MSG_014_MSG_138_MSG_139_MSG_023_ {min_test_seg}")
    expected_train = list(cfg_mod.DSC_SEGMENT_SPLITS["train"])
    expected_val = list(cfg_mod.DSC_SEGMENT_SPLITS["validation"])
    expected_excl = list(cfg_mod.DSC_SEGMENT_SPLITS["locked_excluded"])
    derived_train = list(range(1, min_val_seg))
    derived_val = list(range(min_val_seg, min_test_seg))
    if derived_train != expected_train or derived_val != expected_val:
        raise RuntimeError(
            f"DSC MSG_296_MSG_297_MSG_302_MSG_172_MSG_071_MSG_268_MSG_054_MSG_010_MSG_064_MSG_273_: derived_train={derived_train}, derived_val={derived_val}"
        )
    seg_rows_map: dict[int, int] = {}
    for s in dsc_windows["segments"]:
        seg_num = int(s["segment"])
        if seg_num in seg_rows_map:
            raise RuntimeError(f"DSC MSG_296_MSG_297_MSG_221_MSG_039_MSG_303_MSG_231_MSG_145_MSG_123_MSG_251_MSG_215_MSG_130_MSG_142_: {seg_num}")
        seg_rows_map[seg_num] = int(s["raw_rows"])
    missing_segs = [seg for seg in range(1, PARAM_022) if seg not in seg_rows_map]
    if missing_segs:
        raise RuntimeError(f"DSC MSG_296_MSG_297_MSG_221_MSG_039_MSG_303_MSG_231_MSG_106_MSG_304_MSG_130_MSG_155_MSG_164_MSG_162_MSG_163_: {missing_segs}")
    return {
        "per_horizon": per_horizon,
        "conservative_train_segments": derived_train,
        "conservative_val_segments": derived_val,
        "locked_excluded_segments": expected_excl,
        "min_test_segment": int(min_test_seg),
        "historical_segment_raw_rows": seg_rows_map,
        "note": (
            "hist_ref MSG_296_MSG_297_MSG_166_MSG_171_MSG_305_MSG_306_MSG_221_MSG_039_MSG_169_MSG_193_ 2 MSG_130_MSG_199_MSG_300_MSG_014_MSG_193_ 1 MSG_130_MSG_307_MSG_308_MSG_309_MSG_179_MSG_310_MSG_311_MSG_256_MSG_300_MSG_179_MSG_244_MSG_043_"
            "P3/P6 MSG_312_MSG_193_ 15 MSG_130_MSG_011_MSG_132_MSG_038_MSG_149_MSG_192_ train MSG_071_ validationMSG_014_MSG_313_MSG_314_MSG_220_ raw MSG_031_MSG_112_MSG_128_MSG_315_MSG_194_MSG_316_MSG_075_MSG_251_MSG_291_MSG_317_MSG_172_MSG_265_"
            "train=1..14, validation=15..16, locked_excluded=17..20MSG_012_MSG_193_ 17..20 MSG_130_MSG_074_MSG_164_MSG_077_MSG_155_MSG_156_MSG_157_MSG_013_MSG_101_"
        ),
    }


def _compute_column_diff_exact(
    left_vals: list[str],
    right_vals: list[str],
    source_meta: list[tuple[str, int]] | None,
    times_str: list[str],
) -> dict[str, Any]:
    """MSG_256_MSG_318_MSG_121_MSG_146_MSG_271_ + Decimal MSG_182_MSG_284_MSG_282_MSG_089_MSG_022_MSG_319_MSG_014_MSG_320_MSG_021_ strip MSG_203_MSG_283_MSG_071_ float64 MSG_289_MSG_085_MSG_290_MSG_291_MSG_101_"""
    n = len(left_vals)
    exact_string_equal = 0
    numeric_equal_diff_fmt = 0
    nonnumeric_mismatch = 0
    mismatch_indices: list[int] = []
    numeric_diffs: list[Decimal] = []
    l_nonfinite = 0
    r_nonfinite = 0
    all_le_1e6 = True

    for i in range(n):
        ls, rs = left_vals[i], right_vals[i]
        ld, rd = _parse_decimal_finite(ls), _parse_decimal_finite(rs)
        if ld is None:
            l_nonfinite += 1
        if rd is None:
            r_nonfinite += 1
        if ls == rs:
            exact_string_equal += 1
            if ld is not None and rd is not None:
                numeric_diffs.append(Decimal(0))
            continue
        mismatch_indices.append(i)
        if ld is not None and rd is not None:
            if ld == rd:
                diff = Decimal(0)
                numeric_equal_diff_fmt += 1
            else:
                with localcontext() as ctx:
                    ctx.prec = max(PARAM_021, len(ld.as_tuple().digits) + len(rd.as_tuple().digits) + PARAM_005)
                    ctx.rounding = ROUND_CEILING
                    ctx.Emax = MAX_EMAX
                    ctx.Emin = MIN_EMIN
                    diff = abs(ld - rd)
                if not _decimal_abs_diff_le(ld, rd, Decimal("1e-6")):
                    all_le_1e6 = False
            numeric_diffs.append(diff)
        else:
            nonnumeric_mismatch += 1

    max_diff = max(numeric_diffs) if numeric_diffs else None
    sorted_diffs = sorted(numeric_diffs) if numeric_diffs else []
    p99_diff = sorted_diffs[min(len(sorted_diffs) - 1, int(PARAM_023 * len(sorted_diffs)))] if sorted_diffs else None
    med_diff = sorted_diffs[len(sorted_diffs) // 2] if sorted_diffs else None

    first_mismatch: dict[str, Any] | None = None
    if mismatch_indices:
        idx = mismatch_indices[0]
        meta_file, meta_row = source_meta[idx] if source_meta is not None else ("unknown", idx)
        first_mismatch = {
            "concat_row": idx,
            "source_file": meta_file,
            "source_row": int(meta_row),
            "time_raw": str(times_str[idx]),
            "raw_str": str(left_vals[idx]),
            "processed_str": str(right_vals[idx]),
        }
    return {
        "rows_compared": int(n),
        "raw_nonfinite_count": int(l_nonfinite),
        "processed_nonfinite_count": int(r_nonfinite),
        "exact_string_equal_count": int(exact_string_equal),
        "numeric_equal_diff_format_count": int(numeric_equal_diff_fmt),
        "nonnumeric_string_mismatch_count": int(nonnumeric_mismatch),
        "mismatch_count": int(len(mismatch_indices)),
        "max_abs_diff": str(max_diff) if max_diff is not None else None,
        "p99_abs_diff": str(p99_diff) if p99_diff is not None else None,
        "median_abs_diff": str(med_diff) if med_diff is not None else None,
        "max_abs_diff_le_1e6": bool(all_le_1e6),
        "first_mismatch": first_mismatch,
    }


def _compare_raw_and_processed(
    dataset: str,
    raw_tables: list[tuple[dict[str, Any], list[str], list[list[str]]]],
    raw_scans: list[dict[str, Any]],
    proc_cols: list[str],
    proc_rows_data: list[list[str]],
    proc_scan: dict[str, Any],
    inv_by_id: dict[str, dict[str, Any]],
    cfg_mod: Any,
) -> dict[str, Any]:
    non_empty_raw = [(src, cols, rows) for src, cols, rows in raw_tables if rows]
    header_sets = [cols for _, cols, _ in non_empty_raw]
    raw_headers_consistent = all(cols == header_sets[0] for cols in header_sets[1:]) if len(header_sets) > 1 else True
    raw_cols = header_sets[0] if header_sets else (raw_tables[0][1] if raw_tables else [])
    raw_col_map = cfg_mod.resolve_column_map(raw_cols, cfg_mod.IEEE_COLUMN_ALIASES)
    proc_col_map = cfg_mod.resolve_column_map(proc_cols, cfg_mod.IEEE_COLUMN_ALIASES)
    common_canon = sorted(set(raw_col_map["mapped"]) & set(proc_col_map["mapped"]))
    missing_required_common = sorted(set(REQUIRED_IEEE_CANONICAL) - set(common_canon))

    total_raw_bytes = sum(inv_by_id[s["source_id"]]["size_bytes"] for s, _, _ in raw_tables)
    dev_raw_bytes = sum(sc["dev_bytes"] for sc in raw_scans)
    total_proc_bytes = inv_by_id[proc_scan["source_id"]]["size_bytes"]
    dev_proc_bytes = proc_scan["dev_bytes"]

    raw_rows_concat: list[list[str]] = []
    meta_parts: list[tuple[str, int]] = []
    for src, _, rows in non_empty_raw:
        raw_rows_concat.extend(rows)
        meta_parts.extend([(src["source_id"], i) for i in range(len(rows))])

    raw_rows = len(raw_rows_concat)
    proc_rows = len(proc_rows_data)
    result: dict[str, Any] = {
        "dataset": dataset,
        "raw_headers_consistent_across_dev_parts": bool(raw_headers_consistent),
        "raw_delimiter": raw_scans[0]["delimiter"] if raw_scans else None,
        "processed_delimiter": proc_scan["delimiter"],
        "total_raw_bytes": int(total_raw_bytes),
        "total_processed_bytes": int(total_proc_bytes),
        "byte_ratio_total_proc_over_raw": (
            _finite_or_none(total_proc_bytes / total_raw_bytes) if total_raw_bytes > 0 else None
        ),
        "dev_raw_bytes": int(dev_raw_bytes),
        "dev_processed_bytes": int(dev_proc_bytes),
        "byte_ratio_dev_proc_over_raw": (
            _finite_or_none(dev_proc_bytes / dev_raw_bytes) if dev_raw_bytes > 0 else None
        ),
        "raw_columns_verbatim": raw_cols,
        "processed_columns_verbatim": proc_cols,
        "raw_column_mapping": raw_col_map,
        "processed_column_mapping": proc_col_map,
        "common_canonical_columns": common_canon,
        "missing_required_common_columns": missing_required_common,
        "raw_only_unmapped_columns": raw_col_map["unmapped"],
        "processed_only_unmapped_columns": proc_col_map["unmapped"],
        "dev_raw_rows": int(raw_rows),
        "dev_processed_rows": int(proc_rows),
        "row_diff_proc_minus_raw": int(proc_rows - raw_rows),
        "raw_header_bytes": int(sum(sc["header_end_byte"] for sc in raw_scans)),
        "processed_header_bytes": int(proc_scan["header_end_byte"]),
    }

    if not raw_headers_consistent:
        result["classification"] = "UNPROVEN_HEADER_MISMATCH"
        result["reason"] = "DSA MSG_321_MSG_322_MSG_199_MSG_200_MSG_172_MSG_323_MSG_034_MSG_035_MSG_010_MSG_064_MSG_273_"
        return result
    if raw_col_map["ambiguous"] or proc_col_map["ambiguous"]:
        result["classification"] = "UNPROVEN_AMBIGUOUS_COLUMNS"
        result["reason"] = "MSG_045_MSG_046_MSG_096_MSG_097_MSG_145_MSG_123_MSG_175_MSG_061_"
        return result
    if "time_h" not in raw_col_map["mapped"] or "time_h" not in proc_col_map["mapped"] or missing_required_common:
        result["classification"] = "UNPROVEN_INSUFFICIENT_COLUMNS"
        result["reason"] = f"MSG_106_MSG_304_MSG_184_MSG_136_MSG_280_MSG_011_MSG_096_MSG_097_MSG_045_: {missing_required_common}"
        return result

    rt_idx = raw_col_map["mapped"]["time_h"]["index"]
    pt_idx = proc_col_map["mapped"]["time_h"]["index"]
    raw_t_dec = [_parse_decimal_finite(r[rt_idx]) for r in raw_rows_concat]
    proc_t_dec = [_parse_decimal_finite(r[pt_idx]) for r in proc_rows_data]

    same_row_count = raw_rows == proc_rows
    same_timestamps = (
        same_row_count
        and raw_rows > 0
        and all(d is not None for d in raw_t_dec)
        and all(d is not None for d in proc_t_dec)
        and all(_decimal_abs_diff_le(raw_t_dec[i], proc_t_dec[i], Decimal("1e-12")) for i in range(raw_rows))
    )
    result["same_row_count"] = bool(same_row_count)
    result["same_timestamps_1e12"] = bool(same_timestamps)

    per_col: dict[str, Any] = {}
    if same_timestamps:
        raw_t_strs = [r[rt_idx] for r in raw_rows_concat]
        for canon in common_canon:
            r_idx = raw_col_map["mapped"][canon]["index"]
            p_idx = proc_col_map["mapped"][canon]["index"]
            per_col[canon] = _compute_column_diff_exact(
                [r[r_idx] for r in raw_rows_concat],
                [r[p_idx] for r in proc_rows_data],
                meta_parts,
                raw_t_strs,
            )
        result["per_column_diff"] = per_col
        no_extra_cols = not raw_col_map["unmapped"] and not proc_col_map["unmapped"]
        all_string_exact = all(info["mismatch_count"] == 0 for info in per_col.values())
        all_decimal_close = all(
            info["raw_nonfinite_count"] == info["processed_nonfinite_count"]
            and info["nonnumeric_string_mismatch_count"] == 0
            and info["max_abs_diff_le_1e6"]
            for info in per_col.values()
        )
        if all_string_exact and no_extra_cols:
            result["classification"] = "EXACT_MATCH"
        elif all_decimal_close:
            result["classification"] = "WITHIN_1E6_TOLERANCE_OR_EXTRA_COLS"
        else:
            result["classification"] = "MODIFIED_OR_DIVERGENT"
        return result

    
    def _quant(d: Decimal | None) -> int | None:
        return int((d * Decimal("1000000000")).to_integral_value()) if d is not None else None

    raw_first: dict[int, tuple[list[str], tuple[str, int]]] = {}
    raw_dup_keys = 0
    for i, d in enumerate(raw_t_dec):
        key = _quant(d)
        if key is None:
            continue
        if key in raw_first:
            raw_dup_keys += 1
        else:
            raw_first[key] = (raw_rows_concat[i], meta_parts[i])

    proc_first: dict[int, list[str]] = {}
    proc_dup_keys = 0
    for i, d in enumerate(proc_t_dec):
        key = _quant(d)
        if key is None:
            continue
        if key in proc_first:
            proc_dup_keys += 1
        else:
            proc_first[key] = proc_rows_data[i]

    common_keys = sorted(set(raw_first) & set(proc_first))
    only_raw = sorted(set(raw_first) - set(proc_first))
    only_proc = sorted(set(proc_first) - set(raw_first))
    result["timestamp_overlap"] = {
        "raw_duplicate_key_count": int(raw_dup_keys),
        "processed_duplicate_key_count": int(proc_dup_keys),
        "common_unique_key_count": int(len(common_keys)),
        "only_in_raw_count": int(len(only_raw)),
        "only_in_processed_count": int(len(only_proc)),
        "first_5_only_in_raw_h": [k / PARAM_024 for k in only_raw[:PARAM_025]],
        "first_5_only_in_processed_h": [k / PARAM_024 for k in only_proc[:PARAM_025]],
    }
    if not common_keys:
        result["per_column_diff_on_common_timestamps"] = {}
        result["classification"] = "UNPROVEN_ZERO_TIME_OVERLAP"
        result["reason"] = "MSG_199_MSG_200_MSG_179_MSG_244_ raw MSG_071_ processed MSG_074_MSG_280_MSG_011_MSG_132_MSG_133_MSG_324_MSG_014_MSG_075_MSG_116_MSG_195_MSG_233_MSG_011_MSG_188_"
        return result

    aligned_meta = [raw_first[k][1] for k in common_keys]
    aligned_t_str = [str(Decimal(k) / Decimal("1000000000")) for k in common_keys]
    for canon in common_canon:
        r_idx = raw_col_map["mapped"][canon]["index"]
        p_idx = proc_col_map["mapped"][canon]["index"]
        per_col[canon] = _compute_column_diff_exact(
            [raw_first[k][0][r_idx] for k in common_keys],
            [proc_first[k][p_idx] for k in common_keys],
            aligned_meta,
            aligned_t_str,
        )
    result["per_column_diff_on_common_timestamps"] = per_col

    overlap_ratio = len(common_keys) / max(1, min(len(raw_first), len(proc_first)))
    measurement_channels = [c for c in REQUIRED_IEEE_CANONICAL if c != "time_h"]
    agreeing_channels = 0
    for canon in measurement_channels:
        r_idx = raw_col_map["mapped"][canon]["index"]
        p_idx = proc_col_map["mapped"][canon]["index"]
        matches = 0
        for k in common_keys:
            ld = _parse_decimal_finite(raw_first[k][0][r_idx])
            rd = _parse_decimal_finite(proc_first[k][p_idx])
            if ld is not None and rd is not None:
                if _decimal_abs_diff_le(ld, rd, Decimal("1e-3")):
                    matches += 1
        if matches >= (len(common_keys) + 1) // 2:
            agreeing_channels += 1
    result["overlap_ratio"] = _finite_or_none(overlap_ratio)
    result["agreeing_measurement_channels_1e3"] = int(agreeing_channels)
    if overlap_ratio < PARAM_026 or agreeing_channels == 0:
        result["classification"] = "UNPROVEN_INSUFFICIENT_OVERLAP_OR_VALUE_MISMATCH"
        result["reason"] = (
            f"MSG_280_MSG_011_MSG_132_MSG_133_MSG_251_MSG_291_MSG_325_={overlap_ratio:.3f} MSG_174_MSG_064_MSG_273_MSG_051_MSG_040_MSG_326_MSG_327_MSG_164_={agreeing_channels}/5 MSG_010_MSG_168_MSG_014_MSG_075_MSG_116_MSG_195_MSG_233_MSG_011_MSG_188_"
        )
        return result

    result["classification"] = "MODIFIED_OR_DIVERGENT"
    result["reason"] = "MSG_199_MSG_200_MSG_179_MSG_244_MSG_155_MSG_164_MSG_174_MSG_132_MSG_133_MSG_324_MSG_010_MSG_064_MSG_273_"
    return result


def _inspect_timebase_and_quality(
    source: dict[str, Any],
    scan: dict[str, Any],
    columns: list[str],
    rows_data: list[list[str]],
    cfg_mod: Any,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "source_id": source["source_id"],
        "dataset": source["dataset"],
        "segment_id": source["segment_id"],
        "part_index": source["part_index"],
        "delimiter": scan["delimiter"],
        "header_rows": scan["header_rows"],
        "header_lines": scan["header_lines"],
        "columns": columns,
        "dev_row_count": int(len(rows_data)),
        "first_dev_time_h": scan["first_dev_time_h"],
        "last_dev_time_h": scan["last_dev_time_h"],
        "time_unit": source["time_unit"],
    }
    if not rows_data:
        entry["status"] = "empty_dev_prefix"
        return entry

    nonfinite_counts: dict[str, int] = {}
    first_nonfinite: dict[str, Any] | None = None
    for c_idx, col in enumerate(columns):
        bad_count = 0
        for r_idx, row in enumerate(rows_data):
            if _parse_decimal_finite(row[c_idx]) is None:
                bad_count += 1
                if first_nonfinite is None:
                    first_nonfinite = {"column": col, "row_idx": r_idx, "raw_value": row[c_idx]}
        if bad_count:
            nonfinite_counts[col] = bad_count

    t_idx = scan["time_col_idx"]
    times_raw = np.asarray([float(row[t_idx].strip()) for row in rows_data], dtype=np.float64)
    times_h = times_raw if source["time_unit"] == "h" else (times_raw - times_raw[0]) / PARAM_020
    dt_h = np.diff(times_h)
    dt_s = dt_h * PARAM_020
    dup_indices = np.flatnonzero(dt_h == 0.0)
    back_indices = np.flatnonzero(dt_h < 0.0)
    pos_dt_s = dt_s[np.isfinite(dt_s) & (dt_s > 0.0)]

    seen_t: set[float] = set()
    global_dup_rows: list[int] = []
    for idx, val in enumerate(times_h):
        if val in seen_t:
            global_dup_rows.append(idx)
        else:
            seen_t.add(val)

    large_gaps: list[dict[str, Any]] = []
    if len(dt_h):
        order = np.argsort(dt_h)[::-1][:PARAM_009]
        median_pos = float(np.median(pos_dt_s)) / PARAM_020 if pos_dt_s.size else 0.0
        for raw_idx in order:
            idx = int(raw_idx)
            gap_h = float(dt_h[idx])
            if gap_h > max(median_pos * PARAM_027, PARAM_028) or idx == int(order[0]):
                large_gaps.append({
                    "row_before": idx,
                    "row_after": idx + 1,
                    "t_before_h": _finite_or_none(times_h[idx]),
                    "t_after_h": _finite_or_none(times_h[idx + 1]),
                    "gap_h": _finite_or_none(gap_h),
                    "gap_s": _finite_or_none(gap_h * PARAM_020),
                })

    aliases = cfg_mod.DSC_COLUMN_ALIASES if source["dataset"] == "DSC" else cfg_mod.IEEE_COLUMN_ALIASES
    col_map = cfg_mod.resolve_column_map(columns, aliases)
    unit_mismatches: list[str] = []
    if source["dataset"] == "DSC":
        unit_cells = [
            u.strip()
            for u in next(csv.reader(io.StringIO(scan["header_lines"][1], newline=""), delimiter=scan["delimiter"], strict=True))
        ]
        for canon, expected_unit in EXPECTED_DSC_UNITS.items():
            hit = col_map["mapped"].get(canon)
            if hit is not None:
                c_i = hit["index"]
                actual_unit = unit_cells[c_i] if c_i < len(unit_cells) else "<missing>"
                if actual_unit != expected_unit:
                    unit_mismatches.append(f"{canon}: actual={actual_unit!r} != expected={expected_unit!r}")

    entry.update({
        "status": "inspected",
        "column_mapping": col_map,
        "dsc_unit_mismatches": unit_mismatches,
        "nonfinite_counts_by_col": nonfinite_counts,
        "first_nonfinite": first_nonfinite,
        "duplicate_timestamp_count": int(len(dup_indices)),
        "first_5_duplicate_rows": [int(x) for x in dup_indices[:PARAM_025]],
        "global_duplicate_time_count": int(len(global_dup_rows)),
        "first_5_global_duplicate_rows": [int(x) for x in global_dup_rows[:PARAM_025]],
        "backward_timestamp_count": int(len(back_indices)),
        "first_5_backward_rows": [int(x) for x in back_indices[:PARAM_025]],
        "blank_lines_skipped_in_dev": int(scan.get("blank_lines_skipped_in_dev", 0)),
        "train_reentry_detected": bool(scan.get("train_reentry_detected", False)),
        "min_dt_s": _finite_or_none(pos_dt_s.min()) if pos_dt_s.size else None,
        "median_dt_s": _finite_or_none(np.median(pos_dt_s)) if pos_dt_s.size else None,
        "p99_dt_s": _finite_or_none(np.quantile(pos_dt_s, PARAM_023)) if pos_dt_s.size else None,
        "max_dt_s": _finite_or_none(pos_dt_s.max()) if pos_dt_s.size else None,
        "top_large_gaps": large_gaps,
    })
    return entry


def _collect_blocking_issues(
    diff_report: dict[str, Any],
    timebase: dict[str, Any],
    dsa_seams: list[dict[str, Any]],
    boundary_records: list[dict[str, Any]] | None = None,
) -> list[str]:
    issues: list[str] = []
    if boundary_records is not None:
        for rec in boundary_records:
            if rec.get("scanner_locked_sensor_bytes_read", 0) > 0:
                issues.append(
                    f"{rec['source_id']} MSG_204_MSG_205_MSG_198_MSG_127_MSG_128_MSG_328_MSG_120_MSG_074_MSG_189_MSG_048_MSG_329_MSG_196_MSG_197_MSG_198_MSG_121_MSG_122_: {rec['scanner_locked_sensor_bytes_read']}"
                )
    for ds in ("DSA", "DSB"):
        item = diff_report["datasets"][ds]
        cls = item["classification"]
        if cls.startswith("UNPROVEN_"):
            issues.append(f"{ds} raw/processed MSG_011_MSG_188_MSG_275_MSG_330_MSG_260_ ({cls}): {item.get('reason')}")
        if not item.get("raw_headers_consistent_across_dev_parts", True):
            issues.append(f"{ds} MSG_199_MSG_200_MSG_172_MSG_323_MSG_034_MSG_035_MSG_010_MSG_064_MSG_273_")
        if item.get("raw_column_mapping", {}).get("ambiguous") or item.get("processed_column_mapping", {}).get("ambiguous"):
            issues.append(f"{ds} MSG_045_MSG_046_MSG_096_MSG_097_MSG_145_MSG_123_MSG_175_MSG_061_")
    for item in timebase["raw_quality"]:
        if item["status"] != "inspected":
            continue
        sid = item["source_id"]
        if item["dataset"] == "DSC":
            cmap = item["column_mapping"]
            missing_dsc = sorted(set(REQUIRED_DSC_CANONICAL) - set(cmap["mapped"]))
            if missing_dsc or cmap["ambiguous"]:
                issues.append(f"{sid} DSC MSG_326_MSG_327_MSG_106_MSG_107_MSG_174_MSG_175_MSG_061_: missing={missing_dsc}, ambiguous={cmap['ambiguous']}")
            if item.get("dsc_unit_mismatches"):
                issues.append(f"{sid} DSC MSG_004_MSG_053_MSG_155_MSG_071_MSG_308_MSG_331_MSG_010_MSG_146_: {item['dsc_unit_mismatches']}")
        if item["nonfinite_counts_by_col"]:
            issues.append(f"{sid} MSG_199_MSG_200_MSG_179_MSG_244_MSG_119_MSG_120_MSG_166_MSG_167_MSG_165_: {item['nonfinite_counts_by_col']}")
        if item["backward_timestamp_count"] > 0:
            issues.append(f"{sid} MSG_199_MSG_200_MSG_179_MSG_244_MSG_119_MSG_132_MSG_133_MSG_332_MSG_214_: {item['backward_timestamp_count']} MSG_263_")
        if item["global_duplicate_time_count"] > 0:
            issues.append(f"{sid} MSG_199_MSG_200_MSG_179_MSG_244_MSG_119_MSG_251_MSG_215_MSG_132_MSG_133_MSG_324_: {item['global_duplicate_time_count']} MSG_263_")
        if item["train_reentry_detected"]:
            issues.append(f"{sid} MSG_199_MSG_200_MSG_179_MSG_244_MSG_123_MSG_234_MSG_085_ validation MSG_144_MSG_099_MSG_333_ train MSG_190_MSG_135_")
    for seam in dsa_seams:
        if seam["seam_gap_h"] is None or seam["seam_gap_h"] <= 0:
            issues.append(f"DSA MSG_172_MSG_323_MSG_018_MSG_334_MSG_160_MSG_161_: {seam}")
    return issues


def _build_markdown_report(
    inventory: dict[str, Any],
    boundary: dict[str, Any],
    diff_report: dict[str, Any],
    timebase: dict[str, Any],
    frozen_fp: str | None,
    prep_sha: str,
) -> str:
    lines: list[str] = [
        "# suite_x MSG_335_MSG_130_ 3A MSG_336_MSG_138_ `raw` MSG_164_MSG_077_MSG_050_MSG_337_MSG_071_MSG_190_MSG_135_MSG_248_MSG_031_MSG_338_MSG_339_",
        "",
        f"> MSG_159_MSG_238_MSG_132_MSG_133_ (UTC)MSG_265_`{datetime.now(timezone.utc).isoformat()}`",
        f"> `002` MSG_102_MSG_103_MSG_287_MSG_340_MSG_265_`{frozen_fp or 'skipped (offline synthetic test)'}`",
        f"> `prep` MSG_055_MSG_113_MSG_287_MSG_340_MSG_265_`{prep_sha}`",
        f"> **MSG_206_MSG_341_MSG_017_MSG_018_MSG_342_MSG_121_MSG_234_MSG_085_ 3B (`ready_for_3b_signoff`)**MSG_265_`{boundary['ready_for_3b_signoff']}`",
        "> **MSG_127_MSG_164_MSG_039_MSG_058_MSG_343_MSG_138_MSG_252_MSG_233_**MSG_265_MSG_187_MSG_104_MSG_105_ SHA-256 MSG_023_MSG_004_MSG_211_MSG_212_MSG_010_MSG_232_MSG_233_MSG_219_MSG_234_MSG_235_MSG_239_MSG_240_MSG_248_MSG_281_MSG_012_MSG_021_MSG_010_MSG_156_MSG_113_MSG_174_MSG_156_MSG_157_MSG_189_MSG_048_MSG_329_MSG_147_MSG_236_MSG_013_MSG_043_MSG_204_MSG_205_MSG_198_MSG_126_MSG_121_MSG_122_MSG_344_MSG_192_ `time_col_idx` MSG_103_MSG_131_MSG_146_MSG_012_MSG_293_ `time_col_idx=0` MSG_132_ `scanner_locked_sensor_bytes_read=0`MSG_013_MSG_014_MSG_345_MSG_166_MSG_104_MSG_105_ `locked_zone_sensor_columns_parsed=0`MSG_043_DSC MSG_193_ 17MSG_346_20 MSG_130_MSG_140_MSG_127_MSG_128_ 3 MSG_155_MSG_034_MSG_035_MSG_101_",
        "",
    ]
    if boundary["blocking_issues"]:
        lines.extend(["## 0. MSG_337_MSG_038_MSG_210_MSG_347_MSG_348_MSG_349_ / MSG_330_MSG_260_MSG_350_", ""])
        for issue in boundary["blocking_issues"]:
            lines.append(f"- MSG_351_MSG_352_ {issue}")
        lines.append("")
    lines.extend([
        "## 1. MSG_104_MSG_105_MSG_353_MSG_052_MSG_071_MSG_241_MSG_242_MSG_248_MSG_281_",
        "",
        f"- MSG_354_MSG_207_MSG_188_MSG_104_MSG_105_MSG_002_MSG_164_MSG_265_`{inventory['total_candidate_sources']}`MSG_014_MSG_311_MSG_201_MSG_145_MSG_123_MSG_265_`{inventory['all_present']}`MSG_014_MSG_296_MSG_297_MSG_189_MSG_355_MSG_356_MSG_311_MSG_257_MSG_357_MSG_265_`{inventory['all_lock_entries_present']}`MSG_014_SHA-256 MSG_311_MSG_201_MSG_064_MSG_273_MSG_265_`{inventory['all_sha_matched']}`MSG_101_",
    ])
    for d in inventory["dsc_directory_check"]:
        lines.append(f"- DSC MSG_356_MSG_163_ `{d['directory']}`MSG_265_{d['note_20_vs_21']}")
    lines.extend(["", "## 2. `raw` vs `processed` MSG_199_MSG_200_MSG_179_MSG_244_MSG_011_MSG_188_MSG_288_MSG_160_MSG_050_MSG_337_MSG_012_DSA / DSBMSG_013_", ""])
    lines.append("| MSG_164_MSG_077_MSG_358_ | MSG_002_MSG_121_MSG_122_MSG_319_ (proc/raw) | MSG_199_MSG_200_MSG_121_MSG_122_MSG_319_ | raw MSG_155_ | proc MSG_155_ | MSG_155_MSG_288_ | MSG_132_MSG_133_MSG_064_MSG_273_ | MSG_172_MSG_359_ | MSG_062_MSG_096_MSG_097_MSG_045_(raw / proc) |")
    lines.append("|---|---:|---:|---:|---:|---:|---|---|---|")
    for ds in ("DSA", "DSB"):
        item = diff_report["datasets"][ds]
        lines.append(
            f"| {ds} | {item['byte_ratio_total_proc_over_raw']} | {item['byte_ratio_dev_proc_over_raw']} | "
            f"{item['dev_raw_rows']} | {item['dev_processed_rows']} | {item['row_diff_proc_minus_raw']} | "
            f"{item.get('same_timestamps_1e12')} | `{item['classification']}` | "
            f"{item['raw_only_unmapped_columns']} / {item['processed_only_unmapped_columns']} |"
        )
    lines.extend(["", "## 3. MSG_278_MSG_360_MSG_102_MSG_103_MSG_210_MSG_310_MSG_311_MSG_190_MSG_135_MSG_361_MSG_362_MSG_012_MSG_347_MSG_363_MSG_087_MSG_342_MSG_121_MSG_144_MSG_364_MSG_206_MSG_234_MSG_085_ 3BMSG_013_", ""])
    lines.append("| source_id | MSG_164_MSG_077_MSG_358_ | MSG_365_MSG_366_ | MSG_130_MSG_142_ | dev MSG_155_MSG_164_ | train MSG_367_MSG_155_ | val MSG_299_MSG_300_MSG_155_ | stop_byte | MSG_246_MSG_218_MSG_121_MSG_122_ | MSG_245_MSG_322_MSG_110_MSG_246_MSG_218_MSG_132_MSG_247_(h) | MSG_204_MSG_205_MSG_189_MSG_048_MSG_196_MSG_197_MSG_198_MSG_121_MSG_122_ | MSG_189_MSG_048_MSG_196_MSG_197_MSG_198_MSG_156_MSG_157_MSG_045_ |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for rec in boundary["sources"]:
        lines.append(
            f"| {rec['source_id']} | {rec['dataset']} | {rec['role']} | {rec['segment_id']} | "
            f"{rec['stop_row']} | {rec.get('train_stop_row')} | {rec.get('val_start_row')} | "
            f"{rec['stop_byte']} | {rec['excluded_bytes']} | {rec.get('first_excluded_time_h')} | "
            f"{rec.get('scanner_locked_sensor_bytes_read', 0)} | {rec['locked_zone_sensor_columns_parsed']} |"
        )
    lines.extend(["", "## 4. MSG_199_MSG_200_MSG_179_MSG_244_MSG_368_MSG_318_MSG_369_MSG_040_MSG_071_MSG_260_MSG_370_MSG_050_MSG_337_MSG_012_MSG_371_MSG_372_ `raw`MSG_013_", ""])
    lines.append("| source_id | dev MSG_155_ | MSG_373_MSG_374_MSG_251_MSG_215_ dt=0 | MSG_311_MSG_375_MSG_251_MSG_215_ | MSG_332_MSG_214_ dt<0 | min/med/max MSG_376_MSG_377_(s) | MSG_120_MSG_166_MSG_167_MSG_045_ |")
    lines.append("|---|---:|---:|---:|---:|---|---|")
    for item in timebase["raw_quality"]:
        if item["status"] != "inspected":
            lines.append(f"| {item['source_id']} | 0 | - | - | - | - | {item['status']} |")
            continue
        lines.append(
            f"| {item['source_id']} | {item['dev_row_count']} | {item['duplicate_timestamp_count']} | "
            f"{item['global_duplicate_time_count']} | {item['backward_timestamp_count']} | "
            f"{item['min_dt_s']} / {item['median_dt_s']} / {item['max_dt_s']} | "
            f"{item['nonfinite_counts_by_col']} |"
        )
    lines.extend(["", "## 5. MSG_256_MSG_159_MSG_004_MSG_053_MSG_071_MSG_196_MSG_197_MSG_198_MSG_055_MSG_007_MSG_190_MSG_135_", ""])
    lines.append("| MSG_378_MSG_229_MSG_046_ | DSA/DSB MSG_256_MSG_159_ | DSC MSG_256_MSG_159_ | MSG_379_MSG_233_ |")
    lines.append("|---|---|---|---|")
    for u in timebase["unit_proxy_table"]:
        lines.append(f"| `{u['canonical']}` | {u['dsa_dsb_native']} | {u['dsc_native']} | {u['note']} |")
    lines.extend(["", "## 6. MSG_294_MSG_064_MSG_376_", "", "- MSG_380_MSG_363_MSG_087_MSG_303_MSG_381_MSG_124_MSG_382_ `raw` vs `processed` MSG_288_MSG_160_MSG_243_MSG_368_MSG_318_MSG_260_MSG_370_MSG_243_MSG_347_MSG_348_MSG_349_MSG_350_MSG_071_MSG_190_MSG_135_MSG_034_MSG_043_**MSG_342_MSG_121_MSG_159_MSG_238_ `approval_3b.json` MSG_144_MSG_014_MSG_383_MSG_384_MSG_385_MSG_386_MSG_155_MSG_335_MSG_130_ 3B MSG_277_MSG_278_MSG_310_MSG_311_MSG_199_MSG_200_MSG_387_MSG_314_**MSG_101_", ""])
    return "\n".join(lines)


def run_audit_3a(
    sources: list[dict[str, Any]],
    *,
    dsa2_lock_path: Path,
    dsc_identity_path: Path,
    dsc_windows_path: Path,
    output_dir: Path,
    suite_x_root: Path | None = None,
    verify_002: bool = True,
) -> dict[str, Any]:
    cfg_mod, scan_mod = _load_local_cfg_and_scanner()
    out = Path(output_dir)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"MSG_016_MSG_344_MSG_257_MSG_357_MSG_120_MSG_270_ 3A MSG_388_MSG_038_MSG_356_MSG_163_: {out}")
    out.mkdir(parents=True, exist_ok=True)

    frozen_fp = cfg_mod.verify_002_frozen(suite_x_root or cfg_mod.SUITE_X_ROOT) if verify_002 else None
    prep_sha = cfg_mod.compute_prep_code_sha256()

    locks = _load_locks(dsa2_lock_path, dsc_identity_path, dsc_windows_path)
    lock_hashes = {
        "dsa2_lock_sha256": cfg_mod.file_sha256(dsa2_lock_path),
        "dsc_identity_sha256": cfg_mod.file_sha256(dsc_identity_path),
        "dsc_windows_audit_sha256": cfg_mod.file_sha256(dsc_windows_path),
    }
    dsc_hist = _verify_dsc_historical_splits(locks["dsc_windows"], cfg_mod)

    inventory_records: list[dict[str, Any]] = []
    boundary_records: list[dict[str, Any]] = []
    scans_by_id: dict[str, dict[str, Any]] = {}
    tables_by_id: dict[str, tuple[list[str], list[list[str]]]] = {}
    raw_quality_by_id: dict[str, dict[str, Any]] = {}
    dsc_dirs: set[Path] = set()

    
    for src in sources:
        path = Path(src["path"])
        if src["dataset"] == "DSC":
            dsc_dirs.add(path.parent)
        if not path.is_file():
            raise FileNotFoundError(f"MSG_354_MSG_207_MSG_188_MSG_104_MSG_105_MSG_106_MSG_107_: {path}")

        expected_sha: str | None = None
        expected_size: int | None = None
        expected_headers: list[str] | None = None
        if src["dataset"] in ("DSA", "DSB"):
            lock_entry = locks["dsa2_map"].get(src["rel_key"])
            if lock_entry is not None:
                expected_sha = str(lock_entry["sha256"])
                expected_size = int(lock_entry["size_bytes"])
        else:
            lock_entry = locks["dsc_id_map"].get(src["rel_key"])
            if lock_entry is not None:
                if lock_entry.get("equal") is not True:
                    raise RuntimeError(f"DSC MSG_296_MSG_297_MSG_189_ equal MSG_389_MSG_281_MSG_062_MSG_326_MSG_226_: {src['source_id']}")
                sha_pair = lock_entry.get("sha256")
                if (
                    not isinstance(sha_pair, list)
                    or len(sha_pair) < 2
                    or str(sha_pair[0]) != str(sha_pair[1])
                ):
                    raise RuntimeError(f"DSC MSG_296_MSG_297_MSG_189_MSG_151_MSG_241_MSG_242_MSG_106_MSG_107_MSG_174_MSG_010_MSG_064_MSG_273_: {src['source_id']}")
                expected_sha = str(sha_pair[0])
                expected_headers = lock_entry.get("headers")
                if (
                    not isinstance(expected_headers, list)
                    or len(expected_headers) != PARAM_013
                    or not all(isinstance(h, str) for h in expected_headers)
                ):
                    raise RuntimeError(f"MSG_296_MSG_297_MSG_189_MSG_106_MSG_304_ DSC 3 MSG_155_MSG_034_MSG_035_MSG_162_MSG_163_: {src['source_id']}")

        if expected_sha is None:
            raise RuntimeError(f"MSG_296_MSG_297_MSG_189_MSG_106_MSG_304_MSG_354_MSG_207_MSG_188_MSG_355_MSG_356_: {src['source_id']}")

        with path.open("rb", buffering=0) as fh:
            actual_sha, actual_size = scan_mod.hash_stream_opaque(fh)
            if actual_sha != expected_sha or (expected_size is not None and actual_size != expected_size):
                raise RuntimeError(
                    f"MSG_354_MSG_207_MSG_188_MSG_104_MSG_105_MSG_241_MSG_242_MSG_174_MSG_121_MSG_122_MSG_164_MSG_071_MSG_296_MSG_297_MSG_189_MSG_010_MSG_146_: {src['source_id']} "
                    f"actual=({actual_sha}, {actual_size}) expected=({expected_sha}, {expected_size})"
                )

            inv_rec = {
                "source_id": src["source_id"],
                "dataset": src["dataset"],
                "role": src["role"],
                "segment_id": src["segment_id"],
                "part_index": src["part_index"],
                "rel_key": src["rel_key"],
                "path": str(path),
                "size_bytes": int(actual_size),
                "sha256_identity_hash_read_bytes": int(actual_size),
                "sha256": actual_sha,
                "expected_sha256": expected_sha,
                "sha_match": True,
                "expected_size_bytes": expected_size,
                "size_match": True if expected_size is not None else None,
                "locked_excluded_file": bool(src["locked_excluded_file"]),
            }
            inventory_records.append(inv_rec)

            if src["locked_excluded_file"]:
                header = scan_mod._detect_headers_from_stream(fh, path, header_rows=src["header_rows"])
                if header["header_lines"] != expected_headers:
                    raise RuntimeError(
                        f"DSC MSG_189_MSG_048_MSG_130_ {src['segment_id']} MSG_034_MSG_035_MSG_071_MSG_296_MSG_297_ source_identity.json MSG_010_MSG_146_"
                    )
                rec = {
                    "source_id": src["source_id"],
                    "dataset": src["dataset"],
                    "role": src["role"],
                    "segment_id": src["segment_id"],
                    "part_index": src["part_index"],
                    "path": str(path),
                    "file_size": header["file_size"],
                    "delimiter": header["delimiter"],
                    "header_rows": header["header_rows"],
                    "header_lines": header["header_lines"],
                    "columns": header["columns"],
                    "header_end_byte": header["header_end_byte"],
                    "status": "locked_excluded_no_data_rows_read",
                    "split_role": "locked_excluded",
                    "locked_excluded_file": True,
                    "source_sha256": actual_sha,
                    "start_row": 0,
                    "stop_row": 0,
                    "stop_byte": header["header_end_byte"],
                    "dev_bytes": 0,
                    "excluded_bytes": header["file_size"],
                    "first_excluded_time_h": None,
                    "first_excluded_row_prefix_bytes_read": 0,
                    "scanner_locked_sensor_bytes_read": 0,
                    "locked_zone_sensor_columns_parsed": 0,
                    "locked_zone_sensor_rows_read": 0,
                }
                boundary_records.append(rec)
                scans_by_id[src["source_id"]] = rec
                continue

            aliases = cfg_mod.DSC_COLUMN_ALIASES["time"] if src["dataset"] == "DSC" else cfg_mod.IEEE_COLUMN_ALIASES["time_h"]
            scan = scan_mod.scan_time_boundary(
                path,
                exclusive_upper_h=src["exclusive_upper_h"],
                train_upper_exclusive_h=src["train_upper_exclusive_h"],
                header_rows=src["header_rows"],
                time_unit=src["time_unit"],
                time_candidates=aliases,
                stream=fh,
            )
            if src["dataset"] == "DSC":
                if scan["header_lines"] != expected_headers:
                    raise RuntimeError(
                        f"DSC MSG_199_MSG_200_MSG_130_ {src['segment_id']} MSG_034_MSG_035_MSG_071_MSG_296_MSG_297_ source_identity.json MSG_010_MSG_146_"
                    )
                seg = int(src["segment_id"])
                expected_rows = dsc_hist["historical_segment_raw_rows"][seg]
                if scan["stop_row"] != expected_rows:
                    raise RuntimeError(
                        f"DSC MSG_193_ {seg} MSG_130_MSG_155_MSG_164_MSG_071_ hist_ref MSG_303_MSG_231_MSG_010_MSG_146_: stream={scan['stop_row']} vs audit={expected_rows}"
                    )
                split_role = "train" if seg in dsc_hist["conservative_train_segments"] else "validation"
            else:
                split_role = None

            if scan["stop_row"] == 0:
                cols, rows_data = list(scan["columns"]), []
            else:
                prefix_bytes = scan_mod.read_safe_prefix_bytes(path, scan["stop_byte"], stream=fh)
                cols, rows_data = scan_mod.parse_csv_bytes_strict(
                    prefix_bytes,
                    delimiter=scan["delimiter"],
                    header_rows=scan["header_rows"],
                    expected_columns=scan["columns"],
                )
                if len(rows_data) != scan["stop_row"]:
                    raise RuntimeError(
                        f"MSG_199_MSG_200_MSG_179_MSG_244_MSG_155_MSG_164_MSG_010_MSG_064_MSG_273_: strict_csv={len(rows_data)} vs stream={scan['stop_row']} ({path})"
                    )

        rec = dict(scan)
        rec.update({
            "source_id": src["source_id"],
            "dataset": src["dataset"],
            "role": src["role"],
            "segment_id": src["segment_id"],
            "part_index": src["part_index"],
            "status": "dev_boundary_scanned",
            "split_role": split_role,
            "locked_excluded_file": False,
            "source_sha256": actual_sha,
        })
        boundary_records.append(rec)
        scans_by_id[src["source_id"]] = rec
        if src["dataset"] == "DSC":
            
            raw_quality_by_id[src["source_id"]] = _inspect_timebase_and_quality(src, rec, cols, rows_data, cfg_mod)
        else:
            tables_by_id[src["source_id"]] = (cols, rows_data)

    dsc_dir_report: list[dict[str, Any]] = []
    expected_dsc_names = set(cfg_mod.DSC_EXPECTED_FILES)
    for directory in sorted(dsc_dirs):
        found_csv = sorted(p.name for p in directory.glob("*.csv"))
        extra_csv = sorted(name for name in found_csv if name not in expected_dsc_names)
        missing_dsc = sorted(name for name in expected_dsc_names if name not in found_csv)
        dsc_dir_report.append({
            "directory": str(directory),
            "csv_count": len(found_csv),
            "expected_count": len(expected_dsc_names),
            "historical_lock_count": len(locks["dsc_id_map"]),
            "found_csv_files": found_csv,
            "extra_csv_files": extra_csv,
            "missing_expected_csv_files": missing_dsc,
            "note_20_vs_21": (
                f"MSG_293_MSG_179_MSG_356_MSG_163_MSG_138_MSG_166_ {len(found_csv)} MSG_240_ CSVMSG_043_MSG_296_MSG_297_MSG_390_MSG_188_MSG_189_ source_identity.json MSG_391_MSG_162_ {len(locks['dsc_id_map'])} MSG_240_MSG_043_"
                f"MSG_392_MSG_255_MSG_104_MSG_105_={extra_csv}MSG_101_MSG_393_MSG_104_MSG_370_MSG_312_MSG_394_21 MSG_240_MSG_395_MSG_210_MSG_158_MSG_159_MSG_256_MSG_396_MSG_012_MSG_397_MSG_203_MSG_243_MSG_356_MSG_163_MSG_398_MSG_314_MSG_174_MSG_231_MSG_164_MSG_229_MSG_230_MSG_399_MSG_400_MSG_013_MSG_075_MSG_116_MSG_140_MSG_044_MSG_314_MSG_220_MSG_353_MSG_052_MSG_048_MSG_362_MSG_014_MSG_136_MSG_269_MSG_401_MSG_112_MSG_037_MSG_101_"
            ),
        })

    inventory = {
        "total_candidate_sources": len(inventory_records),
        "all_present": True,
        "all_lock_entries_present": True,
        "all_sha_matched": True,
        "records": inventory_records,
        "dsc_directory_check": dsc_dir_report,
    }
    inv_by_id = {rec["source_id"]: rec for rec in inventory_records}

    diff_datasets: dict[str, Any] = {}
    for ds in ("DSA", "DSB"):
        raw_src_list = sorted(
            [s for s in sources if s["dataset"] == ds and s["role"] == "raw"],
            key=lambda x: int(x["part_index"]),
        )
        proc_src = next(s for s in sources if s["dataset"] == ds and s["role"] == "processed")
        proc_cols, proc_rows = tables_by_id[proc_src["source_id"]]
        diff_datasets[ds] = _compare_raw_and_processed(
            ds,
            [(s, *tables_by_id[s["source_id"]]) for s in raw_src_list],
            [scans_by_id[s["source_id"]] for s in raw_src_list],
            proc_cols,
            proc_rows,
            scans_by_id[proc_src["source_id"]],
            inv_by_id,
            cfg_mod,
        )
    diff_report = {
        "scope": "dev_prefix_only_zero_locked_sensor_parse",
        "datasets": diff_datasets,
    }

    raw_quality: list[dict[str, Any]] = []
    for src in sources:
        if src["role"] != "raw" or src["locked_excluded_file"]:
            continue
        if src["dataset"] == "DSC":
            raw_quality.append(raw_quality_by_id[src["source_id"]])
        else:
            cols, rows_data = tables_by_id[src["source_id"]]
            raw_quality.append(_inspect_timebase_and_quality(src, scans_by_id[src["source_id"]], cols, rows_data, cfg_mod))

    dsa_seams: list[dict[str, Any]] = []
    dsa_raw_dev = sorted(
        [s for s in sources if s["dataset"] == "DSA" and s["role"] == "raw" and scans_by_id[s["source_id"]]["stop_row"] > 0],
        key=lambda x: int(x["part_index"]),
    )
    for left, right in zip(dsa_raw_dev, dsa_raw_dev[1:]):
        ls = scans_by_id[left["source_id"]]
        rs = scans_by_id[right["source_id"]]
        dsa_seams.append({
            "left": left["source_id"],
            "right": right["source_id"],
            "left_last_h": ls["last_dev_time_h"],
            "right_first_h": rs["first_dev_time_h"],
            "seam_gap_h": _finite_or_none(rs["first_dev_time_h"] - ls["last_dev_time_h"]),
        })

    timebase_report = {
        "scope": "dev_prefix_raw_only_zero_locked_sensor_parse",
        "raw_quality": raw_quality,
        "dsa_dev_part_seams": dsa_seams,
        "unit_proxy_table": list(cfg_mod.UNIT_PROXY_NOTES),
    }

    blocking_issues = _collect_blocking_issues(diff_report, timebase_report, dsa_seams, boundary_records)
    boundary_proposal = {
        "stage": "3A_proposal_awaiting_owner_signoff",
        "ready_for_3b_signoff": len(blocking_issues) == 0,
        "blocking_issues": blocking_issues,
        "exclusive_upper_h": dict(cfg_mod.EXCLUSIVE_UPPER_H),
        "train_upper_exclusive_h": dict(cfg_mod.TRAIN_UPPER_EXCLUSIVE_H),
        "dsc_historical_split_check": dsc_hist,
        "sources": boundary_records,
    }

    report_md = _build_markdown_report(inventory, boundary_proposal, diff_report, timebase_report, frozen_fp, prep_sha)

    out_hashes = {
        "source_inventory.json": cfg_mod.write_json_exclusive(out / "source_inventory.json", inventory),
        "boundary_proposal.json": cfg_mod.write_json_exclusive(out / "boundary_proposal.json", boundary_proposal),
        "raw_vs_processed_diff.json": cfg_mod.write_json_exclusive(out / "raw_vs_processed_diff.json", diff_report),
        "timebase_and_units_audit.json": cfg_mod.write_json_exclusive(out / "timebase_and_units_audit.json", timebase_report),
        "MSG_050_MSG_337_MSG_338_MSG_339_.md": cfg_mod.write_bytes_exclusive(out / "MSG_050_MSG_337_MSG_338_MSG_339_.md", report_md.encode("utf-8")),
    }
    manifest = {
        "stage": "3A",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "prep_code_sha256": prep_sha,
        "frozen_002_fingerprint": frozen_fp,
        "historical_locks": lock_hashes,
        "ready_for_3b_signoff": len(blocking_issues) == 0,
        "blocking_issues_count": len(blocking_issues),
        "scanner_locked_sensor_bytes_read_total": sum(r.get("scanner_locked_sensor_bytes_read", 0) for r in boundary_records),
        "locked_zone_sensor_columns_parsed_total": sum(r["locked_zone_sensor_columns_parsed"] for r in boundary_records),
        "outputs_sha256": out_hashes,
    }
    cfg_mod.write_json_exclusive(out / "manifest.json", manifest)
    return manifest


def main() -> int:
    cfg_mod, _ = _load_local_cfg_and_scanner()
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--run-3a", action="store_true", required=True)
    parser.add_argument("--output-dir", type=Path, default=cfg_mod.SUITE_X_ROOT / "results/prep_audit_3a")
    parser.add_argument("--dsc-dir", type=Path, default=cfg_mod.DEFAULT_DSC_DIR)
    args = parser.parse_args()
    sources = cfg_mod.build_default_sources(cfg_mod.REPO_ROOT, args.dsc_dir)
    manifest = run_audit_3a(
        sources,
        dsa2_lock_path=cfg_mod.DSA2_LOCK_PATH,
        dsc_identity_path=cfg_mod.DSC_IDENTITY_PATH,
        dsc_windows_path=cfg_mod.DSC_WINDOWS_AUDIT_PATH,
        output_dir=args.output_dir,
        suite_x_root=cfg_mod.SUITE_X_ROOT,
        verify_002=True,
    )
    print(json.dumps({
        "stage": manifest["stage"],
        "ready_for_3b_signoff": manifest["ready_for_3b_signoff"],
        "blocking_issues_count": manifest["blocking_issues_count"],
        "outputs": sorted(manifest["outputs_sha256"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
