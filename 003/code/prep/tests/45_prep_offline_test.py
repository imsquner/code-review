
from __future__ import annotations

import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

import pytest


PREP_DIR = Path(__file__).resolve().parents[1]
if str(PREP_DIR) not in sys.path:
    sys.path.insert(0, str(PREP_DIR))


def _load_modules():
    import importlib.util

    loaded = {}
    for stem in ("40_prep_config", "41_stream_boundary", "42_audit_3a", "43_build_dev_copy_3b", "44_verify_dev_copy"):
        name = f"suite_x_prep_{stem}"
        spec = importlib.util.spec_from_file_location(name, str(PREP_DIR / f"{stem}.py"))
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        loaded[stem] = module
    return loaded


MODS = _load_modules()
CFG = MODS["40_prep_config"]
SCAN = MODS["41_stream_boundary"]
AUDIT3A = MODS["42_audit_3a"]
BUILD3B = MODS["43_build_dev_copy_3b"]
VERIFY3B = MODS["44_verify_dev_copy"]


def _fsha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _write_csv_bytes(path: Path, text: str, *, bom: bool = False, poison_after: bytes = b"") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8") + poison_after
    path.write_bytes(raw)
    return path


def _make_synthetic_env(
    tmp_path: Path,
    *,
    extra_dsc_csv: bool = False,
    proc_mode: str = "exact",
    delimiter: str = ",",
    raw_v0: str | None = None,
    proc_v0: str | None = None,
    drop_lock_entry: bool = False,
    drop_dsc_seg_row_meta: bool = False,
    corrupt_dsc_header_lock: bool = False,
    dsc_unit_override: str | None = None,
) -> dict:
    """MSG_277_MSG_278_MSG_430_MSG_189_MSG_048_MSG_329_MSG_431_MSG_121_MSG_122_MSG_012_MSG_245_MSG_355_MSG_134_MSG_135_MSG_155_MSG_119_MSG_141_MSG_142_+MSG_120_MSG_116_ UTF-8MSG_013_MSG_210_ 26 MSG_240_MSG_068_MSG_238_MSG_354_MSG_207_MSG_188_MSG_071_MSG_296_MSG_297_MSG_189_MSG_101_"""
    dsa_raw_dir = tmp_path / "data/dsa/raw"
    dsa_proc_dir = tmp_path / "data/dsa/processed"
    dsb_raw_dir = tmp_path / "data/dsb/raw"
    dsb_proc_dir = tmp_path / "data/dsb/processed"
    dsc_dir = tmp_path / "dsc/dataset"

    hdr = delimiter.join(["Time (h)", "RawSig (u1)", "I (A)", "RawS1 (u2)", "RawS2 (u3)", "RawS3 (u4)"])
    proc_hdr = ",".join(["time", "raw_group_value", "auxiliary", "sensor_1", "sensor_2", "sensor_3"])

    def row_str(t, v, i, h2, p, temp, sep=delimiter):
        return sep.join([f"{t}", f"{v}", f"{i}", f"{h2}", f"{p}", f"{temp}"])

    p1_rows = [
        (0.0, raw_v0 if raw_v0 is not None else "3.30", "70.0", "1.0", "1300.0", "55.0"),
        (PARAM_031, "3.25", "70.0", "1.0", "1300.0", "55.0"),
        (PARAM_032, "3.20", "70.0", "1.0", "1300.0", "55.0"),
    ]
    p2_dev_rows = [(PARAM_002, "3.19", "70.0", "1.0", "1300.0", "55.0"), (PARAM_033, "3.15", "70.0", "1.0", "1300.0", "55.0")]
    sep_b = delimiter.encode("ascii")
    p2_lock_first_row = b'KEY_U1' + sep_b + b'"\xff\xfe\x80"' + sep_b + b'BAD' + sep_b + b'0' + sep_b + b'0' + sep_b + b'0\r\n'
    poison_next = b'926.0' + sep_b + b'\xff\xfe\x80\x81' + sep_b + b'BAD' + sep_b + b'0' + sep_b + b'0' + sep_b + b'0\r\n'

    p1_text = hdr + "\r\n" + "\r\n".join(row_str(*r) for r in p1_rows) + "\r\n"
    p2_prefix_text = hdr + "\r\n" + "\r\n".join(row_str(*r) for r in p2_dev_rows) + "\r\n"

    dsa_p1 = _write_csv_bytes(dsa_raw_dir / "DSA_Series_part1.csv", p1_text)
    dsa_p2 = _write_csv_bytes(dsa_raw_dir / "DSA_Series_part2.csv", p2_prefix_text, poison_after=p2_lock_first_row + poison_next)
    dsa_p3 = _write_csv_bytes(
        dsa_raw_dir / "DSA_Series_part3.csv",
        hdr + "\r\n",
        poison_after=b'930.0' + sep_b + b'"\xff\xfe\x80"' + sep_b + b'0' + sep_b + b'0' + sep_b + b'0' + sep_b + b'0\r\n',
    )
    expected_p2_stop_byte = len(p2_prefix_text.encode("utf-8"))

    dsa_all_dev = list(p1_rows) + list(p2_dev_rows)
    if proc_mode == "precision_only":
        dsa_proc_hdr = proc_hdr
        dsa_proc_lines = [row_str(t, f"{float(v) + PARAM_034:.9f}", i, h2, p, temp, sep=",") for t, v, i, h2, p, temp in dsa_all_dev]
    elif proc_mode == "extra_unmapped_col":
        dsa_proc_hdr = proc_hdr + ",extra_note_col"
        dsa_proc_lines = [row_str(*r, sep=",") + ",99.0" for r in dsa_all_dev]
    elif proc_mode == "missing_primary_value_col":
        dsa_proc_hdr = ",".join(["time", "auxiliary", "sensor_1", "sensor_2", "sensor_3"])
        dsa_proc_lines = [",".join([str(t), str(i), str(h2), str(p), str(temp)]) for t, _, i, h2, p, temp in dsa_all_dev]
    elif proc_mode == "deleted_row":
        dsa_proc_hdr = proc_hdr
        dsa_proc_lines = [row_str(*r, sep=",") for r in dsa_all_dev[:-1]]
    elif proc_mode == "added_interp_row":
        dsa_proc_hdr = proc_hdr
        altered = list(dsa_all_dev)
        altered.insert(1, (PARAM_035, "3.275", "70.0", "1.0", "1300.0", "55.0"))
        dsa_proc_lines = [row_str(*r, sep=",") for r in altered]
    elif proc_mode == "altered_value":
        dsa_proc_hdr = proc_hdr
        altered = list(dsa_all_dev)
        altered[0] = (0.0, "3.55", "70.0", "1.0", "1300.0", "55.0")
        dsa_proc_lines = [row_str(*r, sep=",") for r in altered]
    elif proc_mode == "custom_v0":
        dsa_proc_hdr = proc_hdr
        altered = list(dsa_all_dev)
        altered[0] = (0.0, proc_v0, "70.0", "1.0", "1300.0", "55.0")
        dsa_proc_lines = [row_str(*r, sep=",") for r in altered]
    elif proc_mode == "zero_time_overlap":
        dsa_proc_hdr = proc_hdr
        dsa_proc_lines = [row_str(t + PARAM_036, v, i, h2, p, temp, sep=",") for t, v, i, h2, p, temp in dsa_all_dev]
    else:
        dsa_proc_hdr = proc_hdr
        dsa_proc_lines = [row_str(*r, sep=",") for r in dsa_all_dev]

    dsa_proc = _write_csv_bytes(
        dsa_proc_dir / "DSA_processed_ref.csv",
        dsa_proc_hdr + "\n" + "\n".join(dsa_proc_lines) + "\n",
        poison_after=b'KEY_U1,"\xff\xfe",0,0,0,0\n',
    )

    dsb_dev_rows = [
        (0.0, "3.31", "70.0", "1.0", "1300.0", "55.0"),
        (PARAM_037, "3.24", "70.0", "1.0", "1300.0", "55.0"),
        (PARAM_003, "3.23", "70.0", "1.0", "1300.0", "55.0"),
        (PARAM_038, "3.18", "70.0", "1.0", "1300.0", "55.0"),
    ]
    dsb_prefix_text = hdr + "\n" + "\n".join(row_str(*r) for r in dsb_dev_rows) + "\n"
    expected_dsb_stop_byte = len(dsb_prefix_text.encode("utf-8"))
    dsb_raw = _write_csv_bytes(
        dsb_raw_dir / "DSB_Series_part1.csv",
        dsb_prefix_text,
        poison_after=b'KEY_U2' + sep_b + b'"\xff\xfe\x80"' + sep_b + b'0' + sep_b + b'0' + sep_b + b'0' + sep_b + b'0\n',
    )
    dsb_proc = _write_csv_bytes(
        dsb_proc_dir / "DSB_processed_ref.csv",
        proc_hdr + "\n" + "\n".join(row_str(*r, sep=",") for r in dsb_dev_rows) + "\n",
        poison_after=b'KEY_U2,"\xff\xfe",0,0,0,0\n',
    )

    unit_pressure = dsc_unit_override if dsc_unit_override is not None else "U_OTHER2"
    dsc_h0 = ",time,auxiliary,primary_value,other_1,other_2,other_3"
    dsc_h1 = f"0,s,A,V,U_OTHER1,{unit_pressure},MSG_081_C"
    dsc_h2 = "1,Elapsed time,auxiliary,primary_value,other_1,other_2,other_3"
    dsc_hdr = f"{dsc_h0}\r\n{dsc_h1}\r\n{dsc_h2}\r\n"
    dsc_headers_list = [dsc_h0, dsc_h1, dsc_h2]

    dsc_id_pairs = []
    dsc_seg_meta = []
    for seg_id, fname in enumerate(CFG.DSC_EXPECTED_FILES, 1):
        fpath = dsc_dir / fname
        if seg_id <= PARAM_005:
            body = "\r\n".join([
                f"0,0.0,9.5,{PARAM_039 - PARAM_040*seg_id:.4f},1.2,10.0,60.0",
                f"1,0.98,9.5,{PARAM_041 - PARAM_040*seg_id:.4f},1.2,10.0,60.0",
                f"2,2.01,9.5,{PARAM_042 - PARAM_040*seg_id:.4f},1.2,10.0,60.0",
                f"3,3.00,9.5,{PARAM_043 - PARAM_040*seg_id:.4f},1.2,10.0,60.0",
            ]) + "\r\n"
            _write_csv_bytes(fpath, dsc_hdr + body, bom=True)
            if not (drop_dsc_seg_row_meta and seg_id == PARAM_025):
                dsc_seg_meta.append({"segment": seg_id, "file": fname, "raw_rows": PARAM_014})
        else:
            _write_csv_bytes(fpath, dsc_hdr, bom=True, poison_after=b'0,0.0,"\xff\xfe\x80",999999.0,0,0,0\r\n')
            dsc_seg_meta.append({"segment": seg_id, "file": fname, "raw_rows": 1})
        hdr_rec = ["CORRUPTED", dsc_h1, dsc_h2] if (corrupt_dsc_header_lock and seg_id == PARAM_006) else dsc_headers_list
        dsc_id_pairs.append({"name": fname, "sha256": [_fsha(fpath), _fsha(fpath)], "equal": True, "headers": hdr_rec})

    if extra_dsc_csv:
        _write_csv_bytes(dsc_dir / "extra_21st.csv", "a,b\n1,2\n")

    dsa2_lock_list = []
    for rel, path in [
        ("data/dsa/raw/DSA_Series_part1.csv", dsa_p1),
        ("data/dsa/raw/DSA_Series_part2.csv", dsa_p2),
        ("data/dsa/raw/DSA_Series_part3.csv", dsa_p3),
        ("data/dsa/processed/DSA_processed_ref.csv", dsa_proc),
        ("data/dsb/raw/DSB_Series_part1.csv", dsb_raw),
        ("data/dsb/processed/DSB_processed_ref.csv", dsb_proc),
    ]:
        if drop_lock_entry and rel == "data/dsb/raw/DSB_Series_part1.csv":
            continue
        dsa2_lock_list.append({"path": rel, "size_bytes": path.stat().st_size, "sha256": _fsha(path)})

    dsa2_lock_path = tmp_path / "locks/data_files_sha256.json"
    dsc_id_path = tmp_path / "locks/source_identity.json"
    dsc_win_path = tmp_path / "locks/r2_windows_audit.json"
    dsa2_lock_path.parent.mkdir(parents=True, exist_ok=True)
    dsa2_lock_path.write_text(json.dumps(dsa2_lock_list, indent=2), encoding="utf-8")
    dsc_id_path.write_text(json.dumps({"source_pairs": dsc_id_pairs}, indent=2), encoding="utf-8")
    dsc_win = {
        "segments": dsc_seg_meta,
        "summary": {
            "3": {
                "train": {"segments": list(range(2, PARAM_005)), "origin_start_h": PARAM_044, "origin_end_h": PARAM_045},
                "validation": {"segments": [PARAM_004, PARAM_005, PARAM_006], "origin_start_h": PARAM_046, "origin_end_h": PARAM_047},
                "test": {"segments": [PARAM_006, PARAM_007, PARAM_008, PARAM_009], "origin_start_h": PARAM_048, "origin_end_h": PARAM_049},
            },
            "6": {
                "train": {"segments": list(range(2, PARAM_005)), "origin_start_h": PARAM_044, "origin_end_h": PARAM_050},
                "validation": {"segments": [PARAM_004, PARAM_005, PARAM_006], "origin_start_h": PARAM_051, "origin_end_h": PARAM_052},
                "test": {"segments": [PARAM_006, PARAM_007, PARAM_008, PARAM_009], "origin_start_h": PARAM_053, "origin_end_h": PARAM_054},
            },
            "12": {
                "train": {"segments": list(range(2, PARAM_004)), "origin_start_h": PARAM_044, "origin_end_h": PARAM_055},
                "validation": {"segments": [PARAM_004, PARAM_005], "origin_start_h": PARAM_056, "origin_end_h": PARAM_057},
                "test": {"segments": [PARAM_006, PARAM_007, PARAM_008, PARAM_009], "origin_start_h": PARAM_058, "origin_end_h": PARAM_059},
            },
        },
    }
    dsc_win_path.write_text(json.dumps(dsc_win, indent=2), encoding="utf-8")

    return {
        "sources": CFG.build_default_sources(tmp_path, dsc_dir),
        "dsa2_lock": dsa2_lock_path,
        "dsc_identity": dsc_id_path,
        "dsc_windows": dsc_win_path,
        "dsa_p2": dsa_p2,
        "expected_p2_stop_byte": expected_p2_stop_byte,
        "expected_dsb_stop_byte": expected_dsb_stop_byte,
    }


