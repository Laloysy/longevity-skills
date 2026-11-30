"""dnam_age: methylation age posterior from any set of CpGs (synthetic models and the shipped reference file)."""

import gzip
import json
import math
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, compare, dnam_age  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402

LIB = Library(ROOT)
KNOTS = [1, 4, 10, 20, 35, 50, 65, 80]


class FakeLib:
    def __init__(self, root):
        self.root = root

    def stamp(self):
        return {}


def _synthetic(tmp_path, n=300, seed=1, fusion=None, slope_size=1.0):
    """A model whose CpGs rise or fall linearly in transformed age, with a fixed scale."""
    rnd = random.Random(seed)
    (tmp_path / "data" / "reference").mkdir(parents=True)
    rows = []
    for i in range(n):
        slope = slope_size * rnd.choice([-1, 1]) * rnd.uniform(0.5, 1.5)
        # one shared factor (loading 0.5) on top of the age curve
        rows.append((f"cg{i:08d}", [rnd.uniform(-2, 2), slope] + [0.0] * len(KNOTS), [0.3, 0.75, 0.5, 0.0]))
    with gzip.open(tmp_path / "data/reference/p.csv.gz", "wt") as fh:
        fh.write("cpg," + ",".join(f"b{i}" for i in range(len(KNOTS) + 2)) + ",sd,psi,l0,l1,info\n")
        for c, b, s in rows:
            fh.write(c + "," + ",".join(map(str, b + s)) + ",1\n")
    meta = {"knots": KNOTS, "factors": 2, "clip_sd": 4.0, "sd_floor": 0.05, "min_cpgs": 5, "prior_soft_years": 3.0,
            "uninformative_ratio": 0.9, "misfit_warn": 2.5, "temperature": {"table": [[5, 1.0], [1000, 4.0]]},
            "parameters": {"file": "data/reference/p.csv.gz"}, "fusion": fusion or {"use": False},
            "model_card": {"external_validation": {"series": "synthetic"}}}
    (tmp_path / "data/reference/dnam_partial_age_blood.json").write_text(json.dumps(meta))
    dnam_age._CACHE.clear()
    return FakeLib(tmp_path), rows


def _profile(rows, age, scale="beta", k=None):
    out = {}
    for c, b, _s in rows[:k]:
        m = sum(x * y for x, y in zip(b, dnam_age.basis(age, KNOTS)))
        beta = 2 ** m / (1 + 2 ** m)
        out[c] = {"beta": beta, "percent": 100 * beta, "m": m}[scale]
    return out


def test_profile_from_the_curves_recovers_its_age(tmp_path):
    lib, rows = _synthetic(tmp_path)
    for age in (0, 8, 35, 72):
        out = dnam_age.estimate(lib, _profile(rows, age))
        assert out["status"] == "ok" and abs(out["outputs"]["age_estimate"] - age) <= 2, (age, out["outputs"])
        lo, hi = out["outputs"]["interval_90"]
        assert lo <= age <= hi and out["outputs"]["informative"] is True
        assert out["tier"] == "library_reference" and out["model_card"]["tier"] == "library_reference"


def test_percent_and_m_values_are_converted_and_recognised(tmp_path):
    lib, rows = _synthetic(tmp_path)
    ref = dnam_age.estimate(lib, _profile(rows, 50))["outputs"]["age_estimate"]
    pct = dnam_age.estimate(lib, _profile(rows, 50, "percent"))
    assert pct["input"]["scale"]["judged"] == "percent" and pct["outputs"]["age_estimate"] == ref
    mv = dnam_age.estimate(lib, _profile(rows, 50, "m"))
    assert mv["input"]["scale"]["judged"] == "m_value" and mv["outputs"]["age_estimate"] == ref
    bad = dnam_age.estimate(lib, {c: 1000 + i for i, (c, _b, _s) in enumerate(rows[:20])})
    assert bad["status"] == "abstained" and "量纲" in bad["message_zh"]


def test_prior_interval_narrows_and_uninformative_is_flagged(tmp_path):
    lib, rows = _synthetic(tmp_path)
    some = _profile(rows, 30, k=12)
    flat = dnam_age.estimate(lib, some)
    with_prior = dnam_age.estimate(lib, some, prior="20-45")
    o = with_prior["outputs"]  # R3 L3-P1-1: the main result never includes the prior; the prior result is with_prior
    assert o["age_estimate"] == flat["outputs"]["age_estimate"] and o["prior"]["requested"] == [20.0, 45.0]
    wp = o["with_prior"]
    assert 20 <= wp["age_estimate"] <= 45
    assert wp["interval_90"][1] - wp["interval_90"][0] <= flat["outputs"]["interval_90"][1] - flat["outputs"]["interval_90"][0]
    with pytest.raises(LKError):
        dnam_age.parse_prior("young")
    assert dnam_age.parse_prior("60+") == (60.0, 110.0) and dnam_age.parse_prior("<1") == (0.0, 1.0)


def test_cpgs_without_age_signal_are_uninformative(tmp_path):
    lib, rows = _synthetic(tmp_path, slope_size=0.001)
    out = dnam_age.estimate(lib, _profile(rows, 40, k=12))
    assert out["status"] == "ok" and out["outputs"]["informative"] is False and out["outputs"]["uninformative"] is True
    assert any("uninformative" in c for c in out["caveats_zh"])
    assert not any("uncertain" in c.lower() for c in out["caveats_zh"])


def test_too_few_matched_cpgs_is_refused(tmp_path):
    lib, rows = _synthetic(tmp_path)
    out = dnam_age.estimate(lib, {"cg99999999": 0.4, rows[0][0]: 0.5})
    assert out["status"] == "input_problem" and out["input"]["cpgs_matched"] == 1


