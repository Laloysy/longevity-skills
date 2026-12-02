"""v1.4 expression age: a stated TPM scale is checked against arithmetic (TPM sums to a million in a sample).
Fixtures are built here in generic formats."""

import math
from pathlib import Path

from tools.lk import transcriptome
from tools.lk.library import Library

ROOT = Path(__file__).resolve().parents[2]
LIB = Library(ROOT)
TISSUE = "muscle_skeletal"


def _m():
    return transcriptome.models(LIB)["models"][TISSUE]


def test_stated_tpm_scale_that_the_values_cannot_be_is_read_as_counts():
    m = _m()
    big = {"kind": "values", "values": {"A": 19.5, "B": 18.9, "C": 12.0}}   # log1p: e^19.5 alone is ~3e8 > 10^6
    scale, why, _ = transcriptome.detect_scale(m, big, "log1p_tpm")
    assert scale == "counts" and "1,000,000" in why and "log1p_tpm" in why
    # on log2(TPM+1) the two largest are 7.4e5 + 4.9e5 TPM: still more than a whole sample's million
    assert transcriptome.detect_scale(m, big, "log2_tpm1")[0] == "counts"
    # values a TPM sample can hold keep the stated scale
    fine = {"kind": "values", "values": {"A": 9.0, "B": 8.5, "C": 3.0}}
    assert transcriptome.detect_scale(m, fine, "log1p_tpm") == ("tpm", "scale given: log1p_tpm", None)
    assert transcriptome.detect_scale(m, {"kind": "values", "values": {"A": 14.6}}, "tpm")[0] == "tpm"
    # the values of a binned summary's top group count too
    binned = {"kind": "bins", "bins": [], "bin_values": {"A": 19.5, "B": 18.0}}
    assert transcriptome.detect_scale(m, binned, "log1p_tpm")[0] == "counts"
    # a stated count scale needs no check; an unknown label is kept as stated
    assert transcriptome.detect_scale(m, fine, "counts")[0] == "counts"
    assert transcriptome.detect_scale(m, big, "some_scale")[0] == "tpm"


def test_tpm_total_inverts_each_stated_scale():
    assert abs(transcriptome._tpm_total([math.log1p(5e5), math.log1p(5e5)], "log1p_tpm") - 1e6) < 1
    assert abs(transcriptome._tpm_total([math.log2(3e5 + 1)], "log2_tpm1") - 3e5) < 1
    assert transcriptome._tpm_total([2e6], "tpm") == 2e6
    assert transcriptome._tpm_total([], "log1p_tpm") is None and transcriptome._tpm_total([5.0], "unknown") is None
    assert transcriptome._tpm_total([5000.0], "log1p_tpm") == 0.0   # not an expression value on a log scale: ignored


def test_estimate_reads_counts_when_the_stated_tpm_label_is_impossible():
    m = _m()
    if not m.get("counts"):
        return
    uni = m["universe"]
    top = uni[:400]
    # a whole-sample summary: the 400 most expressed with values far above what TPM allows on log1p, then 20 bins
    vals = {g: round(19.0 - 6.0 * i / 400, 2) for i, g in enumerate(top)}
    rest = uni[400:]
    step = max(1, len(rest) // 20)
    bins = [list(top)] + [rest[i * step:(i + 1) * step][:200] for i in range(20)]
    counts = [400] + [len(rest[i * step:(i + 1) * step]) for i in range(20)]
    prof = {"kind": "bins", "bins": bins, "counts": counts, "bin_values": vals, "bin_labels": []}
    r = transcriptome.estimate(LIB, prof, TISSUE, None, "log1p_tpm")
    assert r["status"] in ("ok", "outside_training_range")
    if r["status"] == "ok":
        assert r["input"]["scale"] == "counts" and "1,000,000" in r["input"]["scale_reason"]


def test_real_band_mix_weights_and_grid():
    prior = {"mean": 53.0, "var": 160.0}
    w = transcriptome.mix_weights({"20-29": 10, "30-39": 10, "40-49": 20, "50-59": 40, "60-69": 40, "70-79": 5}, prior)
    assert len(w) == 6 and all(x > 0 for x in w)
    assert w[4] > 1 > w[2]   # more donors in their 60s, fewer in their 40s, than the normal gives
    post = transcriptome.mixed_grid(45.0, 8.0, w)
    assert abs(sum(post) - 1) < 1e-9 and len(post) == 60
    flat = transcriptome.mixed_grid(45.0, 8.0, [1.0] * 6)
    # the same weights everywhere change nothing; heavier weights above 60 move mass up
    assert sum(p for p, a in zip(post, transcriptome.NB_AGES) if a >= 60) > sum(p for p, a in zip(flat, transcriptome.NB_AGES) if a >= 60)
    assert transcriptome.mix_weights(None, prior) is None and transcriptome.mix_weights({"20-29": 3}, None) is None


def test_extra_noise_brings_the_misfit_down_and_shrinks_the_reading():
    m = _m()
    sub = m["full"]
    # every model gene far from its typical place, alternating up and down: genes that do not co-vary like GTEx samples
    iv = {g: ((0.98, 0.98) if i % 2 else (0.02, 0.02)) for i, g in enumerate(sub["genes"])}
    rd = transcriptome.fg_read(sub, iv)
    target = rd["misfit"] / 4
    extra = transcriptome.deflate_extra(sub, iv, target)
    rd2 = transcriptome.fg_read(sub, iv, extra)
    assert extra > 0 and abs(rd2["misfit"] - target) < 0.05 * target + 1e-6
    assert abs(rd2["yhat"] - sub["c0"]) <= abs(rd["yhat"] - sub["c0"]) + 1e-9 and rd2["q"] <= rd["q"] + 1e-9


def test_full_profile_shows_the_real_mix_and_its_check():
    m = _m()
    uni = m["universe"]
    vals = {g: float(len(uni) - i) / 100 for i, g in enumerate(uni)}
    r = transcriptome.estimate(LIB, {"kind": "values", "values": vals}, TISSUE)
    if r["status"] != "ok":
        return
    o = r["outputs"]
    assert o["band_prior"] == "GTEx donors' real band mix"
    assert abs(sum(o["band_probability"].values()) - 1) < 0.02
    card = r["model_card"]["cv_" + r["validation_entry"]]
    assert card.get("band_figures") and len(card.get("true_band_rank_shares") or []) == 6
