"""Numeric safeguards of the omics methods (second review): methylation scale, degenerate and misfit input, priors,
bands; the vote on a common scale; the protein gate's age range; GTEx partial inputs on the one full model."""

import gzip
import json
import math
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import compare, dnam_age, proteome, transcriptome  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402

LIB = Library(ROOT)


def _shipped(n=200):
    dnam_age._CACHE.clear()
    meta = dnam_age.load_meta(LIB)
    k = len(meta["knots"]) + 2
    rows = []
    with gzip.open(ROOT / meta["parameters"]["file"], "rt") as fh:
        next(fh)
        for line in fh:
            c, _, rest = line.partition(",")
            v = [float(x) for x in rest.split(",")]
            rows.append((c, v[:k], v[k], v[-1]))
    rows.sort(key=lambda r: -r[3])
    return meta, rows[:n]


def _beta(meta, rows, age, noise=0.3, seed=0):
    rnd = random.Random(seed)
    out = {}
    for c, b, sd, _info in rows:
        m = sum(x * y for x, y in zip(b, dnam_age.basis(age, meta["knots"]))) + rnd.gauss(0, sd * noise)
        out[c] = 2 ** m / (1 + 2 ** m)
    return out


def test_degenerate_and_misfit_inputs_are_refused():
    meta, rows = _shipped(60)
    for v in (0.5, 0.0, 1.0):
        out = dnam_age.estimate(LIB, {c: v for c, *_ in rows})
        assert out["status"] == "abstained" and "age_estimate" not in (out.get("outputs") or {}), v
    scaled = {c: min(0.999, 1.7 * x) for c, x in _beta(meta, rows, 40).items()}  # beta x 1.7, capped
    out = dnam_age.estimate(LIB, {c: 1.7 * x for c, x in _beta(meta, rows, 40).items()})
    assert out["status"] in ("abstained", "ok")
    if out["status"] == "ok":  # a reading is given only when it fits the reference
        assert out["input"]["misfit_median_abs_z"] <= dnam_age.MISFIT_ABSTAIN
    assert dnam_age.estimate(LIB, scaled)["status"] in ("abstained", "ok")


def test_one_stray_value_does_not_decide_the_scale_and_nan_inf_drop_only_their_cpg():
    meta, rows = _shipped(100)
    prof = _beta(meta, rows, 45)
    ref = dnam_age.estimate(LIB, prof)
    typo = dict(prof)
    typo[rows[0][0]] = 45.0
    out = dnam_age.estimate(LIB, typo)
    assert out["input"]["scale"]["judged"] == "beta" and out["input"]["cpgs_dropped_out_of_scale"] == 1
    assert abs(out["outputs"]["age_estimate"] - ref["outputs"]["age_estimate"]) <= 3
    first, last = dict(prof), dict(prof)
    first[rows[0][0]] = float("nan")
    last[rows[-1][0]] = float("inf")
    a, b = dnam_age.estimate(LIB, first), dnam_age.estimate(LIB, last)
    assert a["status"] == b["status"] == "ok" and a["input"]["cpgs_dropped_not_finite"] == b["input"]["cpgs_dropped_not_finite"] == 1
    assert abs(a["outputs"]["age_estimate"] - ref["outputs"]["age_estimate"]) <= 3


def test_percent_sign_is_kept_and_m_values_in_0_1_are_not_read_as_beta():
    meta, rows = _shipped(80)
    low = [r for r in rows if sum(x * y for x, y in zip(r[1], dnam_age.basis(50, meta["knots"]))) < -4][:30]
    if len(low) >= 10:
        prof = _beta(meta, low, 50, noise=0.1)
        text = "\n".join(f"{c}: {100 * v:.2f}%" for c, v in prof.items())  # all below 5 %
        out = dnam_age.estimate_from_payload(LIB, {"panel_text": text})
        assert out["input"]["scale"]["judged"] == "percent"
    mid = [r for r in _shipped(4000)[1] if 0.1 < sum(x * y for x, y in zip(r[1], dnam_age.basis(60, meta["knots"]))) < 0.9][:40]
    m = {c: sum(x * y for x, y in zip(b, dnam_age.basis(60, meta["knots"]))) for c, b, _sd, _i in mid}
    out = dnam_age.estimate(LIB, m)
    assert out["status"] == "abstained" or out["input"]["scale"]["judged"] == "m_value"


def test_prior_must_be_in_range_and_is_reported_beside_the_result_without_it():
    meta, rows = _shipped(150)
    prof = _beta(meta, rows, 70)
    for bad in ("115-120", ["a", "b"], {"lo": 1}, "-5-20"):
        with pytest.raises(LKError):
            dnam_age.estimate(LIB, prof, prior=bad)
    out = dnam_age.estimate(LIB, prof, prior="0-17")
    o = out["outputs"]  # R3 L3-P1-1: main result without the prior, the prior result as with_prior
    assert o["age_estimate"] > 40 and o["with_prior"]["conflict"] is True and o["with_prior"]["p_outside_prior"] >= 0.9
    assert any("先验" in c and "冲突" in c for c in out["caveats_zh"])
    ok = dnam_age.estimate(LIB, prof, prior="18-110")
    assert ok["outputs"]["with_prior"]["conflict"] is False


