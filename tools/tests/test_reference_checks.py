"""Exclusion checks of the training-side scripts (synthetic ids only)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

pytest.importorskip("pandas")
pytest.importorskip("scipy")
from tools.reference.validate_protein import exclusion_check  # noqa: E402


def test_protein_exclusion_check_matches_across_spellings():
    ids = ["101_D0", "102_D0", "7_D3"]
    assert exclusion_check(ids, ["Sample_5", "KT00001"])["exact"] == 0
    assert exclusion_check(ids, ["101_D0"])["exact"] == 1
    assert exclusion_check(ids, ["101"])["exact"] == 1, "the day suffix is removed before comparing"
    assert exclusion_check(ids, ["101-d0"])["normalised"] == 1, "case and punctuation do not hide a match"


def test_protein_exclusion_check_reports_shapes_not_ids():
    out = exclusion_check(["101_D0"], ["Sample_5", "KT00001", "1234567890"])
    assert out["shared_shapes"] == [] and "cannot show" in out["note"]
    assert "Sample_5" not in str(out) and "KT00001" not in str(out)
    assert exclusion_check(["Sample_9"], ["Sample_5"])["shared_shapes"] == ["a_9"]
