"""v1.3 expression age: the linear reader of top-N lists, band probabilities with the GTEx donors' age mix divided out,
and mitochondrial short names read in context. Fixtures are built here in generic formats."""

import math
import sys
from pathlib import Path

from tools.lk import transcriptome
from tools.lk.library import Library

ROOT = Path(__file__).resolve().parents[2]
LIB = Library(ROOT)
TISSUE = "muscle_skeletal"


def _m():
    return transcriptome.models(LIB)["models"][TISSUE]


def test_every_model_has_list_readers_and_an_age_prior():
    for key, m in transcriptome.models(LIB)["models"].items():
        assert sorted(int(n) for n in m["lists"]) == [20, 50, 100, 200, 400, 1000], key
        for lm in m["lists"].values():
            assert len(lm["genes"]) == len(lm["wi"]) == len(lm["wl"]) > 0
            assert {"a", "b", "s"} <= set(lm["calibration"])
        assert 30 < m["age_prior"]["mean"] < 70 and m["age_prior"]["var"] > 50


def test_list_read_uses_the_largest_fitted_size_and_keeps_places():
    lists = {"2": {"genes": ["G1", "G2"], "wi": [1.0, 2.0], "wl": [0.0, 0.0], "c0": 10.0},
             "4": {"genes": ["G1", "G3"], "wi": [1.0, 0.0], "wl": [1.0, 5.0], "c0": 20.0}}
    assert transcriptome.list_read(lists, ["G1"]) is None
    n, y, hit = transcriptome.list_read(lists, ["G2", "G1", "X"])
    assert n == 2 and y == 13.0 and hit == 2
    # 5 entries -> the size-4 reader on the first 4; an unrecognised entry ('') keeps G3 at rank 3
    n, y, hit = transcriptome.list_read(lists, ["G1", "", "G3", "G9", "G1"])
    assert n == 4 and hit == 2
    assert abs(y - (20 + 1 + math.log(4 / 0.5) + 5 * math.log(4 / 2.5))) < 1e-9


def test_flat_latent_divides_out_the_age_mix():
    prior = {"mean": 55.0, "var": 200.0}
    m, s = transcriptome.flat_latent(55.0, 5.0, prior)
    assert abs(m - 55.0) < 1e-9 and 5.0 < s < 5.5   # a sharp reading barely moves
    m, s = transcriptome.flat_latent(45.0, 10.0, prior)
    assert m < 45.0 and s > 10.0                     # a vaguer reading moves away from the mix's mean
    m, s = transcriptome.flat_latent(50.0, 20.0, prior)
    assert abs(s - 2 * math.sqrt(200.0)) < 1e-9      # no information: width capped at twice the age sd


def test_flat_latent_matches_the_fitting_mirror():
    sys.path.insert(0, str(ROOT / "tools" / "reference"))
    import fit_gtex_age as F
    for m, s in [(40.0, 6.0), (62.0, 11.0), (50.0, 30.0)]:
        a = transcriptome.flat_latent(m, s, {"mean": 52.0, "var": 180.0})
        b = F.flat_latent(m, s, 52.0, 180.0)
        assert abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9


def test_band_probabilities_keep_the_age_mix_with_the_flat_prior_aside():
    m = _m()
    top = m["lists"]["400"]["genes"][:400]
    r = transcriptome.estimate(LIB, {"kind": "ranked", "ranked": top}, TISSUE)
    if r["status"] == "ok":
        o = r["outputs"]
        assert o["band_prior"] == "GTEx donors' real band mix"   # v1.4: the real band mix replaces its normal approximation
        assert abs(sum(o["band_probability"].values()) - 1) < 0.02 and abs(sum(o["band_probability_flat_prior"].values()) - 1) < 0.02
        assert o["most_likely_band"] == max(o["band_probability"], key=o["band_probability"].get)
        assert "flat_prior" in r["model_card"]["cv_ranked_top400"]


def test_mitochondrial_short_names_in_context():
    g = transcriptome.genes(LIB)
    assert g.norm("COX1") is None and g.norm("COX2") is None   # alone: ambiguous (prostaglandin synthases)
    ctx = g.in_context("COX1, ND4, ATP6, COX2, CYTB, ACTB")
    assert ctx.norm("COX1") == "MT-CO1" and ctx.norm("COX2") == "MT-CO2" and ctx.norm("ND1") == "MT-ND1"
    assert ctx.norm("ACTB") == "ACTB"
    assert g.in_context("COX2, PTGES, ACTB").norm("COX2") is None   # no mitochondrial context: left unread
    text = "Top genes: " + ", ".join(["COX1", "ND4", "ATP6", "COX2", "CYTB"] + _m()["universe"][:60])
    prof = transcriptome.parse_profile(LIB, text)
    assert prof["kind"] == "ranked" and prof["ranked"][:4] == ["MT-CO1", "MT-ND4", "MT-ATP6", "MT-CO2"]


def test_scale_detection_from_values_and_lists():
    m = _m()
    assert transcriptome.detect_scale(m, {"kind": "values", "values": {"A": 3.2, "B": 14.6}}, None)[0] == "counts"
    assert transcriptome.detect_scale(m, {"kind": "values", "values": {"A": 3.2, "B": 11.0}}, None)[0] == "tpm"
    assert transcriptome.detect_scale(m, {"kind": "values", "values": {"A": 2e6, "B": 5.0}}, None)[0] == "counts"
    whole = {f"G{i}": float(i * 7 + 1) for i in range(60)}
    assert transcriptome.detect_scale(m, {"kind": "values", "values": whole}, None)[0] == "counts"
    assert transcriptome.detect_scale(m, {"kind": "bins", "bins": [], "bin_labels": ["900 genes (13.38-14.20)"]}, None)[0] == "counts"
    assert transcriptome.detect_scale(m, {"kind": "values", "values": {"A": 14.6}}, "tpm")[0] == "tpm"   # stated scale wins
    if m.get("counts"):
        # GTEx-typical top lists of each scale are recognised as that scale
        for scale, lists in (("tpm", m["lists"]), ("counts", m["counts"]["lists"])):
            lm = lists["400"]
            typical = [g for _f, g in sorted(zip(lm["freq"], lm["genes"]), reverse=True)][:400]
            assert transcriptome.detect_scale(m, {"kind": "ranked", "ranked": typical}, None)[0] == scale
