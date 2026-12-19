from hashlib import sha256
from pathlib import Path
from runpy import run_path

import pytest

modules = run_path(str(Path(__file__).parents[1]/"00_main.py"))["load_modules"]()


def test_manifest_exact():
    verify = modules["source_manifest"].verify
    expected = {"part": sha256(b"sample").hexdigest()}
    assert verify({"part": b"sample"}, expected) == 1
    for invalid in ({}, {"part": b"wrong"}, {"part": b"sample", "extra": b"x"}):
        with pytest.raises(ValueError):
            verify(invalid, expected)


def test_real_input_denied_before_adapter():
    with pytest.raises(PermissionError):
        modules["source_reader"].read(modules, "real", {}, {}, "DSA", "train", 1, [], 0, 2, 1)
