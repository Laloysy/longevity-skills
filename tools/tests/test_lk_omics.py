"""Transcriptome age bands, protein age with the scale gate, and two-profile comparisons (self-made fixtures only)."""

import gzip
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, compare, proteome, transcriptome  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
TISSUE = "whole_blood"


def _model(tissue=TISSUE):
    return transcriptome.models(LIB)["models"][tissue]


def _profile(direction, tissue=TISSUE, step=0.01):
    """Values over the tissue's expressed genes: model mean percentile, shifted along (+1) or against (-1) the weights."""
    m = _model(tissue)
    w = dict(zip(m["full"]["genes"], m["full"]["w"]))
    mu = dict(zip(m["full"]["genes"], m["full"]["mean"]))
    rnd = random.Random(5)
    vals = {}
    for g in m["universe"]:
        base = mu.get(g, rnd.random())
        shift = direction * step * (1 if w.get(g, 0) > 0 else -1 if w.get(g, 0) < 0 else 0)
        vals[g] = min(0.999, max(0.001, base + shift))
    return vals


def test_full_profile_older_and_younger_are_told_apart():
    old = transcriptome.estimate(LIB, {"kind": "values", "values": _profile(+1)}, "Whole Blood")
    young = transcriptome.estimate(LIB, {"kind": "values", "values": _profile(-1)}, "blood")
    assert old["status"] == young["status"] == "ok" and old["tissue"] == young["tissue"] == TISSUE
    assert old["outputs"]["age_estimate"] > young["outputs"]["age_estimate"] + 10
    assert abs(sum(old["outputs"]["band_probability"].values()) - 1) < 0.01
    assert old["provenance"] == "same_source_different_individuals" and old["tier"] == "library_reference"
    assert old["model_card"]["samples_of_excluded_donors_dropped"] > 0
    pair = transcriptome.compare_two(LIB, {"kind": "values", "values": _profile(+1)}, {"kind": "values", "values": _profile(-1)}, TISSUE)
    assert pair["status"] == "ok" and pair["looks_older"] == "A" and pair["p_a_older"] > 0.9


def test_ranked_list_and_bins_are_read_from_text():
    m = _model()
    assert "topn" not in m and "bins" not in m, "one model per tissue: no ranked-list or binned sub-models"
    full = m["full"]
    order = [g for _, g in sorted(zip(full["mean"], full["genes"]), reverse=True)]  # model genes in a typical order
    text = "Top expressed genes: " + ", ".join(order[:400])
    prof = transcriptome.parse_profile(LIB, text)
    assert prof["kind"] == "ranked" and len([g for g in prof["ranked"] if g]) >= 300
    got = transcriptome.estimate(LIB, prof, TISSUE, bands="20-40,40-60,60+")
    skill = transcriptome.validation(LIB)["tissues"][TISSUE][got["validation_entry"]]["pairwise_accuracy"]
    # model genes in their typical order are mid-expressed genes, not the head of a sample's order: an ordered subset,
    # read through the partial-rank curve and checked as a partial gene set (v1.2)
    assert got["validation_entry"].startswith(("ranked_top", "kept")) and got["input"]["feature"]
    if skill < transcriptome.NO_SKILL:  # this tissue's CV shows no skill for a ranked list: method-level abstention
        assert got["status"] == "abstain" and got["reason"] == "no_skill_for_this_input" and "outputs" not in got
    else:
        assert got["status"] == "ok" and got["model_used"] == "full" and set(got["outputs"]["band_probability"]) == {"20-40", "40-60", "60+"}
        assert abs(sum(got["outputs"]["band_probability"].values()) - 1) < 0.01
    skin = transcriptome.estimate(LIB, prof, "artery_tibial")
    assert skin["status"] in ("ok", "abstain", "outside_training_range")
    genes = m["universe"][:300]
    text = ("Bin 3 (highest): " + ", ".join(genes[:100]) + "\nBin 2: " + ", ".join(genes[100:200]) + "\nBin 1 (lowest): " + ", ".join(genes[200:300]))
    prof = transcriptome.parse_profile(LIB, text)
    assert prof["kind"] == "bins" and prof["bins"][0][0] == transcriptome.genes(LIB).norm(genes[0])
    got = transcriptome.estimate(LIB, prof, TISSUE)
    # 300 of 13k genes go through the partial-rank mapping, but fewer than half of the model genes are present: the
    # cross-validation never checked so little coverage, so no age (third round, E3-P1-10)
    assert got["input"]["feature"].startswith("partial rank"), "300 of 13k genes: partial rank"
    assert got["status"] == "abstain" and got["reason"] == "too_few_model_genes" and "outputs" not in got
    unordered = "Group x: " + ", ".join(genes[:10]) + "\nGroup y: " + ", ".join(genes[10:20])
    assert transcriptome.estimate(LIB, transcriptome.parse_profile(LIB, unordered), TISSUE)["status"] == "input_problem"


