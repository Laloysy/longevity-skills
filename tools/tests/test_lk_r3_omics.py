"""Third-round review (2026-11-30), group H1, expression and protein items. Each input is the one the review scripts used
(rr3/g2/t1.py, t2.py, p3.py, new/p2.py, t/g1n.py, t/g1j.py); profiles are built from the library's own reference data."""

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, compare, proteome, transcriptome  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
TISSUE = "whole_blood"


def _blood():
    return transcriptome.models(LIB)["models"][TISSUE]


def _random_full(seed=0):
    """rr3/g2/t1.py: every expressed gene with a value drawn from the tissue's typical distribution."""
    m = _blood()
    cdf = m["ref_cdf_log1p_tpm"]
    rng = random.Random(seed)
    return {g: round(math.expm1(cdf[int(rng.random() * (len(cdf) - 1))]), 3) for g in m["universe"]}


def _typical(seed=3):
    """rr3/g2/t2.py: within-sample percentile of each model gene near its training mean."""
    m = _blood()
    cdf = m["ref_cdf_log1p_tpm"]
    mean = dict(zip(m["full"]["genes"], m["full"]["mean"]))
    rng = random.Random(seed)
    vals = {}
    for g in m["universe"]:
        p = min(0.999, max(0.001, mean.get(g, rng.random()) + rng.gauss(0, 0.02)))
        vals[g] = round(math.expm1(cdf[int(p * (len(cdf) - 1))]), 4)
    return vals


# ------------------------------------------------------------------ E3-P1-10: degenerate and out-of-range expression

def test_e3_p1_10_expression_outside_training_range_gives_no_number():
    full = _random_full()
    got = transcriptome.estimate(LIB, {"kind": "values", "values": full}, TISSUE)
    assert got["status"] == "outside_training_range" and "outputs" not in got and "latent" not in got
    assert "不给年龄" in got["message_zh"] and got["misfit"] > transcriptome.MISFIT_MAX
    out = assess.assess(LIB, {"panel_text": "\n".join(f"{g}\t{v}" for g, v in full.items()), "tissue": TISSUE})
    assert "held at the edge" not in out["brief"] and "outside the training range, no age given" in out["brief"]


def test_e3_p1_10_constant_and_sparse_expression_abstain():
    genes = list(_random_full())
    for vals in ({g: 1.0 for g in genes}, {g: 0.0 for g in genes}, {g: 1.0 for g in genes[:100]}):
        got = transcriptome.estimate(LIB, {"kind": "values", "values": vals}, TISSUE)
        assert got["status"] == "abstain" and got["reason"] == "degenerate_profile" and "outputs" not in got, got.get("reason")
    full = _random_full()
    rng = random.Random(0)
    for n in (50, 200):  # t1.py "values partial n=...": below the smallest share of genes the cross-validation checked
        sub = {g: full[g] for g in rng.sample(genes, n)}
        got = transcriptome.estimate(LIB, {"kind": "values", "values": sub}, TISSUE)
        assert got["status"] != "ok" and "outputs" not in got, (n, got["status"])
    sub = {g: full[g] for g in random.Random(1).sample(genes, 300)}
    got = transcriptome.estimate(LIB, {"kind": "values", "values": sub}, TISSUE)
    assert got["reason"] == "too_few_model_genes" and "交叉验证检查过的最少情形" in got["reason_zh"]
    # larger partial sets are read through the factor model and carry the check of the nearest share of genes given
    got = transcriptome.estimate(LIB, {"kind": "values", "values": {g: full[g] for g in random.Random(2).sample(genes, 3000)}}, TISSUE)
    assert got.get("validation_entry", "").startswith("kept") or got["status"] != "ok"


def test_e3_p1_10_custom_bands_outside_training_range_are_explained():
    vals = _typical()
    ok = transcriptome.estimate(LIB, {"kind": "values", "values": vals}, TISSUE)
    assert ok["status"] == "ok" and "bands_note_zh" not in ok["outputs"]
    for bands in ("90+", "0-9,10-19"):
        got = transcriptome.estimate(LIB, {"kind": "values", "values": vals}, TISSUE, bands=bands)
        o = got["outputs"]
        assert o["most_likely_band"] is None and o["bands_total_probability"] == 0.0
        assert "训练范围" in o["bands_note_zh"] and "不表示不可能" in o["bands_note_zh"]
    got = transcriptome.estimate(LIB, {"kind": "values", "values": vals}, TISSUE, bands="0-17,18-64,65+")
    assert "部分或全部在训练范围" in got["outputs"]["bands_note_zh"] and "0-17" in got["outputs"]["bands_note_zh"]