def _make_approval_from_3a(audit_dir: Path, approval_path: Path) -> dict:
    proposal = json.loads((audit_dir / "boundary_proposal.json").read_text(encoding="utf-8"))
    expected = BUILD3B.expected_entries_from_proposal(proposal)
    approval = {
        "approved": True,
        "approved_by": "reviewer",
        "approved_utc": "2020-01-01T00:00:00+00:00",
        "stage": "3B",
        "audit_3a_manifest_sha256": _fsha(audit_dir / "manifest.json"),
        "boundary_proposal_sha256": _fsha(audit_dir / "boundary_proposal.json"),
        "report_md_sha256": _fsha(audit_dir / "MSG_050_MSG_337_MSG_338_MSG_339_.md"),
        "prep_code_sha256": CFG.compute_prep_code_sha256(),
        "approved_entries": list(expected.values()),
    }
    approval_path.write_text(json.dumps(approval, indent=2), encoding="utf-8")
    return approval


def test_frozen_002_fingerprint_intact():
    assert CFG.verify_002_frozen() == CFG.FROZEN_002_FINGERPRINT


@pytest.mark.parametrize("delimiter", [",", ";"])
def test_zero_byte_read_past_time_delimiter_on_first_locked_row(tmp_path, delimiter):
    env = _make_synthetic_env(tmp_path, extra_dsc_csv=True, delimiter=delimiter)
    audit_dir = tmp_path / "audit_3a"
    manifest = AUDIT3A.run_audit_3a(
        env["sources"],
        dsa2_lock_path=env["dsa2_lock"],
        dsc_identity_path=env["dsc_identity"],
        dsc_windows_path=env["dsc_windows"],
        output_dir=audit_dir,
        verify_002=True,
    )
    assert manifest["scanner_locked_sensor_bytes_read_total"] == 0
    assert manifest["locked_zone_sensor_columns_parsed_total"] == 0
    assert manifest["ready_for_3b_signoff"] is True

    proposal = json.loads((audit_dir / "boundary_proposal.json").read_text(encoding="utf-8"))
    by_id = {r["source_id"]: r for r in proposal["sources"]}
    assert by_id["DSA_raw_part2"]["stop_row"] == 2
    assert by_id["DSA_raw_part2"]["stop_byte"] == env["expected_p2_stop_byte"]
    
    assert by_id["DSA_raw_part2"]["first_excluded_row_prefix_bytes_read"] == len(b"KEY_U1,")
    assert by_id["DSA_raw_part2"]["scanner_locked_sensor_bytes_read"] == 0
    assert by_id["DSA_raw_part3"]["first_excluded_row_prefix_bytes_read"] == len(b"KEY_E1,")
    assert by_id["DSB_raw_part1"]["stop_byte"] == env["expected_dsb_stop_byte"]
    assert by_id["DSB_raw_part1"]["first_excluded_row_prefix_bytes_read"] == len(b"KEY_U2,")


