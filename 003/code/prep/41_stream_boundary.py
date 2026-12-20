











from __future__ import annotations

import csv
from hashlib import sha256
import io
import math
import os
from pathlib import Path
from typing import Any


TIME_ALIASES = (
    "time",
    "time_h",
    "time (h)",
    "time(h)",
    "t (h)",
    "t(h)",
    "elapsed time",
)


def _norm(text: str) -> str:
    return " ".join(str(text).lstrip("\ufeff").strip().lower().split())


def _reject_nul(data: bytes, *, context: str = "CSV") -> None:
    if b"\x00" in data:
        raise ValueError(f"{context} MSG_118_MSG_119_MSG_120_MSG_116_ NUL (0x00) MSG_121_MSG_122_")


def _read_byte(stream: Any) -> bytes:
    chunk = stream.read(1)
    if chunk == b"\x00":
        raise ValueError("CSV MSG_118_MSG_119_MSG_120_MSG_116_ NUL (0x00) MSG_121_MSG_122_")
    return chunk


def _read_up_to_col_unbuffered(
    stream: Any,
    delim_byte: int,
    target_col_idx: int,
) -> tuple[bytes, bytes, bool, int, bool]:
    """MSG_123_ buffering=0 MSG_024_MSG_124_MSG_015_MSG_125_MSG_126_MSG_121_MSG_122_MSG_127_MSG_128_MSG_129_ target_col_idx MSG_121_MSG_130_MSG_103_MSG_131_MSG_101_

    MSG_098_MSG_099_: (field_bytes, consumed_bytes, hit_eol, preceding_col_bytes_read, is_blank_line)
    """
    if target_col_idx < 0:
        raise ValueError(f"target_col_idx MSG_120_MSG_116_: {target_col_idx!r}")
    consumed = bytearray()
    preceding_bytes = 0
    cur_col = 0

    while True:
        first = _read_byte(stream)
        if not first:
            if cur_col == 0 and not consumed:
                return b"", b"", True, 0, True
            if cur_col == target_col_idx:
                return b"", bytes(consumed), True, preceding_bytes, False
            raise ValueError(f"MSG_132_MSG_133_MSG_045_MSG_134_MSG_135_: MSG_136_MSG_137_MSG_045_ {target_col_idx}, MSG_138_MSG_139_MSG_140_ {cur_col + 1} MSG_045_")

        b0 = first[0]
        if cur_col == 0 and not consumed and b0 in (PARAM_015, PARAM_016):
            consumed.append(b0)
            if b0 == PARAM_016:
                nxt = _read_byte(stream)
                if nxt == b"\n":
                    consumed.append(PARAM_015)
                elif nxt:
                    stream.seek(-1, os.SEEK_CUR)
            return b"", bytes(consumed), True, 0, True

        consumed.append(b0)
        field_buf = bytearray()
        hit_eol = False

        if b0 == PARAM_017:  
            closed = False
            while True:
                ch = _read_byte(stream)
                if not ch:
                    raise ValueError("CSV MSG_141_MSG_142_MSG_062_MSG_143_MSG_068_")
                consumed.append(ch[0])
                if ch[0] == PARAM_017:
                    nxt = _read_byte(stream)
                    if not nxt:
                        closed = True
                        hit_eol = True
                        break
                    if nxt[0] == PARAM_017:
                        consumed.append(PARAM_017)
                        field_buf.append(PARAM_017)
                        continue
                    consumed.append(nxt[0])
                    if nxt[0] == delim_byte:
                        closed = True
                        hit_eol = False
                        break
                    if nxt[0] == PARAM_015:
                        closed = True
                        hit_eol = True
                        break
                    if nxt[0] == PARAM_016:
                        lf = _read_byte(stream)
                        if lf == b"\n":
                            consumed.append(PARAM_015)
                        elif lf:
                            stream.seek(-1, os.SEEK_CUR)
                        closed = True
                        hit_eol = True
                        break
                    if nxt[0] in (PARAM_018, PARAM_019):
                        while True:
                            ws = _read_byte(stream)
                            if not ws:
                                closed = True
                                hit_eol = True
                                break
                            consumed.append(ws[0])
                            if ws[0] == delim_byte:
                                closed = True
                                hit_eol = False
                                break
                            if ws[0] == PARAM_015:
                                closed = True
                                hit_eol = True
                                break
                            if ws[0] == PARAM_016:
                                lf = _read_byte(stream)
                                if lf == b"\n":
                                    consumed.append(PARAM_015)
                                elif lf:
                                    stream.seek(-1, os.SEEK_CUR)
                                closed = True
                                hit_eol = True
                                break
                            if ws[0] not in (PARAM_018, PARAM_019):
                                raise ValueError("CSV MSG_141_MSG_142_MSG_121_MSG_130_MSG_144_MSG_145_MSG_123_MSG_120_MSG_116_MSG_121_MSG_146_")
                        break
                    raise ValueError("CSV MSG_141_MSG_142_MSG_121_MSG_130_MSG_144_MSG_145_MSG_123_MSG_120_MSG_116_MSG_121_MSG_146_")
                field_buf.append(ch[0])
            if not closed:
                raise ValueError("CSV MSG_141_MSG_142_MSG_062_MSG_143_MSG_068_")
        else:
            if b0 == delim_byte:
                hit_eol = False
            elif b0 == PARAM_015:
                hit_eol = True
            elif b0 == PARAM_016:
                lf = _read_byte(stream)
                if lf == b"\n":
                    consumed.append(PARAM_015)
                elif lf:
                    stream.seek(-1, os.SEEK_CUR)
                hit_eol = True
            else:
                field_buf.append(b0)
                while True:
                    ch = _read_byte(stream)
                    if not ch:
                        hit_eol = True
                        break
                    cb = ch[0]
                    consumed.append(cb)
                    if cb == delim_byte:
                        hit_eol = False
                        break
                    if cb == PARAM_015:
                        hit_eol = True
                        break
                    if cb == PARAM_016:
                        lf = _read_byte(stream)
                        if lf == b"\n":
                            consumed.append(PARAM_015)
                        elif lf:
                            stream.seek(-1, os.SEEK_CUR)
                        hit_eol = True
                        break
                    if cb == PARAM_017:
                        raise ValueError("CSV MSG_120_MSG_141_MSG_142_MSG_121_MSG_130_MSG_147_MSG_118_MSG_119_MSG_120_MSG_116_MSG_141_MSG_142_MSG_121_MSG_146_")
                    field_buf.append(cb)

        if cur_col == target_col_idx:
            return bytes(field_buf), bytes(consumed), hit_eol, preceding_bytes, False

        preceding_bytes = len(consumed)
        if hit_eol:
            raise ValueError(f"MSG_132_MSG_133_MSG_045_MSG_134_MSG_135_: MSG_136_MSG_137_MSG_045_ {target_col_idx}, MSG_138_MSG_139_MSG_140_ {cur_col + 1} MSG_045_")
        cur_col += 1