# ------------------------------------------------------------------ E3-P1-11: two expression profiles, both signals

def test_e3_p1_11_expression_pair_reports_both_signals_by_label():
    m = _blood()
    cdf = m["ref_cdf_log1p_tpm"]
    rng = random.Random(0)
    genes = m["universe"][:3000]
    a = {g: round(math.expm1(cdf[int(rng.random() * (len(cdf) - 1))]), 3) for g in genes}
    b = {g: round(v * math.exp(rng.gauss(0, 0.3)), 3) for g, v in a.items()}
    txt = "gene\tMom\tKid\n" + "\n".join(f"{g}\t{a[g]}\t{b[g]}" for g in genes)  # t/g1n.py
    out = assess.assess(LIB, {"panel_text": txt, "tissue": TISSUE})
    pair = next(o for o in out["omics"] if o["kind"] == "transcriptome_pair")
    assert set(pair["outputs"]["weighted_share_for_older_by_label"]) == {"Mom", "Kid"}
    vote = pair["signals"]["vote"]
    assert vote.get("looks_older_label") in ("Mom", "Kid") or vote.get("looks_older") == "no_lean"
    assert pair["gtex_model"]["status"] == "ok" or pair["gtex_model"]["message_zh"]
    assert "confidence None" not in out["brief"] and "GTEx-trained model" in out["brief"]
    assert "confidence None" not in json.dumps(out, ensure_ascii=False)
    # full profiles: the GTEx model runs, its probability is keyed by the real labels
    young, old = _typical(3), _typical(4)
    got = compare.compare_from_payload(LIB, {"profile_a": young, "profile_b": old, "label_a": "Me", "label_b": "Dad",
                                             "modality": "transcriptomics", "tissue": TISSUE})
    assert got["gtex_model"]["status"] == "ok"
    assert set(got["gtex_model"]["p_older_by_label"]) == {"Me", "Dad"} and set(got["outputs"]["p_older_by_label"]) == {"Me", "Dad"}
    assert got["outputs"]["p_older_source"] == "gtex_model" and got["gtex_model"]["confidence"] in ("low", "medium", "high")
    sig = got["signals"]
    assert set(sig) >= {"vote", "gtex_model"} and sig["gtex_model"]["looks_older_label"] in ("Me", "Dad", None)
    assert isinstance(sig.get("agree"), bool) or {"either", "no_lean"} & {sig["vote"].get("looks_older"), sig["gtex_model"].get("looks_older")}
    text = f"gene\tMe\tDad\n" + "\n".join(f"{g}\t{young[g]}\t{old[g]}" for g in young)
    brief = assess.assess(LIB, {"panel_text": text, "tissue": TISSUE})["brief"]
    assert "confidence None" not in brief and ("P(Me older)" in brief and "P(Dad older)" in brief)


def test_e3_p1_11_opposite_signals_are_written_out():
    out = {"status": "ok", "outputs": {"looks_older": "A", "weighted_share_for_A_older": 0.62, "confidence": "medium",
                                             "features_used": 40},
           "gtex_model": {"status": "ok", "looks_older": "B", "p_a_older": 0.3, "confidence": "medium"}}
    sig = compare.tx_signals(out)
    assert sig["agree"] is False and "方向相反" in sig["disagree_zh"]
    out["signals"] = sig
    got = compare.tx_by_label(out, ["Mom", "Kid"])
    assert got["signals"]["vote"]["looks_older_label"] == "Mom" and got["signals"]["gtex_model"]["looks_older_label"] == "Kid"
    assert "Mom" in got["signals"]["disagree_zh"] and "Kid" in got["signals"]["disagree_zh"]
    assert got["outputs"]["p_older_by_label"] == {"Mom": 0.3, "Kid": 0.7}
    line = assess._omics_lines({"kind": "transcriptome_pair", "labels": {"A": "Mom", "B": "Kid"}, **got})[0]
    assert "方向相反" in line and "confidence None" not in line


# ------------------------------------------------------------------ E3-P1-12: proteins

def _names():
    d = proteome._data(LIB)
    return d, [k for k in d["coef"] if k in d["sd"]]


