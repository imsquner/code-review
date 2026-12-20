










from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))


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


def _verify_sample_export(
    sample_export: dict[str, Any],
    scan_mod: Any,
    parent_tables: dict[str, tuple[list[str], list[list[str]]]],
    manifest_by_rel: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    sdir = Path(sample_export["sample_dir"])
    if not sdir.is_dir():
        raise FileNotFoundError(f"MSG_295_MSG_420_MSG_413_MSG_038_MSG_356_MSG_163_MSG_106_MSG_107_: {sdir}")
    sample_manifest_path = sdir / "sample_manifest.json"
    if not sample_manifest_path.is_file():
        raise FileNotFoundError(f"MSG_106_MSG_107_ sample_manifest.json: {sdir}")
    s_manifest = json.loads(sample_manifest_path.read_text(encoding="utf-8"))
    if s_manifest != sample_export:
        raise ValueError("sample_manifest.json MSG_071_MSG_421_MSG_407_MSG_004_ sample_export MSG_162_MSG_163_MSG_010_MSG_064_MSG_273_")
    if s_manifest.get("contains_validation") is not False or s_manifest.get("contains_locked_test") is not False:
        raise PermissionError("sample_manifest MSG_424_MSG_378_MSG_252_MSG_233_MSG_118_MSG_119_ validation MSG_174_ locked test")
    files = s_manifest.get("files", [])
    if not files:
        raise ValueError("sample_manifest files MSG_023_MSG_270_")
    if len({e["file"] for e in files}) != len(files):
        raise ValueError("sample_manifest files MSG_145_MSG_123_MSG_251_MSG_215_MSG_104_MSG_105_MSG_046_")
    if {e["dataset"] for e in files} != {"DSA", "DSB", "DSC"}:
        raise ValueError(f"MSG_295_MSG_420_MSG_413_MSG_038_MSG_062_MSG_237_MSG_187_MSG_257_MSG_357_MSG_371_MSG_164_MSG_077_MSG_358_: {sorted({e['dataset'] for e in files})}")

    expected_disk_rels = {"sample_manifest.json", *{e["file"] for e in files}}
    actual_disk_rels = {p.relative_to(sdir).as_posix() for p in sdir.rglob("*") if p.is_file()}
    if actual_disk_rels != expected_disk_rels:
        raise ValueError(
            f"MSG_295_MSG_420_MSG_356_MSG_163_MSG_104_MSG_105_MSG_358_MSG_068_MSG_010_MSG_146_MSG_012_MSG_119_MSG_425_MSG_356_MSG_163_MSG_013_: actual={sorted(actual_disk_rels)}, expected={sorted(expected_disk_rels)}"
        )

    for entry in files:
        parent_rel = entry["parent_output_file"]
        if parent_rel not in manifest_by_rel or parent_rel not in parent_tables:
            raise ValueError(f"MSG_295_MSG_420_MSG_104_MSG_105_MSG_426_MSG_387_MSG_314_MSG_010_MSG_145_MSG_123_: {parent_rel}")
        parent_item = manifest_by_rel[parent_rel]
        if parent_item["split"] != "train":
            raise PermissionError(f"MSG_295_MSG_420_MSG_104_MSG_105_MSG_426_MSG_387_MSG_314_MSG_010_MSG_301_ train: {parent_rel}")
        if entry.get("dataset") != parent_item["dataset"]:
            raise ValueError(
                f"MSG_295_MSG_420_MSG_104_MSG_105_MSG_164_MSG_077_MSG_358_MSG_036_MSG_342_MSG_071_MSG_426_MSG_387_MSG_314_MSG_010_MSG_064_MSG_273_: {entry.get('dataset')!r} != {parent_item['dataset']!r}"
            )
        out_cols, out_rows = parent_tables[parent_rel]
        declared_rows = entry.get("rows")
        if type(declared_rows) is not int or not (1 <= declared_rows <= len(out_rows)):
            raise ValueError(f"MSG_295_MSG_420_MSG_104_MSG_105_ rows MSG_121_MSG_130_MSG_120_MSG_116_: {declared_rows!r} (MSG_426_MSG_387_MSG_314_MSG_280_ {len(out_rows)} MSG_155_)")
        head_rows = out_rows[:declared_rows]
        if len(head_rows) != declared_rows:
            raise ValueError(f"MSG_295_MSG_420_MSG_104_MSG_105_MSG_155_MSG_164_MSG_010_MSG_146_: actual={len(head_rows)} vs declared={declared_rows}")
        expected_bytes = scan_mod.encode_csv_bytes(out_cols, head_rows)
        actual_bytes = (sdir / entry["file"]).read_bytes()
        if b"\x00" in actual_bytes:
            raise ValueError(f"MSG_295_MSG_420_MSG_104_MSG_105_MSG_118_MSG_119_MSG_120_MSG_116_ NUL MSG_121_MSG_122_: {entry['file']}")
        if (
            type(entry.get("bytes")) is not int
            or entry["bytes"] != len(actual_bytes)
            or sha256(actual_bytes).hexdigest() != entry["sha256"]
            or actual_bytes != expected_bytes
        ):
            raise ValueError(f"MSG_295_MSG_420_MSG_104_MSG_105_MSG_071_MSG_426_ train MSG_387_MSG_314_MSG_035_MSG_201_MSG_010_MSG_126_MSG_121_MSG_122_MSG_064_MSG_273_: {entry['file']}")
    return {"files_verified": len(files), "contains_validation": False, "contains_locked_test": False}


def verify_dev_copy(
    copy_dir: Path,
    approval_path: Path,
    audit_dir: Path,
    *,
    expect_sample_dir: Path | None = None,
) -> dict[str, Any]:
    cfg_mod = _import_sibling("40_prep_config")
    scan_mod = _import_sibling("41_stream_boundary")
    b3_mod = _import_sibling("43_build_dev_copy_3b")

    cdir = Path(copy_dir)
    manifest_path = cdir / "manifest.json"
    sha_path = cdir / "SHA256SUMS"
    if not manifest_path.is_file() or not sha_path.is_file():
        raise FileNotFoundError(f"MSG_106_MSG_107_ 3B manifest.json MSG_174_ SHA256SUMS: {cdir}")
    if (cdir / "verify_report.json").exists():
        raise FileExistsError(f"MSG_016_MSG_344_MSG_257_MSG_357_MSG_208_MSG_166_ verify_report.json: {cdir}")

    try:
        approval_bytes, approval_sha = b3_mod._read_bytes_and_sha256(Path(approval_path))
        approval = json.loads(approval_bytes.decode("utf-8"))
        bindings = b3_mod.validate_approval(approval, Path(audit_dir), cfg_mod)
        manifest_bytes, _ = b3_mod._read_bytes_and_sha256(manifest_path)
        manifest = json.loads(manifest_bytes.decode("utf-8"))

        if manifest.get("stage") != "3B":
            raise ValueError(f"manifest stage MSG_184_MSG_185_MSG_023_ '3B': {manifest.get('stage')!r}")
        if manifest.get("source_identity_sha256_verified") is not True:
            raise ValueError("manifest source_identity_sha256_verified MSG_184_MSG_185_MSG_023_ True")
        for key in ("audit_3a_manifest_sha256", "boundary_proposal_sha256", "report_md_sha256", "prep_code_sha256"):
            if manifest.get(key) != bindings[key]:
                raise ValueError(f"manifest MSG_408_MSG_048_MSG_121_MSG_130_MSG_010_MSG_146_: {key}")
        if manifest.get("approval_sha256") != approval_sha:
            raise ValueError("manifest MSG_071_ approval MSG_104_MSG_105_ SHA-256 MSG_010_MSG_064_MSG_273_")

        approved_by_pair = {
            (str(e["source_id"]), str(e["split"])): e for e in approval["approved_entries"]
        }

        sha_map: dict[str, str] = {}
        for line in sha_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, rel = line.split("  ", 1)
            if rel in sha_map:
                raise ValueError(f"SHA256SUMS MSG_119_MSG_251_MSG_215_MSG_350_: {rel}")
            sha_map[rel] = digest

        files = manifest.get("files", [])
        if not files:
            raise ValueError("manifest files MSG_023_MSG_270_")
        manifest_rels = [item["output_file"] for item in files]
        if len(manifest_rels) != len(set(manifest_rels)):
            raise ValueError("manifest files MSG_119_MSG_251_MSG_215_ output_file")
        if set(sha_map) != set(manifest_rels):
            raise ValueError("SHA256SUMS MSG_071_ manifest MSG_104_MSG_105_MSG_045_MSG_034_MSG_010_MSG_064_MSG_273_")

        data_dir = cdir / "data"
        if not data_dir.is_dir():
            raise FileNotFoundError(f"MSG_106_MSG_107_MSG_387_MSG_314_ data MSG_356_MSG_163_: {data_dir}")
        disk_rels = {f"data/{p.relative_to(data_dir).as_posix()}" for p in data_dir.rglob("*") if p.is_file()}
        if disk_rels != set(manifest_rels):
            extra = sorted(disk_rels - set(manifest_rels))
            missing = sorted(set(manifest_rels) - disk_rels)
            raise ValueError(f"MSG_387_MSG_314_MSG_356_MSG_163_MSG_104_MSG_105_MSG_358_MSG_068_MSG_071_ manifest MSG_010_MSG_146_: extra={extra}, missing={missing}")

        manifest_pairs: set[tuple[str, str]] = set()
        manifest_by_rel: dict[str, dict[str, Any]] = {}
        for item in files:
            pair = (str(item["source_id"]), str(item["split"]))
            if pair in manifest_pairs:
                raise ValueError(f"manifest MSG_119_MSG_251_MSG_215_ (source_id, split): {pair}")
            manifest_pairs.add(pair)
            if pair not in approved_by_pair:
                raise PermissionError(f"manifest MSG_118_MSG_119_MSG_062_MSG_427_MSG_402_MSG_031_MSG_210_MSG_355_MSG_356_: {pair}")
            app = approved_by_pair[pair]
            for field in (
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
            ):
                if item.get(field) != app[field]:
                    raise ValueError(f"manifest MSG_071_ approval MSG_121_MSG_130_MSG_010_MSG_146_: {pair}.{field}")
            manifest_by_rel[item["output_file"]] = item

        if manifest_pairs != set(approved_by_pair):
            missing_pairs = sorted(set(approved_by_pair) - manifest_pairs)
            raise ValueError(f"manifest MSG_106_MSG_107_MSG_208_MSG_402_MSG_031_MSG_210_MSG_387_MSG_314_MSG_355_MSG_356_: {missing_pairs}")

        per_ds_times: dict[str, dict[str, list[float]]] = {}
        per_dsc_segs: dict[str, set[int]] = {"train": set(), "validation": set()}
        checked_files: list[dict[str, Any]] = []
        parent_tables: dict[str, tuple[list[str], list[list[str]]]] = {}

        for item in files:
            rel = item["output_file"]
            out_path = cdir / rel
            actual_bytes = out_path.read_bytes()
            if b"\x00" in actual_bytes:
                raise ValueError(f"MSG_387_MSG_314_MSG_104_MSG_105_MSG_118_MSG_119_MSG_120_MSG_116_ NUL (0x00) MSG_121_MSG_122_: {rel}")
            actual_out_sha = sha256(actual_bytes).hexdigest()
            if actual_out_sha != item["output_sha256"] or actual_out_sha != sha_map[rel]:
                raise ValueError(f"MSG_388_MSG_038_MSG_104_MSG_105_ SHA-256 MSG_010_MSG_064_MSG_273_: {rel}")

            src_path = Path(item["source_path"])
            ds = item["dataset"]
            split = item["split"]
            boundary_upper = None
            if ds != "DSC":
                boundary_upper = (
                    float(item["train_upper_exclusive_h"])
                    if split == "train" and item.get("train_upper_exclusive_h") is not None
                    else float(item["exclusive_upper_h"])
                )
            
            actual_src_sha, prefix_bytes, actual_src_size, first_excluded = scan_mod.open_and_hash_once(
                src_path,
                stop_byte=int(item["stop_byte"]),
                verify_excluded_upper_h=boundary_upper,
                delimiter=item["delimiter"],
                time_col_idx=0 if ds != "DSC" else None,
                time_unit=item["time_unit"],
            )
            if actual_src_sha != item["source_sha256"]:
                raise RuntimeError(f"MSG_188_MSG_104_MSG_105_MSG_241_MSG_242_MSG_071_MSG_303_MSG_402_MSG_010_MSG_064_MSG_273_: {src_path}")
            if prefix_bytes is None:
                raise RuntimeError("MSG_147_MSG_201_MSG_202_MSG_203_: MSG_179_MSG_244_MSG_121_MSG_122_MSG_023_MSG_270_")

            raw_cols, raw_rows = scan_mod.parse_csv_bytes_strict(
                prefix_bytes,
                delimiter=item["delimiter"],
                header_rows=int(item["header_rows"]),
            )
            expected_cols, expected_rows, parsed_times = b3_mod._reconstruct_emitted_rows(item, raw_cols, raw_rows)
            expected_bytes = scan_mod.encode_csv_bytes(expected_cols, expected_rows)

            
            if actual_bytes != expected_bytes:
                raise ValueError(f"MSG_387_MSG_314_MSG_121_MSG_122_MSG_024_MSG_071_MSG_256_MSG_300_MSG_310_MSG_311_MSG_179_MSG_244_MSG_274_MSG_048_MSG_275_MSG_251_MSG_277_MSG_103_MSG_428_MSG_010_MSG_146_: {rel}")
            if type(item.get("output_bytes")) is not int or item["output_bytes"] != len(actual_bytes) or item["output_bytes"] <= 0:
                raise ValueError(f"manifest output_bytes MSG_071_MSG_138_MSG_139_MSG_121_MSG_122_MSG_164_MSG_010_MSG_146_: {rel}")
            if type(item.get("row_count")) is not int or item["row_count"] != len(expected_rows) or item["row_count"] <= 0:
                raise ValueError(f"MSG_388_MSG_038_MSG_155_MSG_164_MSG_010_MSG_146_: {rel}")
            if (
                type(item.get("first_raw_time")) not in (int, float)
                or type(item.get("last_raw_time")) not in (int, float)
                or item["first_raw_time"] != float(parsed_times[0])
                or item["last_raw_time"] != float(parsed_times[-1])
            ):
                raise ValueError(f"manifest first_raw_time/last_raw_time MSG_071_MSG_138_MSG_139_MSG_010_MSG_146_: {rel}")

            seg_id = int(item["segment_id"])
            if ds == "DSC":
                if seg_id >= PARAM_006:
                    raise PermissionError(f"DSC MSG_387_MSG_314_MSG_424_MSG_378_MSG_118_MSG_119_MSG_189_MSG_048_MSG_130_ {seg_id}")
                per_dsc_segs[split].add(seg_id)
            else:
                if raw_cols.index(item["time_col_name"]) != 0:
                    raise ValueError(f"{ds} MSG_132_MSG_133_MSG_045_MSG_010_MSG_123_MSG_193_ 0 MSG_045_: {item['time_col_name']!r}")
                per_ds_times.setdefault(ds, {"train": [], "validation": []})
                per_ds_times[ds][split].extend([min(parsed_times), max(parsed_times)])

            if split == "train":
                parent_tables[rel] = (expected_cols, expected_rows)

            checked_files.append({
                "output_file": rel,
                "row_count": int(len(expected_rows)),
                "byte_exact_match": True,
                "first_excluded_time_h": first_excluded,
            })

        for ds in ("DSA", "DSB"):
            bucket = per_ds_times.get(ds, {"train": [], "validation": []})
            if not bucket["train"] or not bucket["validation"]:
                raise ValueError(f"{ds} MSG_106_MSG_107_ train MSG_174_ validation MSG_387_MSG_314_")
            if max(bucket["train"]) >= min(bucket["validation"]):
                raise PermissionError(f"{ds} train MSG_071_ validation MSG_132_MSG_133_MSG_429_MSG_291_")
        if not per_dsc_segs["train"] or not per_dsc_segs["validation"]:
            raise ValueError("DSC MSG_106_MSG_107_ train MSG_174_ validation MSG_387_MSG_314_")
        if max(per_dsc_segs["train"]) >= min(per_dsc_segs["validation"]):
            raise PermissionError("DSC train MSG_071_ validation MSG_130_MSG_142_MSG_429_MSG_291_")

        if expect_sample_dir is not None and manifest.get("sample_export") is None:
            raise ValueError("MSG_287_MSG_048_MSG_328_ expect_sample_dir MSG_025_ manifest MSG_106_MSG_107_ sample_export")
        sample_verified = None
        if manifest.get("sample_export") is not None:
            if expect_sample_dir is not None and Path(manifest["sample_export"]["sample_dir"]).resolve() != Path(expect_sample_dir).resolve():
                raise ValueError("manifest sample_dir MSG_071_ expect_sample_dir MSG_010_MSG_064_MSG_273_")
            sample_verified = _verify_sample_export(manifest["sample_export"], scan_mod, parent_tables, manifest_by_rel)

        report = {
            "verdict": "PASS",
            "verified_utc": datetime.now(timezone.utc).isoformat(),
            "copy_dir": str(cdir),
            "files_verified": len(checked_files),
            "byte_exact_reconstruction": True,
            "details": checked_files,
            "dsc_segments_verified": {k: sorted(v) for k, v in per_dsc_segs.items()},
            "sample_export_verified": sample_verified,
            "locked_zone_bytes_in_copies": 0,
        }
        cfg_mod.write_json_exclusive(cdir / "verify_report.json", report)
        return report
    except Exception as exc:
        failed_path = cdir / "verify_failed.json"
        if not failed_path.exists():
            cfg_mod.write_json_exclusive(failed_path, {
                "verdict": "FAIL",
                "failed_utc": datetime.now(timezone.utc).isoformat(),
                "error_type": type(exc).__name__,
                "error": str(exc),
            })
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--copy-dir", type=Path, required=True)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--expect-sample-dir", type=Path, default=None)
    args = parser.parse_args()
    report = verify_dev_copy(
        args.copy_dir,
        args.approval,
        args.audit_dir,
        expect_sample_dir=args.expect_sample_dir,
    )
    print(json.dumps({"verdict": report["verdict"], "files_verified": report["files_verified"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
