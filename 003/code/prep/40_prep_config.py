



from __future__ import annotations

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


SUITE_X_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = SUITE_X_ROOT.parents[2] if len(SUITE_X_ROOT.parents) > 2 else SUITE_X_ROOT.parent
PREP_DIR = Path(__file__).resolve().parent

FROZEN_002_FINGERPRINT = "HASH_FROZEN_002"
DEFAULT_DSC_DIR = Path("external/dsc_dataset")

DSA2_LOCK_PATH = (
    REPO_ROOT
    / "locks/dsab_files_sha256.json"
)
DSC_IDENTITY_PATH = REPO_ROOT / "locks/dsc_identity.json"
DSC_WINDOWS_AUDIT_PATH = REPO_ROOT / "locks/dsc_windows_audit.json"

EXCLUSIVE_UPPER_H = {"DSA": PARAM_000, "DSB": PARAM_001}
TRAIN_UPPER_EXCLUSIVE_H = {"DSA": PARAM_002, "DSB": PARAM_003}
DSC_SEGMENT_SPLITS = {
    "train": tuple(range(1, PARAM_004)),
    "validation": (PARAM_004, PARAM_005),
    "locked_excluded": (PARAM_006, PARAM_007, PARAM_008, PARAM_009),
}
DSC_EXPECTED_FILES = tuple(f"{h}_h.csv" for h in range(PARAM_010, PARAM_011, PARAM_010))

FROZEN_002_PY_RELPATHS = (
    "code/00_main.py",
    "code/analysis/16_basic_statistics.py",
    "code/analysis/17_continuity.py",
    "code/analysis/18_boundary_changes.py",
    "code/analysis/19_sampling_scales.py",
    "code/analysis/20_auxiliary_stats.py",
    "code/analysis/21_filter_effects.py",
    "code/analysis/22_window_feasibility.py",
    "code/analysis/23_comparability.py",
    "code/config/01_analysis_config.py",
    "code/config/02_dataset_config.py",
    "code/contracts/03_source_manifest.py",
    "code/contracts/04_schema.py",
    "code/contracts/05_boundaries.py",
    "code/data/15_source_reader.py",
    "code/data/adapters/06_dsa_reader.py",
    "code/data/adapters/07_dsb_reader.py",
    "code/data/adapters/08_dsc_reader.py",
    "code/data/common/09_raw_validator.py",
    "code/data/common/10_timebase.py",
    "code/data/common/11_resampling.py",
    "code/data/common/12_filter_views.py",
    "code/data/common/13_safe_views.py",
    "code/data/common/14_artifact_store.py",
    "code/reporting/24_tables.py",
    "code/reporting/25_figures.py",
    "code/reporting/26_report_data.py",
    "code/tests/30_source_manifest_test.py",
    "code/tests/31_raw_validation_test.py",
    "code/tests/32_timebase_test.py",
    "code/tests/33_dsc_boundaries_test.py",
    "code/tests/34_resampling_test.py",
    "code/tests/35_filter_causality_test.py",
    "code/tests/36_safe_views_test.py",
    "code/tests/37_output_integrity_test.py",
    "code/tests/38_source_test.py",
    "code/tests/39_statistics_test.py",
    "code/verification/27_assertions.py",
    "code/verification/28_integrity_check.py",
    "code/verification/29_output_check.py",
)

FROZEN_002_JSON_RELPATHS = (
    "configs/bundle_cfg/analysis.json",
    "configs/bundle_cfg/datasets.json",
    "configs/bundle_cfg/safe_boundaries.json",
)

PREP_MODULE_FILES = (
    "40_prep_config.py",
    "41_stream_boundary.py",
    "42_audit_3a.py",
    "43_build_dev_copy_3b.py",
    "44_verify_dev_copy.py",
)

PREP_HASH_FILES = (
    *PREP_MODULE_FILES,
    "tests/45_prep_offline_test.py",
)