def test_missing_locks_headers_and_units_enforced(tmp_path):
    env_l = _make_synthetic_env(tmp_path / "m_lock", drop_lock_entry=True)
    with pytest.raises(RuntimeError, match="MSG_296_MSG_297_MSG_189_MSG_106_MSG_304_"):
        AUDIT3A.run_audit_3a(
            env_l["sources"],
            dsa2_lock_path=env_l["dsa2_lock"],
            dsc_identity_path=env_l["dsc_identity"],
            dsc_windows_path=env_l["dsc_windows"],
            output_dir=tmp_path / "m_lock/out",
            verify_002=True,
        )

    env_s = _make_synthetic_env(tmp_path / "m_seg", drop_dsc_seg_row_meta=True)
    with pytest.raises(RuntimeError, match="MSG_106_MSG_304_MSG_130_MSG_155_MSG_164_MSG_162_MSG_163_"):
        AUDIT3A.run_audit_3a(
            env_s["sources"],
            dsa2_lock_path=env_s["dsa2_lock"],
            dsc_identity_path=env_s["dsc_identity"],
            dsc_windows_path=env_s["dsc_windows"],
            output_dir=tmp_path / "m_seg/out",
            verify_002=True,
        )

    env_h = _make_synthetic_env(tmp_path / "m_hdr", corrupt_dsc_header_lock=True)
    with pytest.raises(RuntimeError, match="MSG_034_MSG_035_MSG_071_MSG_296_MSG_297_"):
        AUDIT3A.run_audit_3a(
            env_h["sources"],
            dsa2_lock_path=env_h["dsa2_lock"],
            dsc_identity_path=env_h["dsc_identity"],
            dsc_windows_path=env_h["dsc_windows"],
            output_dir=tmp_path / "m_hdr/out",
            verify_002=True,
        )

    env_u = _make_synthetic_env(tmp_path / "m_unit", dsc_unit_override="mbar")
    m_u = AUDIT3A.run_audit_3a(
        env_u["sources"],
        dsa2_lock_path=env_u["dsa2_lock"],
        dsc_identity_path=env_u["dsc_identity"],
        dsc_windows_path=env_u["dsc_windows"],
        output_dir=tmp_path / "m_unit/out",
        verify_002=True,
    )
    assert m_u["ready_for_3b_signoff"] is False
    assert m_u["blocking_issues_count"] >= 1