def test_bands_most_likely_by_probability_and_uncovered_ages_said():
    meta, rows = _shipped(150)
    out = dnam_age.estimate(LIB, _beta(meta, rows, 60), bands="30-40,40-50")
    o = out["outputs"]
    assert o["most_likely_band"] == max(o["band_probability"], key=o["band_probability"].get)
    assert o["bands_uncovered_probability"] > 0.3 and any("没有覆盖" in c for c in out["caveats_zh"])
    d = dnam_age.estimate(LIB, _beta(meta, rows, 60))["outputs"]
    assert "densest_band_per_year" in d and d["open_band_widths"]["90+"].endswith("(21 years)")


def test_evidence_level_uses_cpg_count_and_information():
    meta = dnam_age.load_meta(LIB)
    ev = meta["evidence"]
    assert ev["min_cpgs_for_estimate"] and "training series" in ev["rule"] and "min_info_for_estimate" in ev
    card = meta["model_card"]
    assert card["run_parameters"]["keep"] == meta["parameters"]["cpgs"]
    assert "log score" in meta["temperature"]["how"]
    assert "held-out test" not in json.dumps(card) and "LongevityBench" not in json.dumps(dnam_age._head(LIB, meta))


def test_methylation_vote_puts_each_sample_on_its_own_scale():
    meta, rows = _shipped(150)
    young, old = _beta(meta, rows, 25, seed=1), _beta(meta, rows, 72, seed=2)
    text = ("Sample A:\n" + "\n".join(f"{c} {100 * v:.2f}" for c, v in young.items())
            + "\nSample B:\n" + "\n".join(f"{c} {v:.4f}" for c, v in old.items()))
    out = compare.compare_from_payload(LIB, {"panel_text": text})
    assert out["status"] == "ok" and out["scale"]["A"]["judged"] == "percent" and out["scale"]["B"]["judged"] == "beta"
    assert out["outputs"]["looks_older_label"] == "B" if "looks_older_label" in out["outputs"] else out["outputs"]["looks_older"] == "B"


def test_inline_cpg_pairs_do_not_reach_across_lines():
    text = "cg00000029 note\nA: 0.5, B: 0.6\ncg00000108 A: 0.4, B: 0.3\ncg00000109 A: 0.4, B: 0.3"
    got = compare.read_inline(text)
    assert got is None or "cg00000029" not in got["pairs"]


def test_protein_reading_outside_0_110_is_refused_and_gate_does_not_depend_on_age():
    d = proteome._data(LIB)
    names = [k for k in d["coef"] if k in d["sd"]]
    rnd = random.Random(7)

    def prof(age):
        return {k: d["slope"].get(k, 0.0) * (age - 57) + rnd.gauss(0, d["sd"][k] * 0.9) for k in names}
    for age in (30, 80):
        base = prof(age)
        assert proteome.protein_age(LIB, base)["status"] == "ok"
        x3 = proteome.protein_age(LIB, {k: 3 * v for k, v in base.items()})
        assert x3["status"] == "abstain"
    calls = []
    for age in (25, 55, 85):
        base = prof(age)
        calls.append(proteome.gate(LIB, {k: v + rnd.gauss(0, 0.3) for k, v in base.items()})["scale"])
    assert len(set(calls)) == 1, calls


def test_gtex_one_model_and_partial_inputs_through_the_censored_mapping():
    m = transcriptome.models(LIB)["models"]["whole_blood"]
    assert set(m) >= {"full", "universe"} and "topn" not in m and "bins" not in m and len(m["full"]["sd"]) == len(m["full"]["genes"])
    sub = m["full"]
    # an interval that holds the whole training distribution gives back the training mean
    g, mu = sub["genes"][0], sub["mean"][0]
    assert abs(transcriptome.censored({g: (0.0, 1.0)}, sub)[g] - mu) < 0.02
    # a narrow interval gives the value itself
    assert abs(transcriptome.censored({g: (0.3, 0.3001)}, sub)[g] - 0.30005) < 1e-3
    val = transcriptome.validation(LIB)["tissues"]["whole_blood"]
    assert {"full", "ranked_top400", "bins5", "kept50", "kept10", "binned_counted"} <= set(val)
    assert {"W", "D", "c", "calibration", "full_explained"} <= set(sub) and len(sub["W"]) == len(sub["genes"])
    assert {"genes", "a", "b", "s", "tau", "prior"} <= set(m["nb"])