def _validate_no_bare_quotes_in_line(raw_line: bytes, delim_byte: int) -> None:
    """MSG_148_MSG_021_MSG_062_MSG_078_MSG_141_MSG_142_MSG_121_MSG_130_MSG_147_MSG_038_MSG_149_MSG_150_MSG_151_MSG_141_MSG_142_MSG_012_MSG_152_ 0,x"a,2MSG_013_MSG_014_MSG_071_ RFC4180 MSG_015_MSG_125_MSG_153_MSG_061_MSG_022_MSG_154_MSG_101_"""
    end = len(raw_line)
    if end and raw_line[end - 1] == PARAM_015:
        end -= 1
    if end and raw_line[end - 1] == PARAM_016:
        end -= 1
    pos = 0
    while pos <= end:
        if pos < end and raw_line[pos] == PARAM_017:
            pos += 1
            closed = False
            while pos < end:
                b = raw_line[pos]
                if b == PARAM_017:
                    if pos + 1 < end and raw_line[pos + 1] == PARAM_017:
                        pos += 2
                        continue
                    pos += 1
                    closed = True
                    break
                pos += 1
            if not closed:
                raise ValueError("CSV MSG_141_MSG_142_MSG_062_MSG_143_MSG_068_")
            while pos < end and raw_line[pos] != delim_byte:
                if raw_line[pos] not in (PARAM_018, PARAM_019):
                    raise ValueError("CSV MSG_141_MSG_142_MSG_121_MSG_130_MSG_144_MSG_145_MSG_123_MSG_120_MSG_116_MSG_121_MSG_146_")
                pos += 1
        else:
            while pos < end and raw_line[pos] != delim_byte:
                if raw_line[pos] == PARAM_017:
                    raise ValueError("CSV MSG_120_MSG_141_MSG_142_MSG_121_MSG_130_MSG_147_MSG_118_MSG_119_MSG_120_MSG_116_MSG_141_MSG_142_MSG_121_MSG_146_")
                pos += 1
        if pos >= end:
            break
        pos += 1


def _parse_single_strict_row(raw_line: bytes, delimiter: str) -> list[str]:
    _reject_nul(raw_line, context="CSV MSG_155_")
    _validate_no_bare_quotes_in_line(raw_line, ord(delimiter))
    text = raw_line.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    if len(rows) != 1:
        raise ValueError(f"CSV MSG_004_MSG_155_MSG_156_MSG_157_MSG_158_MSG_159_MSG_160_MSG_161_MSG_162_MSG_163_MSG_164_: {len(rows)}")
    return rows[0]