@pytest.mark.parametrize(
    "mode,raw_v0,proc_v0,expected_cls,expect_ready",
    [
        ("exact", None, None, "EXACT_MATCH", True),
        ("precision_only", None, None, "WITHIN_1E6_TOLERANCE_OR_EXTRA_COLS", True),
        ("custom_v0", "3.30", "3.3", "WITHIN_1E6_TOLERANCE_OR_EXTRA_COLS", True),
        ("extra_unmapped_col", None, None, "WITHIN_1E6_TOLERANCE_OR_EXTRA_COLS", True),
        ("missing_primary_value_col", None, None, "UNPROVEN_INSUFFICIENT_COLUMNS", False),
        ("zero_time_overlap", None, None, "UNPROVEN_ZERO_TIME_OVERLAP", False),
        ("deleted_row", None, None, "MODIFIED_OR_DIVERGENT", True),
        ("added_interp_row", None, None, "MODIFIED_OR_DIVERGENT", True),
        ("altered_value", None, None, "MODIFIED_OR_DIVERGENT", True),
        ("custom_v0", "bad", " bad ", "MODIFIED_OR_DIVERGENT", False),
        ("custom_v0", "9007199254740992", "9007199254740993", "MODIFIED_OR_DIVERGENT", True),
        ("custom_v0", "0", "0.00000100000000000000000000000000000001", "MODIFIED_OR_DIVERGENT", True),
    ],
)
def test_raw_vs_processed_decimal_and_no_strip(tmp_path, mode, raw_v0, proc_v0, expected_cls, expect_ready):
    env = _make_synthetic_env(tmp_path, proc_mode=mode, raw_v0=raw_v0, proc_v0=proc_v0)
    audit_dir = tmp_path / "audit_3a"
    manifest = AUDIT3A.run_audit_3a(
        env["sources"],
        dsa2_lock_path=env["dsa2_lock"],
        dsc_identity_path=env["dsc_identity"],
        dsc_windows_path=env["dsc_windows"],
        output_dir=audit_dir,
        verify_002=True,
    )
    diff = json.loads((audit_dir / "raw_vs_processed_diff.json").read_text(encoding="utf-8"))
    assert diff["datasets"]["DSA"]["classification"] == expected_cls
    assert manifest["ready_for_3b_signoff"] is expect_ready