IEEE_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "time_h": ("time", "time_h", "time (h)", "time(h)", "t (h)", "t(h)", "elapsed time"),
    "signal_value": ("raw_group_value", "signal_value", "rawsig (u1)", "rawsig(u1)", "rawsig", "primary_value", "type_a primary_value"),
    "auxiliary_val": ("auxiliary", "auxiliary_val", "i (a)", "i(a)", "i"),
    "s1_flow": (
        "sensor_1",
        "s1_flow",
        "s1_rate",
        "raws1 (u2)",
        "raws1(u2)",
        "raws1 (u2a)",
        "raws1",
    ),
    "s2_press": (
        "sensor_2",
        "s2_press",
        "s2_unit",
        "raws2 (u3)",
        "raws2(u3)",
        "raws2 (u3a)",
        "raws2(u3a)",
        "raws2",
    ),
    "sensor_3": (
        "sensor_3",
        "s3_unit",
        "raws3 (u4)",
        "raws3(u4)",
        "raws3 (u4a)",
        "raws3(u4a)",
        "raws3 (u4b)",
        "raws3(u4b)",
        "raws3",
    ),
}

DSC_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "time": ("time",),
    "signal_value": ("primary_value",),
    "auxiliary_val": ("auxiliary",),
    "other_1": ("other_1",),
    "other_2": ("other_2",),
    "other_3": ("other_3",),
}

UNIT_PROXY_NOTES = (
    {
        "canonical": "signal_value",
        "dsa_dsb_native": "MSG_000_MSG_001_MSG_002_MSG_000_MSG_003_ RawSig (u1, type_a)",
        "dsc_native": "MSG_004_MSG_000_MSG_005_MSG_000_MSG_003_ primary_value (u1, type_b)",
        "note": "MSG_006_MSG_007_MSG_008_MSG_009_MSG_010_MSG_011_MSG_012_MSG_000_MSG_001_ vs MSG_004_MSG_000_MSG_005_MSG_013_MSG_014_MSG_015_MSG_016_MSG_017_MSG_018_MSG_019_MSG_020_MSG_021_MSG_022_MSG_000_MSG_003_/mV",
    },
    {
        "canonical": "auxiliary_val",
        "dsa_dsb_native": "auxiliary / I (A)",
        "dsc_native": "auxiliary (A)",
        "note": "MSG_011_MSG_023_MSG_000_MSG_024_ (A)MSG_014_MSG_025_MSG_026_MSG_027_MSG_028_MSG_010_MSG_011_MSG_012_MSG_029_MSG_030_ / MSG_031_MSG_032_MSG_030_ / FC-DLC MSG_033_MSG_032_MSG_030_MSG_013_",
    },
    {
        "canonical": "s1_metric",
        "dsa_dsb_native": "sensor_1 / RawS1 (l/mnMSG_014_MSG_034_MSG_035_MSG_036_MSG_037_MSG_038_MSG_039_MSG_024_MSG_040_)",
        "dsc_native": "other_1 (U_OTHER1MSG_014_MSG_041_MSG_042_MSG_002_MSG_024_MSG_040_MSG_043_MSG_004_MSG_044_MSG_045_MSG_046_MSG_010_MSG_047_MSG_048_MSG_049_MSG_050_MSG_051_MSG_052_MSG_053_MSG_054_)",
        "note": "MSG_055_MSG_007_MSG_056_MSG_057_MSG_014_MSG_039_MSG_058_MSG_059_MSG_036_MSG_031_MSG_060_MSG_030_MSG_048_MSG_061_MSG_062_MSG_063_MSG_064_MSG_065_MSG_020_MSG_014_MSG_015_MSG_016_MSG_066_MSG_067_MSG_068_MSG_069_",
    },
    {
        "canonical": "s2_metric",
        "dsa_dsb_native": "sensor_2 / RawS2 (u3_absMSG_014_MSG_021_MSG_003_)",
        "dsc_native": "other_2 (U_OTHER2MSG_014_MSG_034_MSG_003_)",
        "note": "1 kPa = 10 mbar MSG_070_MSG_034_MSG_003_MSG_071_MSG_021_MSG_003_MSG_072_MSG_073_MSG_074_MSG_052_MSG_010_MSG_011_MSG_014_MSG_075_MSG_076_MSG_077_MSG_010_MSG_078_MSG_079_MSG_080_MSG_003_MSG_065_MSG_020_",
    },
    {
        "canonical": "temperature",
        "dsa_dsb_native": "sensor_3 / RawS3 (MSG_081_CMSG_014_MSG_082_MSG_083_MSG_084_MSG_085_MSG_039_)",
        "dsc_native": "other_3 (MSG_081_CMSG_014_MSG_041_MSG_042_MSG_086_MSG_087_MSG_055_MSG_034_MSG_088_MSG_089_)",
        "note": "MSG_055_MSG_007_MSG_056_MSG_057_MSG_014_DSC MSG_075_MSG_082_MSG_083_MSG_084_MSG_088_MSG_089_MSG_045_MSG_014_MSG_015_MSG_016_MSG_090_MSG_091_MSG_011_MSG_064_MSG_051_MSG_052_",
    },
)