def test_any_layout_is_read():
    p = dnam_age.parse_values
    assert p("cg00000029: 0.45; cg00000108 = 0.91\ncg00000109 (chr3:171916037, TSPAN7) beta 0.33") == \
        {"cg00000029": 0.45, "cg00000108": 0.91, "cg00000109": 0.33}
    assert p("0.45 cg00000029\n0.91 cg00000108\n0.33 cg00000109") == {"cg00000029": 0.45, "cg00000108": 0.91, "cg00000109": 0.33}
    assert p("cg00000029\tcg00000108\tcg00000109\n0.45\t0.91\t0.33") == {"cg00000029": 0.45, "cg00000108": 0.91, "cg00000109": 0.33}
    assert p('{"cg00000029": 0.45, "cg00000108_TC21": 0.91}') == {"cg00000029": 0.45, "cg00000108": 0.91}
    assert p("cg00000029,16,53468112,0.45\ncg00000108,3,37459206,0.91") == {"cg00000029": 0.45, "cg00000108": 0.91}
    assert p("CpG\tbeta\ncg00000029\t1\ncg00000108\t0") == {"cg00000029": 1.0, "cg00000108": 0.0}
    assert p("cg00000029 45% ; cg00000108 91%") == {"cg00000029": 45.0, "cg00000108": 91.0}


def test_pair_probability_and_fusion(tmp_path):
    lib, rows = _synthetic(tmp_path, fusion={"use": True, "w_vote": 1.0, "w_posterior": 1.0})
    got = dnam_age.compare_pair(lib, _profile(rows, 70), _profile(rows, 30), vote_share=0.8)
    assert got["status"] == "ok" and got["p_A_older_posterior"] > 0.95 and got["p_A_older_fused"] > 0.95
    rev = dnam_age.compare_pair(lib, _profile(rows, 30), _profile(rows, 70), vote_share=0.2)
    assert rev["p_A_older_posterior"] < 0.05
    pa = [0.0] * 111
    pa[40] = 1.0
    assert dnam_age.p_older(pa, pa) == pytest.approx(0.5)


def test_file_and_saved_prompt_inputs(tmp_path, monkeypatch):
    lib, rows = _synthetic(tmp_path)
    f = tmp_path / "cpgs.txt"
    f.write_text("\n".join(f"{c}\t{v:.4f}" for c, v in _profile(rows, 60).items()))
    out = dnam_age.estimate_from_payload(lib, {"file": str(f), "prior_age": "40-80", "bands": "18-40,40-65,65+"})
    assert out["status"] == "ok" and set(out["outputs"]["band_probability"]) == {"18-40", "40-65", "65+"}
    from tools.lk import store
    monkeypatch.setenv("LONGEVITY_CACHE", str(tmp_path / "cache"))
    ref = store.save(f.read_text())
    assert dnam_age.estimate_from_payload(lib, {"panel_ref": ref})["outputs"]["age_estimate"] == \
        dnam_age.estimate_from_payload(lib, {"file": str(f)})["outputs"]["age_estimate"]


# ------------------------------------------------------------------ the shipped reference

def _shipped_rows(n=400):
    meta = dnam_age.load_meta(LIB)
    with gzip.open(ROOT / meta["parameters"]["file"], "rt") as fh:
        next(fh)
        rows = []
        for line in fh:
            c, *v = line.strip().split(",")
            v = [float(x) for x in v]
            rows.append((c, v[:len(meta["knots"]) + 2], v[-1]))
    rows.sort(key=lambda r: -r[2])
    return meta, rows[:n]


def test_shipped_model_card_and_files():
    dnam_age._CACHE.clear()
    meta = dnam_age.load_meta(LIB)
    card = meta["model_card"]
    assert card["training_series"] and card["external_validation"]["series"] == "GSE246337"
    assert card["exclusion"] and card["tier"] == "library_reference"
    assert meta["temperature"]["table"] == sorted(meta["temperature"]["table"])


def test_shipped_model_recovers_ages_from_its_own_curves():
    dnam_age._CACHE.clear()
    meta, rows = _shipped_rows()
    for age in (0, 30, 75):
        prof = {}
        for c, b, _info in rows:
            m = sum(x * y for x, y in zip(b, dnam_age.basis(age, meta["knots"])))
            prof[c] = round(2 ** m / (1 + 2 ** m), 4)
        out = dnam_age.estimate(LIB, prof)
        assert out["status"] == "ok" and abs(out["outputs"]["age_estimate"] - age) <= 6, (age, out["outputs"])


def test_assess_and_compare_route_methylation():
    dnam_age._CACHE.clear()
    meta, rows = _shipped_rows(60)
    def prof(age):
        return {c: 2 ** (m := sum(x * y for x, y in zip(b, dnam_age.basis(age, meta["knots"])))) / (1 + 2 ** m) for c, b, _ in rows}
    text = "\n".join(f"{c} {v:.4f}" for c, v in prof(68).items())
    res = assess.assess(LIB, {"panel_text": text})
    assert res["status"] == "ok" and res["methylation"][0]["status"] == "ok"
    assert all(p["unmatched"] == [] for p in res["people"]) and res.get("omics_text"), "CpG rows are not read as lab rows"
    assert "uncertain" not in res["brief"].lower() and "age posterior" in res["brief"]
    a, b = prof(70), prof(25)
    pair_text = "\n".join(f"{c} (OpenSea) A: {a[c]:.4f}, B: {b[c]:.4f}" for c in a)
    out = compare.compare_from_payload(LIB, {"panel_text": pair_text})
    assert out["status"] == "ok" and out["outputs"]["looks_older"] == "A"
    assert out["age_posterior"]["status"] == "ok" and out["age_posterior"]["p_A_older_posterior"] > 0.9