def test_tissue_is_never_guessed_and_names_are_normalised():
    prof = {"kind": "values", "values": _profile(0)}
    assert transcriptome.estimate(LIB, prof, None)["status"] == "tissue_needed"
    assert transcriptome.estimate(LIB, prof, "not-a-tissue")["status"] == "abstain"
    for name in ("Skin", "Muscle - Skeletal", "Brain", "Adipose Tissue"):
        assert transcriptome.resolve_tissue(LIB, name)[0] is not None, name
    g = transcriptome.genes(LIB)
    assert g.norm("MTCO1") == g.norm("mt-co1") == "MT-CO1"


def test_transcript_direction_vote_with_and_without_a_tissue_table():
    ref = compare._load(LIB, "transcriptomics")["blood"]
    strong = sorted(ref, key=lambda k: -abs(ref[k][0]))[:60]
    a = {k: (5.0 if ref[k][0] > 0 else 1.0) for k in strong}
    b = {k: (1.0 if ref[k][0] > 0 else 5.0) for k in strong}
    text = "Sample A:\n" + "\n".join(f"{k}: {v}" for k, v in a.items()) + "\nSample B:\n" + "\n".join(f"{k}: {v}" for k, v in b.items())
    out = compare.compare_from_payload(LIB, {"panel_text": text, "tissue": "whole blood"})
    # the blood table's vote was checked below the no-skill bar on GTEx (v1.2): the share is kept, no side is named
    assert out["status"] == "ok" and out["outputs"]["looks_older"] == "no_lean" and out["tissue_specific_table"] is True
    assert out["outputs"]["vote_lean_withheld"] == "A" and out["vote_check"]["pairwise_accuracy"] < transcriptome.NO_SKILL
    lung = compare.compare_from_payload(LIB, {"profile_a": a, "profile_b": b, "modality": "transcriptomics", "tissue": "lung"})
    assert lung["reference_table"] == "any" and lung["outputs"]["low_confidence"] is True


def _npx(seed, shift=0.0, z=False, offset=0.0, keys=None):
    d = proteome._data(LIB)
    rnd = random.Random(seed)
    out = {}
    for k in keys or d["coef"]:
        sd = d["sd"].get(k, 0.5)
        # a person on the UK Biobank scale deviates by about the cohort's NPX SD (0.9 here); since the third round a
        # spread far below that (0.6 SD gave 0.36 x the UKB variance) is refused as not one person's measurement
        noise = rnd.gauss(0, 1) * (0.9 if z else sd * 0.9)
        out[k] = offset + noise + shift * d["slope"].get(k, 0.0) * (1 / sd if z else 1.0)
    return out


def test_scale_gate_on_simulated_profiles():
    assert proteome.gate(LIB, _npx(1))["scale"] == "npx_centred"
    assert proteome.gate(LIB, _npx(2, z=True))["scale"] == "standardised"
    raw = _npx(3, offset=3.0)
    assert proteome.gate(LIB, raw)["scale"] == "offset_levels"
    got = proteome.protein_age(LIB, raw)
    assert got["status"] == "abstain" and "reason_zh" in got
    assert proteome.protein_age(LIB, raw, scale="npx")["status"] == "ok", "the host can override the gate"