def _prof(age, rng, noise=1.0):
    """rr3/g2/p3.py prof(), with the individual spread of new/p2.py at NOISE=1.0 (one person on the UK Biobank scale)."""
    d, names = _names()
    return {k: d["slope"].get(k, 0) * (age - 57) + rng.gauss(0, d["sd"][k] * noise) for k in names}


def test_e3_p1_12_single_outliers_drop_only_that_protein():
    d, names = _names()
    base = _prof(50, random.Random(4))
    ref = proteome.protein_age(LIB, base)
    assert ref["status"] == "ok"
    top = max(d["coef"], key=lambda k: abs(d["coef"][k]))
    for vals in ({**base, names[0]: 50.0}, {**base, **{k: 30.0 for k in names[:10]}}, {**base, top: 20.0}):
        got = proteome.protein_age(LIB, vals)
        assert got["status"] == "ok", got.get("reason_zh")
        assert abs(got["outputs"]["age_estimate"] - ref["outputs"]["age_estimate"]) < 1.5
        removed = {r["protein"] for r in got["outliers_removed"]}
        assert removed and removed <= set(names[:10]) | {top}
        assert any("只剔除这几个蛋白" in c for c in got["caveats_zh"])
    many = {**base, **{k: 30.0 for k in names[:200]}}  # far more than a few slips
    got = proteome.protein_age(LIB, many)
    assert got["status"] == "abstain" and got["reason"] == "many_outliers"


def test_e3_p1_12_multiplied_profiles_are_stopped():
    base = _prof(50, random.Random(4))
    for k in (2.0, 1.5, 0.5):
        got = proteome.protein_age(LIB, {p: k * v for p, v in base.items()})
        assert got["status"] == "abstain" and got["scale_gate"]["scale"] == "inconsistent", (k, got["scale_gate"])
    assert proteome.VARIANCE_RANGE["npx_centred"] == (0.5, 2.0)
    rng = random.Random(7)  # new/p2.py at NOISE=1.0
    for age in (30, 80):
        base = _prof(age, rng)
        assert proteome.protein_age(LIB, base)["status"] == "ok"
        assert proteome.protein_age(LIB, {p: 2 * v for p, v in base.items()})["status"] == "abstain"
        z = {p: v / proteome._data(LIB)["sd"][p] for p, v in base.items()}
        assert proteome.protein_age(LIB, z)["status"] == "ok"
        assert proteome.protein_age(LIB, {p: 2 * v for p, v in z.items()})["status"] == "abstain"


def test_e3_p1_12_interval_and_organismal_reading_stay_within_0_110():
    rng = random.Random(1)
    for age in (5, 105, 108, 115, 140):  # p3.py "extreme ages"
        got = proteome.protein_age(LIB, _prof(age, rng))
        if got["status"] == "ok":
            lo, hi = got["outputs"]["interval_90"]
            assert 0 <= lo and hi <= 110 and 0 <= got["outputs"]["age_estimate"] <= 110
            org = got["outputs"].get("organismal_model") or {}
            assert org.get("status") == "abstain" or 0 <= org.get("age_estimate", 0) <= 110
        else:
            assert "outputs" not in got and got["reason"] in ("reading_out_of_range", "interval_out_of_range")
    assert proteome.protein_age(LIB, _prof(140, random.Random(1)))["status"] == "abstain"


# ------------------------------------------------------------------ P2 items

def test_p2_repeated_genes_and_few_olink_proteins_are_explained():
    m = _blood()
    full = _random_full()
    ordered = sorted(full, key=lambda g: -full[g])
    got = transcriptome.estimate(LIB, {"kind": "ranked", "ranked": ordered[:50] * 4}, TISSUE)  # t1.py "ranked with dups"
    assert len(got["input"]["repeated_genes"]) > 0 and got["input"]["list_length"] == 50
    bins = [ordered[:3000], ordered[:3000] + ordered[3000:6000]]  # t1.py "bins with same gene in two bins"
    got = transcriptome.estimate(LIB, {"kind": "bins", "bins": bins}, TISSUE)
    assert got["input"]["repeated_genes"] and "第一次出现" in got["input"]["repeated_genes_zh"]
    d = proteome._data(LIB)
    rng = random.Random(1)
    text = "\n".join(f"{k} {rng.gauss(0, 1):.2f}" for k in list(d["coef"])[:10])  # t/g1j.py
    out = assess.assess(LIB, {"panel_text": text})
    assert out["brief"] and "10 Olink protein value(s) read" in out["brief"]
    assert m["universe"]
