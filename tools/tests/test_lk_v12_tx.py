"""v1.2 expression age: binned summaries with stated sizes, the factor-Gaussian reader for any gene subset, the per-gene
likelihood for head-of-order lists, and the expression vote's no-skill gate. Fixtures are built here in generic formats."""

import math
import random
from pathlib import Path

from tools.lk import assess, compare, transcriptome
from tools.lk.library import Library

ROOT = Path(__file__).resolve().parents[2]
LIB = Library(ROOT)
TISSUE = "muscle_skeletal"


def _m():
    return transcriptome.models(LIB)["models"][TISSUE]


def _sample(shift: float, seed: int = 0):
    """every expressed gene at its training-mean percentile, model genes moved along their full-data weights."""
    m = _m()
    sub = m["full"]
    w = dict(zip(sub["genes"], sub["w"]))
    mean = dict(zip(sub["genes"], sub["mean"]))
    rng = random.Random(seed)
    pct = {}
    for g in m["universe"]:
        base = mean.get(g, rng.random())
        pct[g] = min(0.999, max(0.001, base + shift * (0.03 if w.get(g, 0) > 0 else -0.03 if g in w else 0.0)))
    cdf = m["ref_cdf_log1p_tpm"]
    return {g: round(math.expm1(cdf[int(p * (len(cdf) - 1))]) + 1e-4 * rng.random(), 5) for g, p in pct.items()}


def _binned_text(vals, n_bins=10, listed=0.3, top=100, undetected=500, seed=1):
    """'N genes (lo-hi): G, G, ... (+M more)' lines, highest first, the top genes with values, and a not-detected line."""
    rng = random.Random(seed)
    order = sorted(vals, key=lambda g: -vals[g])
    head, rest = order[:top], order[top:]
    lines = ["Top-%d expressed: " % top + ", ".join(f"{g} ({math.log1p(vals[g]):.2f})" for g in head)]
    size = len(rest) // n_bins
    for i in range(n_bins):
        grp = rest[i * size:(i + 1) * size] if i < n_bins - 1 else rest[i * size:]
        pick = rng.sample(grp, int(len(grp) * listed))
        lo, hi = math.log1p(vals[grp[-1]]), math.log1p(vals[grp[0]])
        lines.append(f"{len(grp)} genes ({lo:.2f}-{hi:.2f}): " + ", ".join(pick) + f" ... (+{len(grp) - len(pick)} more)")
    lines.append(f"{undetected} genes: not detected")
    return " | ".join(lines)


def test_counted_intervals_place_groups_by_stated_size():
    uni = {"G%d" % i for i in range(100)}
    groups = [{"count": 10, "genes": ["G%d" % i for i in range(5)], "values": None},          # 5 of 10 listed, all expressed
              {"count": 90, "genes": ["G%d" % i for i in range(10, 19)] + ["X1"], "values": None},  # 9 of 10 listed expressed
              {"count": 300, "genes": [], "values": None}]                                     # not detected
    iv = transcriptome.counted_intervals(groups, uni)
    total = 10 + 90 * 0.9
    assert abs(iv["G0"][0] - 81 / total) < 1e-9 and abs(iv["G0"][1] - 1.0) < 1e-9
    assert abs(iv["G10"][0]) < 1e-9 and abs(iv["G10"][1] - 81 / total) < 1e-9 and "X1" not in iv
    groups[0]["count"] = None  # a listed group without a size: no placement
    assert transcriptome.counted_intervals(groups, uni) is None


def test_parse_binned_summary_keeps_sizes_values_and_not_detected():
    vals = _sample(0.0)
    prof = transcriptome.parse_profile(LIB, _binned_text(vals))
    assert prof["kind"] == "bins" and len(prof["bins"]) == 11
    assert prof["counts"][0] >= 90 and prof["below_count"] == 500 and len(prof["bin_values"]) >= 90
    assert prof["bin_values"][prof["bins"][0][0]] >= max(prof["bin_values"].values()) - 1e-9  # valued top group first


