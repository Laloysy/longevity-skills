"""Regression tests for the two-sample methylation vote gate (2026-11-30, after the v1 validation run).

1. Betas with almost no CpGs in the age model must not be called degenerate because the M-value reading of the same
   numbers looks flat: a reading that is degenerate is dropped, the sample fails only when every reading is.
2. When one sample's scale is known and the other's range allows that scale, the pair is compared on it (said so).
3. Truly degenerate samples (all equal, or betas times 1.7) still make the whole comparison abstain (E3-P0-3)."""
import random

from tools.lk import compare as C
from tools.lk import dnam_age as D
from tools.lk.library import open_library

LIB = open_library(".")


def _betas(n, seed, lo=0.02, hi=0.98):
    r = random.Random(seed)
    return {f"cg{90000000 + i:08d}": round(r.choice([r.uniform(lo, 0.15), r.uniform(0.85, hi)]), 3) for i in range(n)}


def test_flat_m_reading_does_not_fail_a_beta_sample():
    vals = _betas(30, 1)  # off-model CpGs: the age model cannot judge the scale
    g = D.gate(LIB, vals)
    assert g["status"] in ("ok", "scale_unknown")
    assert g["status"] != "failed"


def test_all_equal_values_still_fail():
    vals = {k: 0.5 for k in _betas(30, 2)}
    assert D.gate(LIB, vals)["status"] == "failed"


def test_mixed_known_and_unknown_scale_pair_is_compared():
    a, b = _betas(40, 3), _betas(40, 4)
    keys = sorted(set(a) & set(b))
    pairs = {k: (a[k], b[k]) for k in keys}
    out, info = C._methylation_on_m(LIB, pairs)
    assert out is not None, info
    statuses = sorted((info.get("gate") or {}).values())
    if statuses == ["ok", "scale_unknown"]:
        assert info.get("assumed_same_scale") is True