def normalize_col_name(name: str) -> str:
    return " ".join(str(name).lstrip("\ufeff").strip().lower().split())


def resolve_column_map(columns: list[str], aliases: dict[str, tuple[str, ...]]) -> dict[str, Any]:
    """MSG_092_MSG_093_MSG_094_MSG_095_MSG_046_MSG_034_MSG_096_MSG_097_MSG_045_MSG_046_MSG_043_MSG_098_MSG_099_ mapped/unmapped/ambiguousMSG_014_MSG_021_MSG_010_MSG_066_MSG_067_MSG_100_MSG_051_MSG_101_"""
    normalized = [normalize_col_name(col) for col in columns]
    mapped: dict[str, dict[str, Any]] = {}
    used_indices: set[int] = set()
    ambiguous: dict[str, list[str]] = {}
    for canonical, candidates in aliases.items():
        candidate_set = {normalize_col_name(item) for item in candidates}
        hits = [idx for idx, norm in enumerate(normalized) if norm in candidate_set]
        if len(hits) > 1:
            ambiguous[canonical] = [columns[idx] for idx in hits]
        elif len(hits) == 1:
            idx = hits[0]
            mapped[canonical] = {"index": idx, "column": columns[idx]}
            used_indices.add(idx)
    unmapped = [columns[idx] for idx in range(len(columns)) if idx not in used_indices]
    return {"mapped": mapped, "unmapped": unmapped, "ambiguous": ambiguous}


def file_sha256(path: Path) -> str:
    digest = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << PARAM_009), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
    return sha256(raw).hexdigest()