def test_malformed_quote_and_nul_byte_rejected(tmp_path):
    malformed = _write_csv_bytes(tmp_path / "malformed.csv", 'time,v,i\n0,x"a,b",2\n')
    with pytest.raises(ValueError, match="MSG_045_MSG_164_|MSG_141_MSG_142_"):
        SCAN.scan_time_boundary(malformed, exclusive_upper_h=PARAM_060, header_rows=1, time_unit="h")

    
    equal_col_quote = _write_csv_bytes(tmp_path / "eq_quote.csv", 'time,v,i\n0,x"a,2\n')
    with pytest.raises(ValueError, match="MSG_141_MSG_142_"):
        SCAN.scan_time_boundary(equal_col_quote, exclusive_upper_h=PARAM_060, header_rows=1, time_unit="h")
    with pytest.raises(ValueError, match="MSG_141_MSG_142_"):
        SCAN.parse_csv_bytes_strict(equal_col_quote.read_bytes(), delimiter=",", header_rows=1)

    
    time_col_not_first = _write_csv_bytes(tmp_path / "tcol1.csv", "v,time,i\nSECRET,KEY_U1,TAIL\n")
    with pytest.raises(ValueError, match="MSG_193_ 0 MSG_045_"):
        SCAN.scan_time_boundary(time_col_not_first, exclusive_upper_h=PARAM_000, header_rows=1, time_unit="h")

    nul_csv = _write_csv_bytes(tmp_path / "nul.csv", "time,v\n0,3.3\n", poison_after=b"\x00extra\n")
    with pytest.raises(ValueError, match="NUL"):
        SCAN.scan_time_boundary(nul_csv, exclusive_upper_h=PARAM_060, header_rows=1, time_unit="h")


def test_weak_one_point_overlap_and_missing_dsc_headers_blocked(tmp_path):
    
    raw_cols = ["Time (h)", "RawSig (u1)", "I (A)", "RawS1 (u2)", "RawS2 (u3)", "RawS3 (u4)"]
    proc_cols = ["time", "raw_group_value", "auxiliary", "sensor_1", "sensor_2", "sensor_3"]
    raw_rows = [["1", "11", "11", "11", "11", "11"], ["2", "11", "11", "11", "11", "11"]]
    proc_rows = [["1.0000000004", "99", "99", "99", "99", "99"], ["3", "99", "99", "99", "99", "99"]]
    inv_by_id = {"r1": {"size_bytes": PARAM_061}, "p1": {"size_bytes": PARAM_061}}
    dummy_scan = {"source_id": "p1", "delimiter": ",", "dev_bytes": PARAM_061, "header_end_byte": PARAM_009}
    res = AUDIT3A._compare_raw_and_processed(
        "DSA",
        [({"source_id": "r1"}, raw_cols, raw_rows)],
        [dummy_scan],
        proc_cols,
        proc_rows,
        dummy_scan,
        inv_by_id,
        CFG,
    )
    assert res["classification"] == "UNPROVEN_INSUFFICIENT_OVERLAP_OR_VALUE_MISMATCH"
    issues = AUDIT3A._collect_blocking_issues({"datasets": {"DSA": res, "DSB": {"classification": "EXACT_MATCH"}}}, {"raw_quality": []}, [])
    assert len(issues) == 1 and "UNPROVEN_" in issues[0]

    
    env_mh = _make_synthetic_env(tmp_path / "missing_hdrs")
    id_json = json.loads(env_mh["dsc_identity"].read_text(encoding="utf-8"))
    del id_json["source_pairs"][0]["headers"]
    env_mh["dsc_identity"].write_text(json.dumps(id_json), encoding="utf-8")
    with pytest.raises(RuntimeError, match="3 MSG_155_MSG_034_MSG_035_"):
        AUDIT3A.run_audit_3a(
            env_mh["sources"],
            dsa2_lock_path=env_mh["dsa2_lock"],
            dsc_identity_path=env_mh["dsc_identity"],
            dsc_windows_path=env_mh["dsc_windows"],
            output_dir=tmp_path / "missing_hdrs/out",
            verify_002=True,
        )