def _parse_finite_float(token: str, *, row_idx: int, byte_offset: int) -> float:
    try:
        value = float(token)
    except ValueError as exc:
        raise ValueError(f"MSG_132_MSG_133_MSG_165_MSG_075_MSG_116_MSG_156_MSG_157_: row={row_idx}, byte={byte_offset}, token={token!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"MSG_132_MSG_133_MSG_165_MSG_120_MSG_166_MSG_167_: row={row_idx}, byte={byte_offset}, token={token!r}")
    return value


def _detect_headers_from_stream(stream: Any, path: Path, header_rows: int = 1) -> dict[str, Any]:
    stream.seek(0, os.SEEK_END)
    file_size = int(stream.tell())
    stream.seek(0, os.SEEK_SET)
    raw_lines: list[bytes] = []
    for _ in range(header_rows):
        line = stream.readline()
        if not line:
            raise ValueError(f"MSG_104_MSG_105_MSG_034_MSG_035_MSG_155_MSG_164_MSG_010_MSG_168_ ({header_rows}): {path}")
        _reject_nul(line, context="CSV MSG_034_MSG_035_")
        raw_lines.append(line)
    header_end_byte = int(stream.tell())
    first_text = raw_lines[0].decode("utf-8-sig").rstrip("\r\n")
    candidates: list[tuple[str, int]] = []
    for sep in (",", ";"):
        try:
            cnt = len(next(csv.reader(io.StringIO(first_text, newline=""), delimiter=sep, strict=True)))
            candidates.append((sep, cnt))
        except csv.Error:
            continue
    if not candidates:
        raise ValueError(f"MSG_075_MSG_116_MSG_169_MSG_034_MSG_035_MSG_170_MSG_095_MSG_166_MSG_171_MSG_172_MSG_173_MSG_146_ (',' MSG_174_ ';'): {path}, header={first_text!r}")
    candidates.sort(key=lambda item: item[1], reverse=True)
    delimiter, col_count = candidates[0]
    if col_count < 2:
        raise ValueError(f"MSG_075_MSG_116_MSG_169_MSG_034_MSG_035_MSG_170_MSG_095_MSG_166_MSG_171_MSG_172_MSG_173_MSG_146_ (',' MSG_174_ ';'): {path}, header={first_text!r}")
    if len(candidates) > 1 and candidates[0][1] == candidates[1][1]:
        raise ValueError(f"MSG_172_MSG_173_MSG_146_MSG_145_MSG_123_MSG_175_MSG_061_: {path}, header={first_text!r}")
    delim_byte = ord(delimiter)
    for idx, raw_line in enumerate(raw_lines):
        check_line = raw_line[PARAM_013:] if idx == 0 and raw_line.startswith(b"\xef\xbb\xbf") else raw_line
        _validate_no_bare_quotes_in_line(check_line, delim_byte)
    header_texts = [line.decode("utf-8-sig").rstrip("\r\n") for line in raw_lines]
    
    columns = next(csv.reader(io.StringIO(header_texts[0], newline=""), delimiter=delimiter, strict=True))
    return {
        "delimiter": delimiter,
        "header_rows": header_rows,
        "header_lines": header_texts,
        "columns": columns,
        "header_end_byte": header_end_byte,
        "file_size": file_size,
    }


def detect_delimiter_and_headers(path: Path, header_rows: int = 1) -> dict[str, Any]:
    """MSG_176_MSG_075_MSG_177_MSG_178_MSG_114_MSG_094_MSG_140_MSG_127_MSG_128_MSG_179_ header_rows MSG_155_MSG_034_MSG_035_MSG_014_MSG_021_MSG_010_MSG_180_MSG_181_MSG_182_MSG_183_MSG_164_MSG_077_MSG_155_MSG_101_"""
    target = Path(path)
    if type(header_rows) is not int or header_rows < 1:
        raise ValueError(f"header_rows MSG_184_MSG_185_MSG_023_MSG_186_MSG_187_MSG_164_: {header_rows!r}")
    if not target.is_file():
        raise FileNotFoundError(f"MSG_188_MSG_104_MSG_105_MSG_010_MSG_145_MSG_123_: {target}")
    with target.open("rb", buffering=0) as stream:
        return _detect_headers_from_stream(stream, target, header_rows=header_rows)


def resolve_time_column(
    columns: list[str],
    explicit_candidates: tuple[str, ...] = TIME_ALIASES,
) -> tuple[int, str]:
    allowed = {_norm(item) for item in explicit_candidates}
    hits = [(idx, col) for idx, col in enumerate(columns) if _norm(col) in allowed]
    if len(hits) != 1:
        raise ValueError(f"MSG_132_MSG_133_MSG_045_MSG_106_MSG_107_MSG_174_MSG_145_MSG_123_MSG_175_MSG_061_: hits={hits}, columns={columns}")
    return hits[0]


def _scan_time_boundary_stream(
    stream: Any,
    target: Path,
    *,
    exclusive_upper_h: float | None,
    train_upper_exclusive_h: float | None = None,
    header_rows: int = 1,
    time_unit: str = "h",
    time_candidates: tuple[str, ...] = TIME_ALIASES,
) -> dict[str, Any]:
    header_info = _detect_headers_from_stream(stream, target, header_rows=header_rows)
    delimiter = header_info["delimiter"]
    delim_byte = ord(delimiter)
    columns = header_info["columns"]
    expected_col_count = len(columns)
    header_end_byte = header_info["header_end_byte"]
    file_size = header_info["file_size"]
    time_col_idx, time_col_name = resolve_time_column(columns, explicit_candidates=time_candidates)
    if exclusive_upper_h is not None and time_col_idx != 0:
        raise ValueError(
            f"MSG_145_MSG_123_MSG_189_MSG_048_MSG_190_MSG_135_MSG_132_MSG_137_MSG_191_MSG_132_MSG_133_MSG_045_MSG_184_MSG_185_MSG_053_MSG_192_MSG_193_ 0 MSG_045_MSG_176_MSG_194_MSG_195_MSG_074_MSG_196_MSG_197_MSG_198_MSG_121_MSG_122_MSG_127_MSG_128_: "
            f"time_col={time_col_name!r}, time_col_idx={time_col_idx}"
        )

    row_idx = 0
    stop_row = 0
    stop_byte = header_end_byte
    t0_raw: float | None = None
    first_dev_time_h: float | None = None
    last_dev_time_h: float | None = None
    first_excluded_time_h: float | None = None
    first_excluded_row_prefix_bytes_read = 0
    scanner_locked_sensor_bytes_read = 0
    all_rows_excluded = False
    all_rows_in_dev = True

    train_stop_row: int | None = None
    train_stop_byte: int | None = None
    val_start_row: int | None = None
    val_start_byte: int | None = None
    train_reentry_detected = False
    train_reentry_row: int | None = None
    entered_val = False

    prev_time_h: float | None = None
    adjacent_dup_count = 0
    global_dup_count = 0
    backward_dt_count = 0
    seen_times: set[float] = set()
    blank_lines_skipped = 0

    stream.seek(header_end_byte, os.SEEK_SET)
    while True:
        row_start_byte = int(stream.tell())
        if exclusive_upper_h is not None:
            field_bytes, consumed_prefix, hit_eol, preceding_bytes, is_blank = _read_up_to_col_unbuffered(
                stream, delim_byte, time_col_idx
            )
            if not consumed_prefix and hit_eol:
                stop_row = row_idx
                stop_byte = row_start_byte
                break
            if is_blank:
                blank_lines_skipped += 1
                continue
            token = field_bytes.decode("utf-8-sig").strip()
            raw_t = _parse_finite_float(token, row_idx=row_idx, byte_offset=row_start_byte)
            if t0_raw is None:
                t0_raw = raw_t
            t_h = raw_t if time_unit == "h" else (raw_t - t0_raw) / PARAM_020

            if t_h >= exclusive_upper_h:
                stop_row = row_idx
                stop_byte = row_start_byte
                first_excluded_time_h = float(t_h)
                first_excluded_row_prefix_bytes_read = len(consumed_prefix)
                scanner_locked_sensor_bytes_read = int(preceding_bytes)
                all_rows_excluded = row_idx == 0
                all_rows_in_dev = False
                
                break

            tail = b"" if hit_eol else stream.readline()
            full_dev_line = consumed_prefix + tail
            parsed = _parse_single_strict_row(full_dev_line, delimiter)
            if len(parsed) != expected_col_count:
                raise ValueError(
                    f"MSG_199_MSG_200_MSG_155_MSG_045_MSG_164_MSG_071_MSG_034_MSG_035_MSG_010_MSG_146_: row={row_idx}, byte={row_start_byte}, "
                    f"actual={len(parsed)}, expected={expected_col_count} ({target})"
                )
        else:
            raw_line = stream.readline()
            if not raw_line:
                stop_row = row_idx
                stop_byte = row_start_byte
                break
            if not raw_line.strip():
                blank_lines_skipped += 1
                continue
            parsed = _parse_single_strict_row(raw_line, delimiter)
            if len(parsed) != expected_col_count:
                raise ValueError(
                    f"MSG_199_MSG_200_MSG_155_MSG_045_MSG_164_MSG_071_MSG_034_MSG_035_MSG_010_MSG_146_: row={row_idx}, byte={row_start_byte}, "
                    f"actual={len(parsed)}, expected={expected_col_count} ({target})"
                )
            token = parsed[time_col_idx].strip()
            raw_t = _parse_finite_float(token, row_idx=row_idx, byte_offset=row_start_byte)
            if t0_raw is None:
                t0_raw = raw_t
            t_h = raw_t if time_unit == "h" else (raw_t - t0_raw) / PARAM_020

        if t_h in seen_times:
            global_dup_count += 1
        else:
            seen_times.add(t_h)
        if prev_time_h is not None:
            dt = t_h - prev_time_h
            if dt == 0.0:
                adjacent_dup_count += 1
            elif dt < 0.0:
                backward_dt_count += 1
        prev_time_h = t_h

        if first_dev_time_h is None:
            first_dev_time_h = float(t_h)
        last_dev_time_h = float(t_h)

        if train_upper_exclusive_h is not None:
            if t_h >= train_upper_exclusive_h:
                if not entered_val:
                    entered_val = True
                    train_stop_row = row_idx
                    train_stop_byte = row_start_byte
                    val_start_row = row_idx
                    val_start_byte = row_start_byte
            elif entered_val and not train_reentry_detected:
                train_reentry_detected = True
                train_reentry_row = row_idx

        row_idx += 1

    if row_idx == 0 and first_excluded_time_h is None:
        all_rows_excluded = True
        all_rows_in_dev = False

    if train_upper_exclusive_h is not None and not entered_val:
        train_stop_row = stop_row
        train_stop_byte = stop_byte

    if stop_row > 0 and last_dev_time_h is not None and exclusive_upper_h is not None:
        if last_dev_time_h >= exclusive_upper_h:
            raise ValueError(
                f"MSG_147_MSG_201_MSG_190_MSG_135_MSG_202_MSG_203_: last_dev_time_h={last_dev_time_h} >= exclusive_upper_h={exclusive_upper_h}"
            )

    return {
        "path": str(target),
        "file_size": file_size,
        "delimiter": delimiter,
        "header_rows": header_rows,
        "header_lines": header_info["header_lines"],
        "columns": columns,
        "header_end_byte": header_end_byte,
        "time_col_idx": time_col_idx,
        "time_col_name": time_col_name,
        "time_unit": time_unit,
        "t0_raw": float(t0_raw) if t0_raw is not None else None,
        "exclusive_upper_h": float(exclusive_upper_h) if exclusive_upper_h is not None else None,
        "train_upper_exclusive_h": (
            float(train_upper_exclusive_h) if train_upper_exclusive_h is not None else None
        ),
        "start_row": 0,
        "stop_row": int(stop_row),
        "stop_byte": int(stop_byte),
        "dev_bytes": int(stop_byte),
        "excluded_bytes": int(file_size - stop_byte),
        "first_dev_time_h": first_dev_time_h,
        "last_dev_time_h": last_dev_time_h,
        "first_excluded_time_h": first_excluded_time_h,
        "first_excluded_row_prefix_bytes_read": int(first_excluded_row_prefix_bytes_read),
        "scanner_locked_sensor_bytes_read": int(scanner_locked_sensor_bytes_read),
        "all_rows_excluded": bool(all_rows_excluded),
        "all_rows_in_dev": bool(all_rows_in_dev),
        "train_stop_row": int(train_stop_row) if train_stop_row is not None else None,
        "train_stop_byte": int(train_stop_byte) if train_stop_byte is not None else None,
        "val_start_row": int(val_start_row) if val_start_row is not None else None,
        "val_start_byte": int(val_start_byte) if val_start_byte is not None else None,
        "val_stop_row": int(stop_row) if (train_upper_exclusive_h is not None and val_start_row is not None) else None,
        "val_stop_byte": int(stop_byte) if (train_upper_exclusive_h is not None and val_start_row is not None) else None,
        "train_reentry_detected": bool(train_reentry_detected),
        "train_reentry_row": int(train_reentry_row) if train_reentry_row is not None else None,
        "blank_lines_skipped_in_dev": int(blank_lines_skipped),
        "duplicate_dt_count_in_dev": int(adjacent_dup_count),
        "global_duplicate_time_count_in_dev": int(global_dup_count),
        "backward_dt_count_in_dev": int(backward_dt_count),
        "locked_zone_sensor_columns_parsed": 0,
        "locked_zone_sensor_rows_read": 0,
    }


def scan_time_boundary(
    path: Path,
    *,
    exclusive_upper_h: float | None,
    train_upper_exclusive_h: float | None = None,
    header_rows: int = 1,
    time_unit: str = "h",
    time_candidates: tuple[str, ...] = TIME_ALIASES,
    stream: Any | None = None,
) -> dict[str, Any]:
    """MSG_204_MSG_205_MSG_132_MSG_133_MSG_190_MSG_135_MSG_043_MSG_206_MSG_207_MSG_196_MSG_085_MSG_208_MSG_209_MSG_199_MSG_210_ buffering=0 MSG_024_MSG_014_MSG_011_MSG_064_MSG_208_MSG_209_MSG_199_MSG_211_MSG_212_MSG_147_MSG_213_MSG_214_MSG_215_MSG_216_MSG_014_MSG_217_MSG_218_MSG_219_MSG_220_ open() MSG_221_MSG_039_MSG_101_"""
    if time_unit not in ("h", "s"):
        raise ValueError(f"MSG_010_MSG_222_MSG_223_MSG_210_MSG_132_MSG_133_MSG_004_MSG_053_: {time_unit!r}")
    if exclusive_upper_h is not None and (
        isinstance(exclusive_upper_h, bool) or not math.isfinite(exclusive_upper_h)
    ):
        raise ValueError(f"exclusive_upper_h MSG_120_MSG_116_: {exclusive_upper_h!r}")
    if train_upper_exclusive_h is not None:
        if isinstance(train_upper_exclusive_h, bool) or not math.isfinite(train_upper_exclusive_h):
            raise ValueError(f"train_upper_exclusive_h MSG_120_MSG_116_: {train_upper_exclusive_h!r}")
        if exclusive_upper_h is not None and train_upper_exclusive_h > exclusive_upper_h:
            raise ValueError("train_upper_exclusive_h MSG_010_MSG_224_MSG_079_MSG_192_ exclusive_upper_h")

    target = Path(path)
    if stream is not None:
        return _scan_time_boundary_stream(
            stream,
            target,
            exclusive_upper_h=exclusive_upper_h,
            train_upper_exclusive_h=train_upper_exclusive_h,
            header_rows=header_rows,
            time_unit=time_unit,
            time_candidates=time_candidates,
        )
    with target.open("rb", buffering=0) as fh:
        return _scan_time_boundary_stream(
            fh,
            target,
            exclusive_upper_h=exclusive_upper_h,
            train_upper_exclusive_h=train_upper_exclusive_h,
            header_rows=header_rows,
            time_unit=time_unit,
            time_candidates=time_candidates,
        )


def _read_prefix_from_stream(stream: Any, stop_byte: int, path: Path) -> bytes:
    if type(stop_byte) is not int or stop_byte < 0:
        raise ValueError(f"stop_byte MSG_120_MSG_116_: {stop_byte!r}")
    stream.seek(0, os.SEEK_END)
    file_size = int(stream.tell())
    if stop_byte > file_size:
        raise ValueError(f"stop_byte MSG_225_MSG_226_MSG_104_MSG_105_MSG_079_MSG_227_: {stop_byte} > {file_size} ({path})")
    stream.seek(0, os.SEEK_SET)
    remaining = stop_byte
    chunks: list[bytes] = []
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    data = b"".join(chunks)
    if len(data) != stop_byte:
        raise IOError(f"MSG_127_MSG_128_MSG_121_MSG_122_MSG_164_MSG_010_MSG_146_: expected={stop_byte}, actual={len(data)}")
    return data


def read_safe_prefix_bytes(path: Path, stop_byte: int, *, stream: Any | None = None) -> bytes:
    """MSG_015_MSG_125_MSG_228_MSG_127_MSG_128_ [0, stop_byte) MSG_121_MSG_122_MSG_229_MSG_230_MSG_043_MSG_222_MSG_223_MSG_196_MSG_085_MSG_208_MSG_209_MSG_199_MSG_211_MSG_212_MSG_014_MSG_011_MSG_064_MSG_208_MSG_209_MSG_199_MSG_211_MSG_212_MSG_147_MSG_213_MSG_214_MSG_215_MSG_216_MSG_014_MSG_217_MSG_218_MSG_219_MSG_220_ open() MSG_221_MSG_039_MSG_101_"""
    target = Path(path)
    if stream is not None:
        return _read_prefix_from_stream(stream, stop_byte, target)
    with target.open("rb", buffering=0) as fh:
        return _read_prefix_from_stream(fh, stop_byte, target)


def hash_stream_opaque(stream: Any) -> tuple[str, int]:
    """MSG_123_MSG_011_MSG_064_MSG_209_MSG_199_MSG_211_MSG_212_MSG_124_MSG_231_MSG_020_MSG_010_MSG_232_MSG_233_MSG_219_MSG_234_MSG_235_ SHA-256MSG_012_MSG_021_MSG_010_MSG_156_MSG_113_/MSG_156_MSG_157_MSG_147_MSG_236_MSG_013_MSG_101_"""
    stream.seek(0, os.SEEK_SET)
    digest = sha256()
    total = 0
    while True:
        chunk = stream.read(1 << PARAM_009)
        if not chunk:
            break
        digest.update(chunk)
        total += len(chunk)
    return digest.hexdigest(), total


def open_and_hash_once(
    path: Path,
    *,
    stop_byte: int | None = None,
    verify_excluded_upper_h: float | None = None,
    delimiter: str | None = None,
    time_col_idx: int | None = None,
    time_unit: str = "h",
    t0_raw: float = 0.0,
) -> tuple[str, bytes | None, int, float | None]:
    """MSG_004_MSG_211_MSG_212_MSG_213_MSG_214_MSG_237_MSG_238_ SHA-256 MSG_239_MSG_240_MSG_241_MSG_242_MSG_243_MSG_206_MSG_207_ [0, stop_byte) MSG_179_MSG_244_MSG_127_MSG_128_MSG_059_MSG_245_MSG_246_MSG_218_MSG_132_MSG_247_MSG_215_MSG_248_MSG_101_

    MSG_217_MSG_218_MSG_234_MSG_249_MSG_147_MSG_092_MSG_250_MSG_058_MSG_251_MSG_215_MSG_209_MSG_199_MSG_012_MSG_010_MSG_252_MSG_091_MSG_253_MSG_254_MSG_255_MSG_201_MSG_069_MSG_200_MSG_256_MSG_053_MSG_257_MSG_258_MSG_013_MSG_101_
    """
    target = Path(path)
    first_excluded_time_h: float | None = None
    with target.open("rb", buffering=0) as stream:
        stream.seek(0, os.SEEK_END)
        file_size = int(stream.tell())
        prefix_bytes: bytes | None = None
        if stop_byte is not None:
            if type(stop_byte) is not int or not 0 <= stop_byte <= file_size:
                raise ValueError(f"stop_byte MSG_134_MSG_135_: {stop_byte} vs file_size={file_size} ({target})")
            stream.seek(0, os.SEEK_SET)
            digest = sha256()
            remaining = stop_byte
            chunks: list[bytes] = []
            while remaining > 0:
                chunk = stream.read(remaining)
                if not chunk:
                    break
                chunks.append(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
            prefix_bytes = b"".join(chunks)
            if len(prefix_bytes) != stop_byte:
                raise IOError(f"MSG_127_MSG_128_MSG_179_MSG_244_MSG_121_MSG_122_MSG_164_MSG_010_MSG_146_: expected={stop_byte}, actual={len(prefix_bytes)}")
            if verify_excluded_upper_h is not None and stop_byte < file_size:
                if isinstance(verify_excluded_upper_h, bool) or not math.isfinite(verify_excluded_upper_h):
                    raise ValueError(f"verify_excluded_upper_h MSG_120_MSG_116_: {verify_excluded_upper_h!r}")
                if time_unit not in ("h", "s"):
                    raise ValueError(f"MSG_010_MSG_222_MSG_223_MSG_210_MSG_132_MSG_133_MSG_004_MSG_053_: {time_unit!r}")
                if delimiter is None or time_col_idx != 0:
                    raise ValueError(
                        f"MSG_245_MSG_246_MSG_218_MSG_132_MSG_247_MSG_215_MSG_248_MSG_137_MSG_191_ delimiter MSG_166_MSG_171_MSG_070_ time_col_idx == 0: "
                        f"delimiter={delimiter!r}, time_col_idx={time_col_idx!r}"
                    )
                delim_byte = ord(delimiter)
                while True:
                    line_pos = int(stream.tell())
                    field_bytes, consumed_prefix, hit_eol, _, is_blank = _read_up_to_col_unbuffered(
                        stream, delim_byte, 0
                    )
                    if consumed_prefix:
                        digest.update(consumed_prefix)
                    if not consumed_prefix and hit_eol:
                        break
                    if is_blank:
                        continue
                    token = field_bytes.decode("utf-8-sig").strip()
                    raw_t = _parse_finite_float(token, row_idx=-1, byte_offset=line_pos)
                    t_h = raw_t if time_unit == "h" else (raw_t - t0_raw) / PARAM_020
                    if t_h < verify_excluded_upper_h:
                        raise ValueError(
                            f"MSG_259_MSG_260_MSG_053_MSG_054_MSG_261_MSG_262_: stop_byte={stop_byte} MSG_263_MSG_132_MSG_133_ {t_h} < MSG_246_MSG_264_MSG_124_MSG_167_ {verify_excluded_upper_h} ({target})"
                        )
                    first_excluded_time_h = float(t_h)
                    break
            while True:
                tail = stream.read(1 << PARAM_009)
                if not tail:
                    break
                digest.update(tail)
            return digest.hexdigest(), prefix_bytes, file_size, first_excluded_time_h
        digest_hex, total = hash_stream_opaque(stream)
        return digest_hex, None, total, None


def parse_csv_bytes_strict(
    prefix_bytes: bytes,
    *,
    delimiter: str,
    header_rows: int,
    expected_columns: list[str] | None = None,
) -> tuple[list[str], list[list[str]]]:
    """MSG_015_MSG_125_ CSV MSG_156_MSG_157_MSG_265_MSG_148_MSG_266_ NUL MSG_121_MSG_122_MSG_243_MSG_150_MSG_151_MSG_141_MSG_142_MSG_012_MSG_152_ 0,x"a,2MSG_013_MSG_071_MSG_045_MSG_164_MSG_010_MSG_267_MSG_268_MSG_014_MSG_194_MSG_269_MSG_256_MSG_159_MSG_034_MSG_035_MSG_012_MSG_119_MSG_270_MSG_271_ '' MSG_071_MSG_255_MSG_230_MSG_270_MSG_272_MSG_013_MSG_101_"""
    _reject_nul(prefix_bytes, context="CSV MSG_179_MSG_244_")
    delim_byte = ord(delimiter)
    for idx, raw_line in enumerate(prefix_bytes.splitlines()):
        check_line = raw_line[PARAM_013:] if idx == 0 and raw_line.startswith(b"\xef\xbb\xbf") else raw_line
        if check_line.strip():
            _validate_no_bare_quotes_in_line(check_line, delim_byte)
    text = prefix_bytes.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    header_lines: list[list[str]] = []
    for _ in range(header_rows):
        try:
            header_lines.append(next(reader))
        except StopIteration as exc:
            raise ValueError(f"CSV MSG_034_MSG_035_MSG_155_MSG_164_MSG_010_MSG_168_: expected={header_rows}") from exc
    columns = list(header_lines[0])
    if expected_columns is not None and columns != list(expected_columns):
        raise ValueError(f"CSV MSG_045_MSG_046_MSG_010_MSG_064_MSG_273_: actual={columns} vs expected={expected_columns}")
    col_count = len(columns)
    rows: list[list[str]] = []
    for idx, row in enumerate(reader):
        if not row:
            continue
        if len(row) != col_count:
            raise ValueError(f"CSV MSG_193_ {idx} MSG_164_MSG_077_MSG_155_MSG_045_MSG_164_MSG_010_MSG_146_: actual={len(row)}, expected={col_count}")
        rows.append(row)
    return columns, rows


def encode_csv_bytes(columns: list[str], rows: list[list[str]]) -> bytes:
    """MSG_274_MSG_048_MSG_275_ CSV MSG_121_MSG_122_MSG_276_MSG_113_MSG_198_MSG_012_3B MSG_277_MSG_278_MSG_071_ 44 MSG_121_MSG_122_MSG_009_MSG_279_MSG_195_MSG_280_MSG_216_MSG_013_MSG_101_"""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=",", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(columns)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def verify_boundary_first_excluded_time(
    path: Path,
    stop_byte: int,
    *,
    exclusive_upper_h: float,
    delimiter: str,
    time_col_idx: int,
    time_unit: str = "h",
    t0_raw: float = 0.0,
) -> float | None:
    """MSG_123_ buffering=0 MSG_024_MSG_124_MSG_048_MSG_053_ stop_byteMSG_014_MSG_015_MSG_125_MSG_126_MSG_121_MSG_122_MSG_140_MSG_127_MSG_128_MSG_129_ time_col_idx MSG_281_MSG_195_ >= MSG_124_MSG_167_MSG_101_"""
    target = Path(path)
    if isinstance(exclusive_upper_h, bool) or not math.isfinite(exclusive_upper_h):
        raise ValueError(f"exclusive_upper_h MSG_120_MSG_116_: {exclusive_upper_h!r}")
    if time_unit not in ("h", "s"):
        raise ValueError(f"MSG_010_MSG_222_MSG_223_MSG_210_MSG_132_MSG_133_MSG_004_MSG_053_: {time_unit!r}")
    file_size = int(os.path.getsize(target))
    if type(stop_byte) is not int or not 0 <= stop_byte <= file_size:
        raise ValueError(f"stop_byte MSG_134_MSG_135_: {stop_byte} vs file_size={file_size}")
    if stop_byte == file_size:
        return None
    if time_col_idx != 0:
        raise ValueError(f"MSG_245_MSG_246_MSG_218_MSG_132_MSG_247_MSG_215_MSG_248_MSG_137_MSG_191_ time_col_idx == 0: MSG_138_MSG_139_ {time_col_idx!r}")
    delim_byte = ord(delimiter)
    with target.open("rb", buffering=0) as stream:
        stream.seek(stop_byte, os.SEEK_SET)
        while True:
            line_pos = int(stream.tell())
            field_bytes, consumed_prefix, hit_eol, _, is_blank = _read_up_to_col_unbuffered(
                stream, delim_byte, 0
            )
            if not consumed_prefix and hit_eol:
                return None
            if is_blank:
                continue
            token = field_bytes.decode("utf-8-sig").strip()
            raw_t = _parse_finite_float(token, row_idx=-1, byte_offset=line_pos)
            t_h = raw_t if time_unit == "h" else (raw_t - t0_raw) / PARAM_020
            if t_h < exclusive_upper_h:
                raise ValueError(
                    f"MSG_259_MSG_260_MSG_053_MSG_054_MSG_261_MSG_262_: stop_byte={stop_byte} MSG_263_MSG_132_MSG_133_ {t_h} < MSG_246_MSG_264_MSG_124_MSG_167_ {exclusive_upper_h} ({target})"
                )
            return float(t_h)
