




from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

PROVENANCE_COLS = ["source_file", "source_row", "raw_time", "segment_id", "split"]
EXPECTED_3A_OUTPUT_FILES = (
    "source_inventory.json",
    "boundary_proposal.json",
    "raw_vs_processed_diff.json",
    "timebase_and_units_audit.json",
    "MSG_050_MSG_337_MSG_338_MSG_339_.md",
)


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


def _is_finite_real(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(float(value))


def expected_entries_from_proposal(proposal: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    expected: dict[tuple[str, str], dict[str, Any]] = {}
    for rec in proposal.get("sources", []):
        if rec.get("role") != "raw":
            continue
        if rec.get("locked_excluded_file") is True or rec.get("status") != "dev_boundary_scanned":
            continue
        if rec.get("stop_row", 0) == 0:
            continue
        sid = rec["source_id"]
        ds = rec["dataset"]
        if ds == "DSC":
            split = rec["split_role"]
            if split not in ("train", "validation"):
                raise PermissionError(f"MSG_361_MSG_362_MSG_119_MSG_120_MSG_116_ DSC split_role: {sid} -> {split!r}")
            expected[(sid, split)] = {
                "source_id": sid,
                "source_path": str(rec["path"]),
                "source_sha256": str(rec["source_sha256"]),
                "dataset": ds,
                "role": "raw",
                "split": split,
                "segment_id": int(rec["segment_id"]),
                "header_rows": int(rec["header_rows"]),
                "delimiter": str(rec["delimiter"]),
                "time_unit": str(rec["time_unit"]),
                "time_col_name": str(rec["time_col_name"]),
                "start_row": 0,
                "stop_row": int(rec["stop_row"]),
                "stop_byte": int(rec["stop_byte"]),
                "exclusive_upper_h": None,
                "train_upper_exclusive_h": None,
            }
        else:
            tr_stop = rec.get("train_stop_row")
            if type(tr_stop) is int and tr_stop > 0:
                expected[(sid, "train")] = {
                    "source_id": sid,
                    "source_path": str(rec["path"]),
                    "source_sha256": str(rec["source_sha256"]),
                    "dataset": ds,
                    "role": "raw",
                    "split": "train",
                    "segment_id": int(rec["segment_id"]),
                    "header_rows": int(rec["header_rows"]),
                    "delimiter": str(rec["delimiter"]),
                    "time_unit": str(rec["time_unit"]),
                    "time_col_name": str(rec["time_col_name"]),
                    "start_row": 0,
                    "stop_row": tr_stop,
                    "stop_byte": int(rec["train_stop_byte"]),
                    "exclusive_upper_h": float(rec["exclusive_upper_h"]),
                    "train_upper_exclusive_h": float(rec["train_upper_exclusive_h"]),
                }
            va_start = rec.get("val_start_row")
            va_stop = rec.get("val_stop_row")
            if type(va_start) is int and type(va_stop) is int and va_stop > va_start:
                expected[(sid, "validation")] = {
                    "source_id": sid,
                    "source_path": str(rec["path"]),
                    "source_sha256": str(rec["source_sha256"]),
                    "dataset": ds,
                    "role": "raw",
                    "split": "validation",
                    "segment_id": int(rec["segment_id"]),
                    "header_rows": int(rec["header_rows"]),
                    "delimiter": str(rec["delimiter"]),
                    "time_unit": str(rec["time_unit"]),
                    "time_col_name": str(rec["time_col_name"]),
                    "start_row": va_start,
                    "stop_row": va_stop,
                    "stop_byte": int(rec["val_stop_byte"]),
                    "exclusive_upper_h": float(rec["exclusive_upper_h"]),
                    "train_upper_exclusive_h": float(rec["train_upper_exclusive_h"]),
                }
    return expected


def _read_bytes_and_sha256(path: Path) -> tuple[bytes, str]:
    data = Path(path).read_bytes()
    return data, sha256(data).hexdigest()


def _parse_iso_utc(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise PermissionError("MSG_303_MSG_402_MSG_104_MSG_105_MSG_106_MSG_304_MSG_166_MSG_171_MSG_210_ approved_utc MSG_132_MSG_133_MSG_324_")
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise PermissionError(f"approved_utc MSG_010_MSG_301_MSG_068_MSG_116_ ISO-8601 MSG_132_MSG_133_MSG_324_: {value!r}") from exc
    if dt.tzinfo is None:
        raise PermissionError(f"approved_utc MSG_184_MSG_185_MSG_118_MSG_119_MSG_132_MSG_329_MSG_403_MSG_404_: {value!r}")
    return dt


def validate_approval(approval: dict[str, Any], audit_dir: Path, cfg_mod: Any) -> dict[str, Any]:
    if not isinstance(approval, dict):
        raise PermissionError("MSG_303_MSG_402_MSG_104_MSG_105_MSG_125_MSG_094_MSG_120_MSG_116_")
    if approval.get("approved") is not True:
        raise PermissionError("MSG_335_MSG_130_ 3B MSG_062_MSG_405_MSG_363_MSG_087_MSG_342_MSG_121_MSG_402_MSG_031_ (approved != True)")
    if approval.get("approved_by") not in ("reviewer", "owner"):
        raise PermissionError(f"MSG_120_MSG_116_MSG_342_MSG_121_MSG_406_: {approval.get('approved_by')!r}")
    if approval.get("stage") != "3B":
        raise PermissionError(f"MSG_303_MSG_402_MSG_335_MSG_130_MSG_010_MSG_267_MSG_268_: {approval.get('stage')!r}")
    _parse_iso_utc(approval.get("approved_utc"))

    adir = Path(audit_dir)
    audit_manifest_path = adir / "manifest.json"
    proposal_path = adir / "boundary_proposal.json"
    if not audit_manifest_path.is_file() or not proposal_path.is_file():
        raise FileNotFoundError(f"MSG_106_MSG_107_ 3A MSG_303_MSG_231_MSG_407_MSG_004_MSG_174_MSG_190_MSG_135_MSG_361_MSG_362_: {adir}")

    
    manifest_bytes, actual_audit_sha = _read_bytes_and_sha256(audit_manifest_path)
    actual_prep_sha = cfg_mod.compute_prep_code_sha256()

    if approval.get("audit_3a_manifest_sha256") != actual_audit_sha:
        raise PermissionError("approval MSG_071_ 3A manifest.json SHA-256 MSG_010_MSG_267_MSG_268_")
    if approval.get("prep_code_sha256") != actual_prep_sha:
        raise PermissionError("approval MSG_071_MSG_293_MSG_179_ prep MSG_055_MSG_113_MSG_287_MSG_340_MSG_010_MSG_267_MSG_268_")

    audit_manifest = json.loads(manifest_bytes.decode("utf-8"))
    if audit_manifest.get("stage") != "3A":
        raise PermissionError(f"3A manifest stage MSG_120_MSG_116_: {audit_manifest.get('stage')!r}")
    if audit_manifest.get("prep_code_sha256") != actual_prep_sha:
        raise PermissionError("3A manifest MSG_162_MSG_163_MSG_210_ prep_code_sha256 MSG_071_MSG_293_MSG_179_MSG_055_MSG_113_MSG_398_MSG_314_MSG_010_MSG_064_MSG_273_")

    recorded_outputs = audit_manifest.get("outputs_sha256", {})
    if set(recorded_outputs) != set(EXPECTED_3A_OUTPUT_FILES):
        raise PermissionError(f"3A manifest outputs_sha256 MSG_104_MSG_105_MSG_358_MSG_010_MSG_237_MSG_187_: {sorted(recorded_outputs)}")
    loaded_outputs: dict[str, tuple[bytes, str]] = {}
    for fname in EXPECTED_3A_OUTPUT_FILES:
        fpath = adir / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"MSG_106_MSG_107_ 3A MSG_158_MSG_006_: {fpath}")
        fbytes, fsha = _read_bytes_and_sha256(fpath)
        if fsha != recorded_outputs[fname]:
            raise PermissionError(f"3A MSG_158_MSG_006_MSG_241_MSG_242_MSG_071_ manifest MSG_010_MSG_064_MSG_273_: {fname}")
        loaded_outputs[fname] = (fbytes, fsha)

    proposal_bytes, actual_proposal_sha = loaded_outputs["boundary_proposal.json"]
    if approval.get("boundary_proposal_sha256") != actual_proposal_sha:
        raise PermissionError("approval MSG_071_ 3A boundary_proposal.json SHA-256 MSG_010_MSG_267_MSG_268_")

    actual_report_md_sha = loaded_outputs["MSG_050_MSG_337_MSG_338_MSG_339_.md"][1]
    if approval.get("report_md_sha256") != actual_report_md_sha:
        raise PermissionError("approval MSG_062_MSG_408_MSG_048_MSG_293_MSG_179_ MSG_050_MSG_337_MSG_338_MSG_339_.md SHA-256")

    proposal = json.loads(proposal_bytes.decode("utf-8"))
    blocking_issues = proposal.get("blocking_issues", [])
    if not isinstance(blocking_issues, list):
        raise PermissionError("3A boundary_proposal blocking_issues MSG_184_MSG_185_MSG_023_MSG_045_MSG_034_")
    if type(audit_manifest.get("ready_for_3b_signoff")) is not bool or type(proposal.get("ready_for_3b_signoff")) is not bool:
        raise PermissionError("3A manifest/proposal ready_for_3b_signoff MSG_184_MSG_185_MSG_023_MSG_409_MSG_410_MSG_165_")
    if type(audit_manifest.get("blocking_issues_count")) is not int:
        raise PermissionError("3A manifest blocking_issues_count MSG_184_MSG_185_MSG_023_MSG_187_MSG_164_")
    if audit_manifest.get("ready_for_3b_signoff") != proposal.get("ready_for_3b_signoff"):
        raise PermissionError("3A manifest MSG_071_ boundary_proposal MSG_210_ ready_for_3b_signoff MSG_060_MSG_030_MSG_010_MSG_064_MSG_273_")
    if audit_manifest.get("blocking_issues_count") != len(blocking_issues):
        raise PermissionError("3A manifest MSG_071_ boundary_proposal MSG_210_ blocking_issues_count MSG_010_MSG_064_MSG_273_")
    if any("UNPROVEN_" in str(issue) for issue in blocking_issues):
        raise PermissionError("MSG_145_MSG_123_MSG_062_MSG_195_MSG_233_MSG_011_MSG_188_MSG_330_MSG_260_MSG_350_ (UNPROVEN_*)MSG_014_MSG_016_MSG_344_MSG_234_MSG_085_ 3B")
    if proposal.get("ready_for_3b_signoff") is not True:
        if not blocking_issues:
            raise PermissionError("3A proposal ready_for_3b_signoff=False MSG_070_MSG_075_ blocking_issues MSG_379_MSG_233_MSG_014_MSG_148_MSG_021_MSG_342_MSG_121_")
        if (
            approval.get("acknowledged_blocking_issues") is not True
            or approval.get("acknowledged_issues") != blocking_issues
        ):
            raise PermissionError("3A MSG_145_MSG_123_MSG_347_MSG_348_MSG_349_/MSG_330_MSG_260_MSG_350_MSG_014_MSG_303_MSG_402_MSG_104_MSG_105_MSG_062_MSG_126_MSG_355_MSG_274_MSG_047_ acknowledged_issues")
    elif blocking_issues:
        raise PermissionError("3A proposal MSG_060_MSG_030_MSG_411_MSG_412_: ready_for_3b_signoff=True MSG_025_ blocking_issues MSG_120_MSG_270_")

    expected_map = expected_entries_from_proposal(proposal)
    entries = approval.get("approved_entries")
    if not isinstance(entries, list) or not entries:
        raise PermissionError("approved_entries MSG_184_MSG_185_MSG_023_MSG_120_MSG_270_MSG_045_MSG_034_")

    required_keys = {
        "source_id",
        "source_path",
        "source_sha256",
        "dataset",
        "role",
        "split",
        "segment_id",
        "header_rows",
        "delimiter",
        "time_unit",
        "time_col_name",
        "start_row",
        "stop_row",
        "stop_byte",
        "exclusive_upper_h",
        "train_upper_exclusive_h",
    }
    seen_keys: set[tuple[str, str]] = set()
    for entry in entries:
        if not isinstance(entry, dict) or not required_keys.issubset(entry):
            raise PermissionError(f"MSG_303_MSG_402_MSG_355_MSG_356_MSG_106_MSG_304_MSG_184_MSG_136_MSG_121_MSG_130_: {entry}")
        dataset = entry["dataset"]
        split = entry["split"]
        seg_id = entry["segment_id"]
        if dataset not in ("DSA", "DSB", "DSC"):
            raise PermissionError(f"MSG_120_MSG_116_MSG_164_MSG_077_MSG_358_: {dataset!r}")
        if split not in ("train", "validation"):
            raise PermissionError(f"MSG_016_MSG_344_MSG_413_MSG_038_MSG_120_MSG_199_MSG_200_MSG_302_MSG_172_: {split!r}")
        if entry["role"] != "raw":
            raise PermissionError(f"MSG_335_MSG_130_ 3B MSG_310_MSG_311_MSG_199_MSG_200_MSG_387_MSG_314_MSG_140_MSG_384_MSG_385_ raw MSG_188_: {entry['role']!r}")
        if type(seg_id) is not int or seg_id < 1:
            raise PermissionError(f"MSG_120_MSG_116_MSG_130_MSG_142_: {seg_id!r}")
        if dataset == "DSC":
            if seg_id > PARAM_005:
                raise PermissionError(f"MSG_015_MSG_016_MSG_413_MSG_038_ DSC MSG_189_MSG_048_MSG_051_MSG_298_MSG_130_: segment_id={seg_id}")
            if split == "train" and seg_id > PARAM_029:
                raise PermissionError(f"DSC train MSG_130_MSG_142_MSG_134_MSG_135_: {seg_id}")
            if split == "validation" and seg_id not in (PARAM_004, PARAM_005):
                raise PermissionError(f"DSC validation MSG_130_MSG_142_MSG_120_MSG_116_: {seg_id}")
            if entry["exclusive_upper_h"] is not None or entry["train_upper_exclusive_h"] is not None:
                raise PermissionError("DSC MSG_303_MSG_402_MSG_355_MSG_356_MSG_010_MSG_414_MSG_415_MSG_085_MSG_227_MSG_132_MSG_246_MSG_264_MSG_124_MSG_167_")
        else:
            upper = cfg_mod.EXCLUSIVE_UPPER_H[dataset]
            train_upper = cfg_mod.TRAIN_UPPER_EXCLUSIVE_H[dataset]
            if not _is_finite_real(entry["exclusive_upper_h"]) or float(entry["exclusive_upper_h"]) > upper:
                raise PermissionError(
                    f"{dataset} MSG_246_MSG_264_MSG_124_MSG_167_MSG_120_MSG_116_MSG_174_MSG_225_MSG_226_MSG_102_MSG_103_MSG_416_MSG_109_: {entry['exclusive_upper_h']!r} > {upper}"
                )
            if (
                not _is_finite_real(entry["train_upper_exclusive_h"])
                or float(entry["train_upper_exclusive_h"]) > train_upper
                or float(entry["train_upper_exclusive_h"]) > float(entry["exclusive_upper_h"])
            ):
                raise PermissionError(
                    f"{dataset} MSG_305_MSG_306_MSG_246_MSG_264_MSG_124_MSG_167_MSG_120_MSG_116_MSG_174_MSG_225_MSG_226_MSG_102_MSG_103_MSG_416_MSG_109_: {entry['train_upper_exclusive_h']!r} > {train_upper}"
                )

        pair_key = (str(entry["source_id"]), str(split))
        if pair_key in seen_keys:
            raise PermissionError(f"approved_entries MSG_119_MSG_251_MSG_215_MSG_355_MSG_356_: {pair_key}")
        seen_keys.add(pair_key)
        if pair_key not in expected_map:
            raise PermissionError(f"MSG_303_MSG_402_MSG_355_MSG_356_MSG_010_MSG_123_ 3A boundary_proposal.json MSG_068_MSG_116_MSG_199_MSG_200_MSG_358_MSG_312_: {pair_key}")
        exp = expected_map[pair_key]
        for field in required_keys:
            if entry[field] != exp[field]:
                raise PermissionError(
                    f"MSG_303_MSG_402_MSG_355_MSG_356_MSG_121_MSG_130_MSG_071_ 3A MSG_361_MSG_362_MSG_010_MSG_064_MSG_273_: {pair_key}.{field}: "
                    f"approval={entry[field]!r} vs proposal={exp[field]!r}"
                )

        start_row, stop_row, stop_byte = entry["start_row"], entry["stop_row"], entry["stop_byte"]
        if (
            type(start_row) is not int
            or type(stop_row) is not int
            or type(stop_byte) is not int
            or not (0 <= start_row < stop_row)
            or stop_byte <= 0
        ):
            raise ValueError(f"MSG_120_MSG_116_MSG_155_/MSG_121_MSG_122_MSG_229_MSG_230_: start_row={start_row}, stop_row={stop_row}, stop_byte={stop_byte}")

        src_path = Path(entry["source_path"])
        if not src_path.is_file():
            raise FileNotFoundError(f"MSG_188_MSG_104_MSG_105_MSG_010_MSG_145_MSG_123_: {src_path}")
        if stop_byte > int(os.path.getsize(src_path)):
            raise ValueError(f"stop_byte MSG_225_MSG_226_MSG_104_MSG_105_MSG_138_MSG_139_MSG_079_MSG_227_: {stop_byte}")

    if seen_keys != set(expected_map):
        missing = sorted(set(expected_map) - seen_keys)
        raise PermissionError(f"approved_entries MSG_417_MSG_418_MSG_328_ 3A MSG_361_MSG_362_MSG_312_MSG_210_MSG_068_MSG_116_MSG_199_MSG_200_MSG_355_MSG_356_: {missing}")

    return {
        "audit_3a_manifest_sha256": actual_audit_sha,
        "boundary_proposal_sha256": actual_proposal_sha,
        "report_md_sha256": actual_report_md_sha,
        "prep_code_sha256": actual_prep_sha,
    }


def _reconstruct_emitted_rows(entry: dict[str, Any], raw_cols: list[str], raw_rows: list[list[str]]) -> tuple[list[str], list[list[str]], list[float]]:
    time_col = entry["time_col_name"]
    if time_col not in raw_cols:
        raise ValueError(f"MSG_132_MSG_133_MSG_045_MSG_106_MSG_107_: {time_col} in {raw_cols}")
    t_idx = raw_cols.index(time_col)
    if entry["dataset"] != "DSC":
        if t_idx != 0:
            raise ValueError(f"{entry['dataset']} MSG_132_MSG_133_MSG_045_MSG_184_MSG_185_MSG_053_MSG_192_MSG_193_ 0 MSG_045_: {time_col!r} (actual idx={t_idx})")
        if entry["time_unit"] != "h":
            raise ValueError(f"{entry['dataset']} MSG_132_MSG_133_MSG_004_MSG_053_MSG_184_MSG_185_MSG_023_ 'h': {entry['time_unit']!r}")
    start_row, stop_row = int(entry["start_row"]), int(entry["stop_row"])
    if stop_row > len(raw_rows):
        raise RuntimeError(
            f"stop_row MSG_225_MSG_226_MSG_310_MSG_311_MSG_179_MSG_244_MSG_138_MSG_139_MSG_155_MSG_164_: stop_row={stop_row}, len={len(raw_rows)} ({entry['source_id']})"
        )
    sliced = raw_rows[start_row:stop_row]
    if len(sliced) != (stop_row - start_row):
        raise RuntimeError("MSG_317_MSG_323_MSG_155_MSG_164_MSG_010_MSG_146_")

    parsed_times: list[float] = []
    out_rows: list[list[str]] = []
    for offset, row in enumerate(sliced):
        t_str = row[t_idx].strip()
        try:
            t_val = float(t_str)
        except ValueError as exc:
            raise ValueError(f"MSG_199_MSG_200_MSG_317_MSG_323_MSG_119_MSG_010_MSG_206_MSG_156_MSG_157_MSG_132_MSG_133_MSG_165_: {entry['source_id']} row={start_row + offset}") from exc
        if not math.isfinite(t_val):
            raise ValueError(f"MSG_199_MSG_200_MSG_317_MSG_323_MSG_119_MSG_120_MSG_166_MSG_167_MSG_132_MSG_133_MSG_165_: {entry['source_id']} row={start_row + offset}")
        if entry["dataset"] != "DSC":
            upper = float(entry["exclusive_upper_h"])
            train_upper = float(entry["train_upper_exclusive_h"])
            if t_val >= upper:
                raise PermissionError(f"MSG_337_MSG_051_MSG_419_MSG_134_MSG_226_MSG_246_MSG_264_MSG_124_MSG_167_MSG_210_MSG_155_: {entry['source_id']}")
            if entry["split"] == "train" and t_val >= train_upper:
                raise PermissionError(f"train MSG_317_MSG_323_MSG_119_ >= train_upper_exclusive_h MSG_155_: {entry['source_id']}")
            if entry["split"] == "validation" and t_val < train_upper:
                raise PermissionError(f"validation MSG_317_MSG_323_MSG_119_ < train_upper_exclusive_h MSG_155_: {entry['source_id']}")
        parsed_times.append(t_val)
        out_rows.append([
            *row,
            str(entry["source_id"]),
            str(start_row + offset),
            row[t_idx],
            str(int(entry["segment_id"])),
            str(entry["split"]),
        ])
    out_cols = [*raw_cols, *PROVENANCE_COLS]
    return out_cols, out_rows, parsed_times


def build_dev_copies(
    approval_path: Path,
    audit_dir: Path,
    output_dir: Path,
    *,
    export_sample_dir: Path | None = None,
    sample_rows: int = PARAM_030,
) -> dict[str, Any]:
    cfg_mod = _import_sibling("40_prep_config")
    scan_mod = _import_sibling("41_stream_boundary")

    
    out = Path(output_dir)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"MSG_016_MSG_344_MSG_258_MSG_085_MSG_120_MSG_270_ 3B MSG_388_MSG_038_MSG_356_MSG_163_: {out}")

    if export_sample_dir is not None:
        if type(sample_rows) is not int or sample_rows < 1:
            raise ValueError(f"sample_rows MSG_120_MSG_116_: {sample_rows!r}")
        sdir_check = Path(export_sample_dir)
        out_res = out.resolve()
        sdir_res = sdir_check.resolve()
        if out_res == sdir_res or out_res in sdir_res.parents or sdir_res in out_res.parents:
            raise ValueError(f"MSG_295_MSG_420_MSG_413_MSG_038_MSG_356_MSG_163_MSG_010_MSG_224_MSG_071_ 3B MSG_421_MSG_387_MSG_314_MSG_356_MSG_163_MSG_251_MSG_068_MSG_174_MSG_422_MSG_423_: {sdir_res} vs {out_res}")
        if sdir_check.exists() and any(sdir_check.iterdir()):
            raise FileExistsError(f"MSG_016_MSG_344_MSG_258_MSG_085_MSG_120_MSG_270_MSG_295_MSG_420_MSG_413_MSG_038_MSG_356_MSG_163_: {sdir_check}")

    approval_bytes, approval_sha = _read_bytes_and_sha256(Path(approval_path))
    approval = json.loads(approval_bytes.decode("utf-8"))
    bindings = validate_approval(approval, Path(audit_dir), cfg_mod)

    data_dir = out / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    emitted: list[dict[str, Any]] = []
    sha_lines: list[str] = []
    first_train_sample_by_ds: dict[str, tuple[str, list[str], list[list[str]], dict[str, Any]]] = {}

    try:
        for entry in approval["approved_entries"]:
            src_path = Path(entry["source_path"])
            
            actual_sha, prefix_bytes, _, _ = scan_mod.open_and_hash_once(src_path, stop_byte=int(entry["stop_byte"]))
            if actual_sha != entry["source_sha256"]:
                raise RuntimeError(f"MSG_188_MSG_104_MSG_105_MSG_241_MSG_242_MSG_071_MSG_342_MSG_121_MSG_034_MSG_010_MSG_064_MSG_273_: {src_path}")
            if prefix_bytes is None:
                raise RuntimeError("MSG_147_MSG_201_MSG_202_MSG_203_: MSG_179_MSG_244_MSG_121_MSG_122_MSG_023_MSG_270_")

            raw_cols, raw_rows = scan_mod.parse_csv_bytes_strict(
                prefix_bytes,
                delimiter=entry["delimiter"],
                header_rows=int(entry["header_rows"]),
            )
            out_cols, out_rows, parsed_times = _reconstruct_emitted_rows(entry, raw_cols, raw_rows)

            out_name = f"{entry['dataset']}_{entry['split']}_seg{entry['segment_id']:02d}_{entry['source_id']}.csv"
            out_path = data_dir / out_name
            payload = scan_mod.encode_csv_bytes(out_cols, out_rows)
            digest = cfg_mod.write_bytes_exclusive(out_path, payload)
            sha_lines.append(f"{digest}  data/{out_name}")
            emitted.append({
                "output_file": f"data/{out_name}",
                "output_sha256": digest,
                "output_bytes": int(len(payload)),
                "row_count": int(len(out_rows)),
                "dataset": entry["dataset"],
                "role": entry["role"],
                "split": entry["split"],
                "segment_id": int(entry["segment_id"]),
                "source_id": entry["source_id"],
                "source_path": entry["source_path"],
                "source_sha256": entry["source_sha256"],
                "header_rows": int(entry["header_rows"]),
                "delimiter": entry["delimiter"],
                "time_unit": entry["time_unit"],
                "time_col_name": entry["time_col_name"],
                "start_row": int(entry["start_row"]),
                "stop_row": int(entry["stop_row"]),
                "stop_byte": int(entry["stop_byte"]),
                "exclusive_upper_h": entry["exclusive_upper_h"],
                "train_upper_exclusive_h": entry["train_upper_exclusive_h"],
                "first_raw_time": float(parsed_times[0]),
                "last_raw_time": float(parsed_times[-1]),
            })
            if entry["split"] == "train" and entry["dataset"] not in first_train_sample_by_ds:
                first_train_sample_by_ds[entry["dataset"]] = (f"data/{out_name}", out_cols, out_rows, entry)

        sample_report: dict[str, Any] | None = None
        if export_sample_dir is not None:
            sdir = Path(export_sample_dir)
            sdir.mkdir(parents=True, exist_ok=True)
            sample_files: list[dict[str, Any]] = []
            for ds in sorted(first_train_sample_by_ds):
                parent_rel, out_cols, out_rows, parent_entry = first_train_sample_by_ds[ds]
                head_rows = out_rows[: min(sample_rows, len(out_rows))]
                split_idx = out_cols.index("split")
                raw_time_idx = out_cols.index("raw_time")
                if any(r[split_idx] != "train" for r in head_rows):
                    raise PermissionError("MSG_295_MSG_420_MSG_164_MSG_077_MSG_019_MSG_085_MSG_120_ train MSG_155_")
                if ds == "DSC" and int(parent_entry["segment_id"]) > PARAM_029:
                    raise PermissionError("DSC MSG_295_MSG_420_MSG_164_MSG_077_MSG_019_MSG_085_MSG_120_ train MSG_130_")
                if ds != "DSC":
                    t_upper = float(parent_entry["train_upper_exclusive_h"])
                    if any(float(r[raw_time_idx]) >= t_upper for r in head_rows):
                        raise PermissionError(f"{ds} MSG_295_MSG_420_MSG_164_MSG_077_MSG_134_MSG_226_ train MSG_190_MSG_135_")
                sname = f"{ds}_sample_train_head.csv"
                spayload = scan_mod.encode_csv_bytes(out_cols, head_rows)
                sdigest = cfg_mod.write_bytes_exclusive(sdir / sname, spayload)
                sample_files.append({
                    "file": sname,
                    "parent_output_file": parent_rel,
                    "dataset": ds,
                    "rows": int(len(head_rows)),
                    "sha256": sdigest,
                    "bytes": int(len(spayload)),
                    "scope": "sample_only_train_head",
                })
            sample_report = {
                "scope": "sample_only_train_head",
                "sample_dir": str(sdir),
                "contains_validation": False,
                "contains_locked_test": False,
                "files": sample_files,
            }
            cfg_mod.write_json_exclusive(sdir / "sample_manifest.json", sample_report)

        manifest = {
            "stage": "3B",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "approval_path": str(approval_path),
            "approval_sha256": approval_sha,
            "audit_3a_manifest_sha256": bindings["audit_3a_manifest_sha256"],
            "boundary_proposal_sha256": bindings["boundary_proposal_sha256"],
            "report_md_sha256": bindings["report_md_sha256"],
            "prep_code_sha256": bindings["prep_code_sha256"],
            "source_identity_sha256_verified": True,
            "files": emitted,
            "sample_export": sample_report,
        }
        cfg_mod.write_bytes_exclusive(out / "SHA256SUMS", ("\n".join(sha_lines) + "\n").encode("utf-8"))
        cfg_mod.write_json_exclusive(out / "manifest.json", manifest)
        return manifest
    except Exception as exc:
        failed_path = out / "FAILED.json"
        if not failed_path.exists():
            cfg_mod.write_json_exclusive(failed_path, {
                "stage": "3B",
                "status": "FAILED",
                "failed_utc": datetime.now(timezone.utc).isoformat(),
                "error_type": type(exc).__name__,
                "error": str(exc),
                "partial_files_emitted": [item["output_file"] for item in emitted],
            })
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--export-sample-dir", type=Path, default=None)
    parser.add_argument("--sample-rows", type=int, default=PARAM_030)
    args = parser.parse_args()
    manifest = build_dev_copies(
        args.approval,
        args.audit_dir,
        args.output_dir,
        export_sample_dir=args.export_sample_dir,
        sample_rows=args.sample_rows,
    )
    print(json.dumps({"stage": "3B", "file_count": len(manifest["files"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