def write_json_exclusive(path: Path, payload: Any) -> str:
    data = (json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    with Path(path).open("xb") as stream:
        stream.write(data)
    return sha256(data).hexdigest()


def write_bytes_exclusive(path: Path, payload: bytes) -> str:
    with Path(path).open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()


def compute_002_fingerprint(suite_x_root: Path = SUITE_X_ROOT) -> dict[str, Any]:
    root = Path(suite_x_root)
    relpaths = list(FROZEN_002_PY_RELPATHS) + list(FROZEN_002_JSON_RELPATHS)
    outer = sha256()
    missing: list[str] = []
    for rel in relpaths:
        target = root / rel
        if not target.is_file():
            missing.append(rel)
            continue
        outer.update(sha256(target.read_bytes()).digest())
    if missing:
        raise RuntimeError(f"002 MSG_102_MSG_103_MSG_104_MSG_105_MSG_106_MSG_107_: {missing}")
    return {
        "count": len(relpaths),
        "py_count": len(FROZEN_002_PY_RELPATHS),
        "json_count": len(FROZEN_002_JSON_RELPATHS),
        "fingerprint": outer.hexdigest(),
    }


def verify_002_frozen(suite_x_root: Path = SUITE_X_ROOT) -> str:
    info = compute_002_fingerprint(suite_x_root)
    if info["count"] != PARAM_012 or info["fingerprint"] != FROZEN_002_FINGERPRINT:
        raise RuntimeError(
            f"002 MSG_102_MSG_103_MSG_108_MSG_109_MSG_110_MSG_111_MSG_032_: count={info['count']}, "
            f"actual={info['fingerprint']}, expected={FROZEN_002_FINGERPRINT}"
        )
    return info["fingerprint"]


def compute_prep_code_sha256(prep_dir: Path | None = None) -> str:
    base = PREP_DIR if prep_dir is None else Path(prep_dir)
    outer = sha256()
    for name in PREP_HASH_FILES:
        target = base / name
        if not target.is_file():
            raise RuntimeError(f"MSG_031_MSG_112_MSG_055_MSG_113_MSG_104_MSG_105_MSG_106_MSG_107_: {target}")
        outer.update(name.encode("utf-8"))
        outer.update(b"\0")
        outer.update(sha256(target.read_bytes()).digest())
    return outer.hexdigest()


def load_prep_modules(prep_dir: Path | None = None) -> dict[str, Any]:
    base = PREP_DIR if prep_dir is None else Path(prep_dir)
    loaded: dict[str, Any] = {}
    for name in PREP_MODULE_FILES:
        stem = name[:-PARAM_013]
        path = base / name
        if not path.is_file():
            raise FileNotFoundError(f"MSG_106_MSG_107_MSG_031_MSG_112_MSG_114_MSG_115_: {path}")
        spec = importlib.util.spec_from_file_location(f"suite_x_prep_{stem}", str(path))
        if spec is None or spec.loader is None:
            raise ImportError(f"MSG_075_MSG_116_MSG_078_MSG_117_MSG_114_MSG_115_: {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        loaded[stem] = module
    return loaded


def build_default_sources(
    repo_root: Path = REPO_ROOT,
    dsc_dir: Path = DEFAULT_DSC_DIR,
) -> list[dict[str, Any]]:
    repo = Path(repo_root)
    dsc = Path(dsc_dir)
    sources: list[dict[str, Any]] = []
    for idx in (1, 2, PARAM_013):
        rel = f"data/dsa/raw/DSA_Series_part{idx}.csv"
        sources.append({
            "source_id": f"DSA_raw_part{idx}",
            "dataset": "DSA",
            "role": "raw",
            "segment_id": 1,
            "part_index": idx,
            "path": repo / rel,
            "rel_key": rel,
            "header_rows": 1,
            "time_unit": "h",
            "exclusive_upper_h": EXCLUSIVE_UPPER_H["DSA"],
            "train_upper_exclusive_h": TRAIN_UPPER_EXCLUSIVE_H["DSA"],
            "locked_excluded_file": False,
        })
    dsa_proc = "data/dsa/processed/DSA_processed_ref.csv"
    sources.append({
        "source_id": "DSA_processed",
        "dataset": "DSA",
        "role": "processed",
        "segment_id": 1,
        "part_index": None,
        "path": repo / dsa_proc,
        "rel_key": dsa_proc,
        "header_rows": 1,
        "time_unit": "h",
        "exclusive_upper_h": EXCLUSIVE_UPPER_H["DSA"],
        "train_upper_exclusive_h": TRAIN_UPPER_EXCLUSIVE_H["DSA"],
        "locked_excluded_file": False,
    })
    dsb_raw = "data/dsb/raw/DSB_Series_part1.csv"
    sources.append({
        "source_id": "DSB_raw_part1",
        "dataset": "DSB",
        "role": "raw",
        "segment_id": 1,
        "part_index": 1,
        "path": repo / dsb_raw,
        "rel_key": dsb_raw,
        "header_rows": 1,
        "time_unit": "h",
        "exclusive_upper_h": EXCLUSIVE_UPPER_H["DSB"],
        "train_upper_exclusive_h": TRAIN_UPPER_EXCLUSIVE_H["DSB"],
        "locked_excluded_file": False,
    })
    dsb_proc = "data/dsb/processed/DSB_processed_ref.csv"
    sources.append({
        "source_id": "DSB_processed",
        "dataset": "DSB",
        "role": "processed",
        "segment_id": 1,
        "part_index": None,
        "path": repo / dsb_proc,
        "rel_key": dsb_proc,
        "header_rows": 1,
        "time_unit": "h",
        "exclusive_upper_h": EXCLUSIVE_UPPER_H["DSB"],
        "train_upper_exclusive_h": TRAIN_UPPER_EXCLUSIVE_H["DSB"],
        "locked_excluded_file": False,
    })
    for seg_id, fname in enumerate(DSC_EXPECTED_FILES, 1):
        sources.append({
            "source_id": f"DSC_seg{seg_id:02d}_{fname[:-PARAM_014]}",
            "dataset": "DSC",
            "role": "raw",
            "segment_id": seg_id,
            "part_index": seg_id,
            "path": dsc / fname,
            "rel_key": fname,
            "header_rows": PARAM_013,
            "time_unit": "s",
            "exclusive_upper_h": None,
            "train_upper_exclusive_h": None,
            "locked_excluded_file": seg_id in DSC_SEGMENT_SPLITS["locked_excluded"],
        })
    return sources