def test_round3_approval_and_verify_hardening(tmp_path, monkeypatch):
    env = _make_synthetic_env(tmp_path)
    audit_dir = tmp_path / "audit_3a"
    AUDIT3A.run_audit_3a(
        env["sources"],
        dsa2_lock_path=env["dsa2_lock"],
        dsc_identity_path=env["dsc_identity"],
        dsc_windows_path=env["dsc_windows"],
        output_dir=audit_dir,
        verify_002=True,
    )
    approval_path = tmp_path / "approval_3b.json"
    base_approval = _make_approval_from_3a(audit_dir, approval_path)

    
    bad_utc = dict(base_approval, approved_utc="unknown")
    p_bad_utc = tmp_path / "bad_utc.json"
    p_bad_utc.write_text(json.dumps(bad_utc), encoding="utf-8")
    with pytest.raises(PermissionError, match="ISO-8601"):
        BUILD3B.build_dev_copies(p_bad_utc, audit_dir, tmp_path / "c_bad_utc")

    
    same_dir = tmp_path / "same_dir"
    with pytest.raises(ValueError, match="MSG_251_MSG_068_MSG_174_MSG_422_MSG_423_"):
        BUILD3B.build_dev_copies(approval_path, audit_dir, same_dir, export_sample_dir=same_dir)
    with pytest.raises(ValueError, match="MSG_251_MSG_068_MSG_174_MSG_422_MSG_423_"):
        BUILD3B.build_dev_copies(approval_path, audit_dir, same_dir, export_sample_dir=same_dir / "samples")

    
    unproven_audit = tmp_path / "unproven_audit"
    unproven_audit.mkdir()
    for p in audit_dir.iterdir():
        (unproven_audit / p.name).write_bytes(p.read_bytes())
    up = json.loads((unproven_audit / "boundary_proposal.json").read_text(encoding="utf-8"))
    up["ready_for_3b_signoff"] = False
    up["blocking_issues"] = ["DSA raw/processed MSG_011_MSG_188_MSG_275_MSG_330_MSG_260_ (UNPROVEN_ZERO_TIME_OVERLAP): none"]
    (unproven_audit / "boundary_proposal.json").write_text(json.dumps(up, indent=2), encoding="utf-8")
    um = json.loads((unproven_audit / "manifest.json").read_text(encoding="utf-8"))
    um["ready_for_3b_signoff"] = False
    um["blocking_issues_count"] = 1
    um["outputs_sha256"]["boundary_proposal.json"] = _fsha(unproven_audit / "boundary_proposal.json")
    (unproven_audit / "manifest.json").write_text(json.dumps(um, indent=2), encoding="utf-8")
    uapp = dict(
        base_approval,
        audit_3a_manifest_sha256=_fsha(unproven_audit / "manifest.json"),
        boundary_proposal_sha256=_fsha(unproven_audit / "boundary_proposal.json"),
        acknowledged_blocking_issues=True,
        acknowledged_issues=up["blocking_issues"],
    )
    p_uapp = tmp_path / "uapp.json"
    p_uapp.write_text(json.dumps(uapp), encoding="utf-8")
    with pytest.raises(PermissionError, match="UNPROVEN_"):
        BUILD3B.build_dev_copies(p_uapp, unproven_audit, tmp_path / "c_unproven")

    
    copy_dir = tmp_path / "copy_ok"
    sample_dir = tmp_path / "sample_ok"
    BUILD3B.build_dev_copies(approval_path, audit_dir, copy_dir, export_sample_dir=sample_dir, sample_rows=2)
    open_calls = []
    real_oah = SCAN.open_and_hash_once
    def _spy_oah(*args, **kwargs):
        open_calls.append(str(args[0]))
        return real_oah(*args, **kwargs)
    monkeypatch.setattr(SCAN, "open_and_hash_once", _spy_oah)
    res = VERIFY3B.verify_dev_copy(copy_dir, approval_path, audit_dir, expect_sample_dir=sample_dir)
    assert res["verdict"] == "PASS"
    
    assert len(open_calls) == len(res["details"]) == PARAM_009

    
    d_ob = tmp_path / "d_ob"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_ob)
    mob = json.loads((d_ob / "manifest.json").read_text(encoding="utf-8"))
    mob["files"][0]["output_bytes"] = -1
    (d_ob / "manifest.json").write_text(json.dumps(mob), encoding="utf-8")
    with pytest.raises(ValueError, match="output_bytes"):
        VERIFY3B.verify_dev_copy(d_ob, approval_path, audit_dir)

    
    d_ft = tmp_path / "d_ft"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_ft)
    mft = json.loads((d_ft / "manifest.json").read_text(encoding="utf-8"))
    mft["files"][0]["first_raw_time"] = -PARAM_062
    (d_ft / "manifest.json").write_text(json.dumps(mft), encoding="utf-8")
    with pytest.raises(ValueError, match="first_raw_time"):
        VERIFY3B.verify_dev_copy(d_ft, approval_path, audit_dir)

    
    d_sd = tmp_path / "d_sd"
    s_sd = tmp_path / "s_sd"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_sd, export_sample_dir=s_sd, sample_rows=2)
    msd = json.loads((d_sd / "manifest.json").read_text(encoding="utf-8"))
    dsa_entry = next(f for f in msd["sample_export"]["files"] if f["dataset"] == "DSA")
    dsb_entry = next(f for f in msd["sample_export"]["files"] if f["dataset"] == "DSB")
    dsb_entry["parent_output_file"] = dsa_entry["parent_output_file"]
    dsb_entry["sha256"] = dsa_entry["sha256"]
    (s_sd / dsb_entry["file"]).write_bytes((s_sd / dsa_entry["file"]).read_bytes())
    (s_sd / "sample_manifest.json").write_text(json.dumps(msd["sample_export"]), encoding="utf-8")
    (d_sd / "manifest.json").write_text(json.dumps(msd), encoding="utf-8")
    with pytest.raises(ValueError, match="MSG_164_MSG_077_MSG_358_MSG_036_MSG_342_MSG_071_MSG_426_MSG_387_MSG_314_MSG_010_MSG_064_MSG_273_"):
        VERIFY3B.verify_dev_copy(d_sd, approval_path, audit_dir, expect_sample_dir=s_sd)

    
    d_sr = tmp_path / "d_sr"
    s_sr = tmp_path / "s_sr"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_sr, export_sample_dir=s_sr, sample_rows=2)
    msr = json.loads((d_sr / "manifest.json").read_text(encoding="utf-8"))
    msr["sample_export"]["files"][0]["rows"] = -1
    (s_sr / "sample_manifest.json").write_text(json.dumps(msr["sample_export"]), encoding="utf-8")
    (d_sr / "manifest.json").write_text(json.dumps(msr), encoding="utf-8")
    with pytest.raises(ValueError, match="rows MSG_121_MSG_130_MSG_120_MSG_116_"):
        VERIFY3B.verify_dev_copy(d_sr, approval_path, audit_dir, expect_sample_dir=s_sr)