def test_protein_age_moves_with_age_slopes_and_coverage_is_reported():
    old, young = proteome.protein_age(LIB, _npx(4, shift=+15)), proteome.protein_age(LIB, _npx(4, shift=-15))
    assert old["status"] == young["status"] == "ok"
    assert old["outputs"]["age_estimate"] > young["outputs"]["age_estimate"] + 15
    assert old["coverage"]["age_sensitivity_share"] > 0.95 and old["tier"] == "published"
    lo, hi = old["outputs"]["interval_90"]
    assert lo < old["outputs"]["age_estimate"] < hi
    d = proteome._data(LIB)
    few = sorted(d["coef"], key=lambda k: abs(d["coef"][k]))[:40]  # weakest proteins only
    part = proteome.protein_age(LIB, _npx(5, keys=few))
    assert part["status"] == "abstain" and "不给数" in part["reason_zh"]
    assert proteome.protein_age(LIB, {"ELN": 0.3})["status"] == "input_problem"


def test_centred_profile_says_its_zero_point_is_unknown_and_widens_the_interval():
    # values near 0 per protein were centred within some cohort: 0 is that cohort's average person, whose age one profile
    # cannot show; the estimate keeps the UK Biobank anchor, the interval carries the unknown mean, the host is told how
    # to move it (M + years_vs_zero_point) when it knows the cohort
    got = proteome.protein_age(LIB, _npx(4, shift=+10))
    ro = got["outputs"]
    zp = ro["zero_point"]
    assert zp["known"] is False and zp["assumed_mean_age"] == round(proteome._data(LIB)["intercept"], 1)
    assert zp["years_vs_zero_point"] == ro["years_vs_ukb_mean_age"]
    k0, k1 = zp["interval_90_if_zero_point_known"]
    lo, hi = ro["interval_90"]
    assert lo < k0 < ro["age_estimate"] < k1 < hi
    assert (hi - lo) > (k1 - k0) * 1.4
    from tools.lk import assess
    text = assess._zero_point_text(ro)
    assert "Zero point unknown" in text and "M +" in text and "45-70" in text
    assert "otherwise keep" in text  # an answer is still given when the cohort is unknown


def test_two_profiles_from_one_batch_offsets_cancel():
    a = _npx(6, shift=+10, offset=2.5)
    b = _npx(6, shift=-10, offset=2.5)  # same noise: the difference is the age shift
    rel = proteome.relative_pair(LIB, a, b)
    assert rel["years_a_minus_b"] > 5 and rel["p_a_older"] > 0.8
    text = "Participant A: " + "; ".join(f"{k} ({v:.3f})" for k, v in a.items()) + \
           "\nParticipant B: " + "; ".join(f"{k} ({v:.3f})" for k, v in b.items())
    out = assess.assess(LIB, {"panel_text": text})
    kinds = [o["kind"] for o in out["omics"]]
    assert kinds.count("proteome") == 2 and out["pair"]["modality"] == "proteomics"
    pair = out["pair"]
    assert pair["organage_difference"]["years_a_minus_b"] > 0 and pair["organage_difference"]["licence_class"] == "non_commercial"
    assert all(o["status"] == "abstain" for o in out["omics"] if o["kind"] == "proteome"), "offset levels: no absolute age"
    assert "uncertain" not in (out["brief"] or "").lower()


def test_assess_reads_an_expression_profile_when_the_tissue_is_given():
    vals = _profile(+1)
    text = "\n".join(f"{g}\t{v:.4f}" for g, v in vals.items())
    out = assess.assess(LIB, {"panel_text": text, "tissue": TISSUE})
    tx = [o for o in out["omics"] if o["kind"] == "transcriptome"]
    assert tx and tx[0]["status"] == "ok" and "expression" in out["brief"]
    nt = assess.assess(LIB, {"panel_text": text})
    assert [o["status"] for o in nt["omics"] if o["kind"] == "transcriptome"] == ["tissue_needed"]


def test_reference_files_hold_no_individual_ids():
    for name in ("gtex_tx_age_models.json.gz", "gtex_tx_age_validation.json", "tx_age_direction_nongtex.csv.gz",
                 "tx_age_effects_nongtex.csv.gz", "olink_age_effects_merged.csv.gz", "olink_organage_goeminne2025.json.gz"):
        path = ROOT / "data" / "reference" / name
        text = gzip.open(path, "rt").read() if name.endswith(".gz") else path.read_text()
        assert "GTEX-" not in text, name
    card = json.loads((ROOT / "data/reference/gtex_tx_age_validation.json").read_text())
    assert card["provenance"] == "same_source_different_individuals"