def test_binned_summary_with_sizes_gives_an_age_that_follows_the_profile():
    old = transcriptome.estimate(LIB, transcriptome.parse_profile(LIB, _binned_text(_sample(+1))), TISSUE)
    young = transcriptome.estimate(LIB, transcriptome.parse_profile(LIB, _binned_text(_sample(-1))), TISSUE)
    for r in (old, young):
        assert r["status"] == "ok" and r["validation_entry"] == "binned_counted" and r["input"]["counts_stated"]
        assert abs(sum(r["outputs"]["band_probability"].values()) - 1) < 0.01
        assert r["reader"].startswith("factor-Gaussian")
    assert old["outputs"]["age_estimate"] > young["outputs"]["age_estimate"]


def test_fg_read_equals_full_weights_when_every_gene_is_exact():
    sub = _m()["full"]
    rng = random.Random(4)
    x = {g: min(0.999, max(0.001, mu + rng.gauss(0, s))) for g, mu, s in zip(sub["genes"], sub["mean"], sub["sd"])}
    rd = transcriptome.fg_read(sub, {g: (v, v) for g, v in x.items()})
    lin = sub["c0"] + sum(w * (x[g] - mu) for g, w, mu in zip(sub["genes"], sub["w"], sub["mean"]))
    assert abs(rd["yhat"] - lin) < 0.05 * max(1.0, abs(lin - sub["c0"])) and rd["q"] > 0.98
    half = transcriptome.fg_read(sub, {g: (v, v) for i, (g, v) in enumerate(x.items()) if i % 2})
    wide = transcriptome.fg_read(sub, {g: (max(0, v - 0.2), min(1, v + 0.2)) for g, v in x.items()})
    assert 0 < half["q"] < rd["q"] and 0 < wide["q"] < rd["q"]  # less information, less explained variance kept
    m_full, s_full = transcriptome.fg_latent(sub, rd)
    _m_half, s_half = transcriptome.fg_latent(sub, half)
    assert s_half > s_full  # the spread widens with the information lost


def test_head_list_uses_the_list_reader_and_absent_genes_count():
    vals = _sample(+1)
    top = sorted(vals, key=lambda g: -vals[g])[:400]
    r = transcriptome.estimate(LIB, {"kind": "ranked", "ranked": top}, TISSUE)
    assert r["validation_entry"] == "ranked_top400"
    if r["status"] == "ok":  # v1.3: a ranked head is read by the linear reader fitted on top-N lists
        assert r["reader"] == "linear reader of top-400 lists" and abs(sum(r["outputs"]["band_probability"].values()) - 1) < 0.02
    else:
        assert r["reason"] == "no_skill_for_this_input"
    nb = _m()["nb"]
    assert len(nb["genes"]) == len(nb["a"]) == len(nb["b"]) == len(nb["s"]) and 0 < nb["tau"] <= 1 and len(nb["prior"]) == 6


def test_expression_vote_below_no_skill_names_no_side():
    a = {"kind": "ranked", "ranked": sorted(_sample(+1), key=lambda g: -_sample(+1)[g])[:400]}
    b = {"kind": "ranked", "ranked": sorted(_sample(-1), key=lambda g: -_sample(-1)[g])[:400]}
    out = compare.compare_transcriptomes(LIB, a, b, "lung")  # the across-tissue table: checked below the bar
    assert out["vote_check"]["pairwise_accuracy"] < transcriptome.NO_SKILL
    if out.get("status") == "ok":
        assert out["outputs"]["looks_older"] == "no_lean" and "抛硬币" in out["vote_check"]["withheld_zh"]
        assert out["signals"]["vote"].get("looks_older") == "no_lean" and "disagree_zh" not in out["signals"]
    line = assess._omics_lines({"kind": "transcriptome_pair", **out, "labels": {"A": "A", "B": "B"}}, [])[0]
    assert "vote leans" not in line and ("no lean given" in line or "not computed" in line)