def test_3b_hard_gates_and_44_byte_exact_physical_proof(tmp_path):
    env = _make_synthetic_env(tmp_path)
    audit_dir = tmp_path / "audit_3a"
    AUDIT3A.run_audit_3a(
        env["sources"],
        dsa2_lock_path=env["dsa2_lock"],
        dsc_identity_path=env["dsc_identity"],
        dsc_windows_path=env["dsc_windows"],
        output_dir=audit_dir,
        verify_002=True,
    )
    approval_path = tmp_path / "approval_3b.json"
    base_approval = _make_approval_from_3a(audit_dir, approval_path)

    
    c_zero = tmp_path / "c_zero_sample"
    with pytest.raises(ValueError, match="sample_rows"):
        BUILD3B.build_dev_copies(approval_path, audit_dir, c_zero, export_sample_dir=tmp_path / "s_zero", sample_rows=0)
    assert not c_zero.exists()

    
    bad_report_sha = dict(base_approval, report_md_sha256="a" * PARAM_021)
    p_bad_rep = tmp_path / "bad_rep.json"
    p_bad_rep.write_text(json.dumps(bad_report_sha), encoding="utf-8")
    with pytest.raises(PermissionError, match="MSG_050_MSG_337_MSG_338_MSG_339_"):
        BUILD3B.build_dev_copies(p_bad_rep, audit_dir, tmp_path / "c_bad_rep")

    
    fake_audit = tmp_path / "fake_audit"
    fake_audit.mkdir()
    for p in audit_dir.iterdir():
        (fake_audit / p.name).write_bytes(p.read_bytes())
    fp = json.loads((fake_audit / "boundary_proposal.json").read_text(encoding="utf-8"))
    fp["ready_for_3b_signoff"] = False
    fp["blocking_issues"] = []
    (fake_audit / "boundary_proposal.json").write_text(json.dumps(fp, indent=2), encoding="utf-8")
    fm = json.loads((fake_audit / "manifest.json").read_text(encoding="utf-8"))
    fm["ready_for_3b_signoff"] = False
    fm["blocking_issues_count"] = 0
    fm["outputs_sha256"]["boundary_proposal.json"] = _fsha(fake_audit / "boundary_proposal.json")
    (fake_audit / "manifest.json").write_text(json.dumps(fm, indent=2), encoding="utf-8")
    fapp = dict(base_approval)
    fapp["audit_3a_manifest_sha256"] = _fsha(fake_audit / "manifest.json")
    fapp["boundary_proposal_sha256"] = _fsha(fake_audit / "boundary_proposal.json")
    p_fapp = tmp_path / "fapp.json"
    p_fapp.write_text(json.dumps(fapp), encoding="utf-8")
    with pytest.raises(PermissionError, match="ready_for_3b_signoff=False"):
        BUILD3B.build_dev_copies(p_fapp, fake_audit, tmp_path / "c_fake_ready")

    
    copy_dir = tmp_path / "copy_3b"
    sample_dir = tmp_path / "sample_train_only"
    BUILD3B.build_dev_copies(approval_path, audit_dir, copy_dir, export_sample_dir=sample_dir, sample_rows=2)
    verify_res = VERIFY3B.verify_dev_copy(copy_dir, approval_path, audit_dir, expect_sample_dir=sample_dir)
    assert verify_res["verdict"] == "PASS"
    assert verify_res["byte_exact_reconstruction"] is True
    assert verify_res["locked_zone_bytes_in_copies"] == 0
    assert verify_res["sample_export_verified"]["files_verified"] == PARAM_013

    
    dsc_sample_header = (sample_dir / "DSC_sample_train_head.csv").read_text(encoding="utf-8").splitlines()[0]
    assert dsc_sample_header.startswith(",time,auxiliary,")
    assert "Unnamed:" not in dsc_sample_header

    def _rehash_copy(target_dir: Path, mutate_fn):
        m = json.loads((target_dir / "manifest.json").read_text(encoding="utf-8"))
        mutate_fn(target_dir, m)
        (target_dir / "manifest.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
        sha_lines = [f"{item['output_sha256']}  {item['output_file']}" for item in m["files"]]
        (target_dir / "SHA256SUMS").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    
    d_xcol = tmp_path / "t_extra_col"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_xcol)
    def _mut_xcol(td, m):
        p = td / m["files"][0]["output_file"]
        lines = p.read_text(encoding="utf-8").splitlines(True)
        lines[1] = lines[1].rstrip("\n") + ",EXTRA_SECRET\n"
        pay = "".join(lines).encode("utf-8")
        p.write_bytes(pay)
        m["files"][0]["output_sha256"] = sha256(pay).hexdigest()
    _rehash_copy(d_xcol, _mut_xcol)
    with pytest.raises(ValueError, match="MSG_274_MSG_048_MSG_275_MSG_251_MSG_277_MSG_103_MSG_428_MSG_010_MSG_146_"):
        VERIFY3B.verify_dev_copy(d_xcol, approval_path, audit_dir)

    
    d_nul = tmp_path / "t_nul_tail"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_nul)
    def _mut_nul(td, m):
        p = td / m["files"][0]["output_file"]
        pay = p.read_bytes() + b"\x00LOCKED_TAIL"
        p.write_bytes(pay)
        m["files"][0]["output_sha256"] = sha256(pay).hexdigest()
    _rehash_copy(d_nul, _mut_nul)
    with pytest.raises(ValueError, match="NUL"):
        VERIFY3B.verify_dev_copy(d_nul, approval_path, audit_dir)

    
    d_s_tamper = tmp_path / "t_sample_tamper"
    s_tamper = tmp_path / "s_tamper"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_s_tamper, export_sample_dir=s_tamper, sample_rows=2)
    sm = json.loads((s_tamper / "sample_manifest.json").read_text(encoding="utf-8"))
    sm["files"] = []
    (s_tamper / "sample_manifest.json").write_text(json.dumps(sm), encoding="utf-8")
    with pytest.raises(ValueError, match="sample_manifest.json MSG_071_MSG_421_MSG_407_MSG_004_"):
        VERIFY3B.verify_dev_copy(d_s_tamper, approval_path, audit_dir, expect_sample_dir=s_tamper)

    d_s_nested = tmp_path / "t_sample_nested"
    s_nested = tmp_path / "s_nested"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_s_nested, export_sample_dir=s_nested, sample_rows=2)
    (s_nested / "subdir").mkdir()
    (s_nested / "subdir/extra.txt").write_text("rogue", encoding="utf-8")
    with pytest.raises(ValueError, match="MSG_119_MSG_425_MSG_356_MSG_163_"):
        VERIFY3B.verify_dev_copy(d_s_nested, approval_path, audit_dir, expect_sample_dir=s_nested)

    d_no_sample = tmp_path / "t_no_sample"
    BUILD3B.build_dev_copies(approval_path, audit_dir, d_no_sample)
    with pytest.raises(ValueError, match="expect_sample_dir"):
        VERIFY3B.verify_dev_copy(d_no_sample, approval_path, audit_dir, expect_sample_dir=s_nested)


def test_header_bare_quote_rejected_even_when_stop_row_zero(tmp_path):
    """Helium P1-1 MSG_099_MSG_432_MSG_265_stop_row==0 MSG_132_MSG_034_MSG_035_MSG_150_MSG_151_MSG_141_MSG_142_MSG_184_MSG_185_MSG_110_MSG_148_MSG_021_MSG_043_BOM MSG_141_MSG_142_MSG_034_MSG_035_MSG_185_MSG_186_MSG_161_MSG_326_MSG_226_MSG_101_"""
    bad = tmp_path / "bad_header_quote.csv"
    bad.write_bytes(b'time,v"x,i\r\nKEY_E1,1,2\r\n')
    with pytest.raises(ValueError, match="CSV MSG_120_MSG_141_MSG_142_MSG_121_MSG_130_MSG_147_MSG_118_MSG_119_MSG_120_MSG_116_MSG_141_MSG_142_MSG_121_MSG_146_"):
        SCAN.scan_time_boundary(
            bad,
            exclusive_upper_h=PARAM_000,
            header_rows=1,
            time_unit="h",
            time_candidates=CFG.IEEE_COLUMN_ALIASES["time_h"],
        )

    good = tmp_path / "bom_quoted_header.csv"
    good.write_bytes(b'\xef\xbb\xbf"time",v,i\r\n0.0,3.3,70\r\n')
    scan = SCAN.scan_time_boundary(
        good,
        exclusive_upper_h=PARAM_000,
        header_rows=1,
        time_unit="h",
        time_candidates=CFG.IEEE_COLUMN_ALIASES["time_h"],
    )
    assert scan["columns"] == ["time", "v", "i"]
    assert scan["stop_row"] == 1
    prefix = SCAN.read_safe_prefix_bytes(good, scan["stop_byte"])
    cols, rows = SCAN.parse_csv_bytes_strict(prefix, delimiter=scan["delimiter"], header_rows=1)
    assert cols == ["time", "v", "i"]
    assert rows == [["0.0", "3.3", "70"]]


def test_decimal_scientific_exponent_gap_exact():
    """Helium P1-2 MSG_099_MSG_432_MSG_265_MSG_042_MSG_433_MSG_285_MSG_286_MSG_231_MSG_164_MSG_116_MSG_079_MSG_287_MSG_164_MSG_288_MSG_010_MSG_224_MSG_110_ Decimal MSG_289_MSG_085_MSG_290_MSG_291_MSG_101_"""
    from decimal import Decimal

    assert AUDIT3A._decimal_abs_diff_le(Decimal("1e-6"), Decimal("-1e-70"), Decimal("1e-6")) is False
    assert AUDIT3A._decimal_abs_diff_le(Decimal("1e-12"), Decimal("-1e-45"), Decimal("1e-12")) is False
    assert AUDIT3A._decimal_abs_diff_le(Decimal("1e-6"), Decimal("0"), Decimal("1e-6")) is True

    diff_info = AUDIT3A._compute_column_diff_exact(["1e-6"], ["-1e-70"], [("a.csv", 0)], ["0.0"])
    assert diff_info["max_abs_diff_le_1e6"] is False
    assert diff_info["mismatch_count"] == 1


def test_sample_dir_parent_overlap_and_bool_time_rejected(tmp_path):
    """Helium P2-3/P2-7 MSG_099_MSG_432_MSG_265_MSG_295_MSG_420_MSG_356_MSG_163_MSG_023_MSG_387_MSG_314_MSG_426_MSG_356_MSG_163_MSG_185_MSG_148_MSG_021_MSG_043_first_raw_time MSG_434_MSG_435_MSG_023_ False MSG_185_MSG_148_MSG_021_MSG_101_"""
    env = _make_synthetic_env(tmp_path / "env")
    audit_dir = tmp_path / "audit_3a"
    AUDIT3A.run_audit_3a(
        env["sources"],
        dsa2_lock_path=env["dsa2_lock"],
        dsc_identity_path=env["dsc_identity"],
        dsc_windows_path=env["dsc_windows"],
        output_dir=audit_dir,
        verify_002=True,
    )
    approval_path = tmp_path / "approval.json"
    _make_approval_from_3a(audit_dir, approval_path)

    parent_dir = tmp_path / "nested_parent"
    copy_dir = parent_dir / "copy_3b"
    with pytest.raises(ValueError, match="MSG_251_MSG_068_MSG_174_MSG_422_MSG_423_"):
        BUILD3B.build_dev_copies(approval_path, audit_dir, copy_dir, export_sample_dir=parent_dir, sample_rows=2)

    ok_copy = tmp_path / "ok_copy"
    BUILD3B.build_dev_copies(approval_path, audit_dir, ok_copy)
    m = json.loads((ok_copy / "manifest.json").read_text(encoding="utf-8"))
    target_item = next(item for item in m["files"] if item["first_raw_time"] == 0.0)
    target_item["first_raw_time"] = False
    (ok_copy / "manifest.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="first_raw_time/last_raw_time"):
        VERIFY3B.verify_dev_copy(ok_copy, approval_path, audit_dir)
