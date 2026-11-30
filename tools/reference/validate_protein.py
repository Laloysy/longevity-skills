"""Check the protein methods on public data that is not a LongevityBench source (training side; pandas).

Data: Filbin et al., Cell Rep Med 2021, MGH emergency-department COVID-19 cohort, Olink Explore 1536 NPX, day-0
samples (Mendeley Data doi 10.17632/nf853r8xsj.2, CC BY 4.0). Ages are given only in categories
(1 = 20-34, 2 = 36-49, 3 = 50-64, 4 = 65-79, 5 = 80+). No coefficient is fitted on it, but it is not an untouched
check of the scale gate: after the first runs of this script, gate thresholds in tools/lk/proteome.py were changed
with these results in view (OFFSET_SDS raised from 0.75 after 4% of the centred profiles were refused; the upper ends
of the earlier VARIANCE_RANGE and the OFFSET_BLOCK / LLR_CLEAR limits placed so that MGH profiles pass). The third-round
size window (0.5-2) and the single-outlier rule were set from the UKB SDs before this script was run again; the rerun is
reported only. Every MGH figure in
docs/omics-v1.md is therefore labelled as having taken part in choosing those thresholds; OrganAge's coefficients and
the coverage correction were not changed on it.

Not the benchmark's cohort. Per the benchmark paper (Methods, "Proteomic aging"), its proteomic items come from the
PRIDE dataset PAD000022: Olink Explore 3072 plasma of 78 healthy people aged 18-22 or 55-65. The MGH cohort is a
different deposit (Mendeley Data), a different panel (Explore 1536) and a different population (emergency-department
patients, all ages). The sample-id check below is a second line: the exclusion list's Olink ids
(longevitybench_test_individuals.json, olink_sample_ids, read from outside the repository and never printed) are
compared with the MGH ids exactly, case- and punctuation-insensitively, and with the day suffix removed; any match stops
the script. The two id families have different shapes (MGH: <number>_D<day>; the list: other prefixes or long
numbers), so the id check alone cannot prove the cohorts are disjoint; the report says so, and the cohort-level facts
above are the evidence.

Checks
  1. OrganAge (published) through the engine: as given (plate-control NPX levels: the gate should refuse an absolute age)
     and after per-protein centring within the cohort; Spearman with the age category, mean estimate per category,
     MAE against the category midpoint (categories 1-4), share of 90% intervals that overlap the category.
  2. Scale gate on four versions of every sample: as given (expect offset_levels), centred (npx_centred),
     z-scored (standardised), and a simulated UK Biobank-scale profile from the published per-protein slopes and SDs
     (npx_centred).
  3. Pairs with different age categories: the age-direction vote (CKB + UKB-PPP) and OrganAge on the difference, on the
     values as given (offsets cancel within one batch).
usage: python3 tools/reference/validate_protein.py   -> prints JSON; docs/omics-v1.md quotes it
"""
import json
import math
import os
import random
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.lk import compare, proteome  # noqa: E402
from tools.lk.library import Library  # noqa: E402

D = Path(os.path.expanduser("~/longevity-bench-eval/omics/mgh_covid"))
EXCL = Path(os.path.expanduser("~/longevity-bench-eval/splits/longevitybench_test_individuals.json"))
CAT = {1: (20, 34), 2: (36, 49), 3: (50, 64), 4: (65, 79), 5: (80, 100)}
MID = {1: 27.0, 2: 42.5, 3: 57.0, 4: 72.0}


def _norm_id(value) -> str:
    return re.sub(r"[^0-9a-z]", "", str(value).casefold())


def _shape(value) -> str:
    return re.sub(r"[0-9]+", "9", re.sub(r"[A-Za-z]+", "a", str(value)))


def exclusion_check(ids, excluded) -> dict:
    """Matches between cohort sample ids and the exclusion list's Olink ids (counts and id shapes only, never ids)."""
    ids = [str(i) for i in ids]
    excluded = [str(e) for e in excluded]
    forms = set(ids) | {re.sub(r"_D\d+$", "", i) for i in ids}
    exact = forms & set(excluded)
    normalised = {_norm_id(f) for f in forms} & {_norm_id(e) for e in excluded}
    ours, theirs = {_shape(i) for i in ids}, {_shape(e) for e in excluded}
    shared = sorted(ours & theirs)
    return {"exact": len(exact), "normalised": len(normalised), "cohort_id_shapes": sorted(ours),
            "list_id_shapes": sorted(theirs), "shared_shapes": shared,
            "note": ("id shapes differ, so the id check alone cannot show the cohorts are disjoint; the evidence is the "
                     "cohort (PRIDE PAD000022, Explore 3072, vs Mendeley MGH, Explore 1536)") if not shared else
                    "some id shapes are shared and none of those ids match"}


def load():
    a = pd.read_excel(D / "st2.xlsx", "2A-Olink-Assay", header=1)
    oid2g = dict(zip(a["OlinkID"], a["Assay"]))
    o = pd.read_excel(D / "olink.xlsx")
    c = pd.read_excel(D / "clinical.xlsx", "Subject-level metadata")
    o = o[o["Day"].astype(str) == "0"].copy()
    o["sid"] = o["Public ID"].str.replace("_D0", "").astype(int)
    check = exclusion_check(o["Public ID"].astype(str), json.loads(EXCL.read_text())["olink_sample_ids"])
    if check["exact"] or check["normalised"]:
        raise SystemExit("a sample id is on the exclusion list")
    load.exclusion_check = check
    o = o.merge(c[["Public ID", "Age cat"]].rename(columns={"Public ID": "sid"}), on="sid")
    X = o[[k for k in o.columns if str(k).startswith("OID")]].rename(columns=oid2g)
    X = X.T.groupby(level=0).mean().T
    return X, o["Age cat"].values


def main():
    lib = Library(ROOT)
    X, cat = load()
    names = {c: proteome.norm_name(lib, c) for c in X.columns}
    X = X[[c for c in X.columns if names[c]]].rename(columns=names)
    out = {"cohort": "MGH COVID-19 ED cohort (Filbin 2021), Olink Explore 1536, day 0", "n": int(len(X)),
           "exclusion_check": getattr(load, "exclusion_check", None),
           "proteins_matched": int(X.shape[1]), "age_categories": {int(k): int(v) for k, v in zip(*np.unique(cat, return_counts=True))}}
    versions = {"as_given": X, "centred": X - X.median(), "z_scored": (X - X.mean()) / X.std()}
    d = proteome._data(lib)
    rng = np.random.RandomState(0)
    sim = {}
    for k in X.columns:
        if k in d["sd"]:
            b = d["slope"].get(k, 0.0)
            sim[k] = (b, d["sd"][k])
    ages = rng.uniform(40, 70, len(X))
    S = pd.DataFrame({k: b * (ages - 57) + rng.normal(0, max(sd ** 2 - (b * 8.7) ** 2, 1e-4) ** 0.5, len(X)) for k, (b, sd) in sim.items()})
    versions["simulated_ukb_scale"] = S
    expect = {"as_given": "offset_levels", "centred": "npx_centred", "z_scored": "standardised", "simulated_ukb_scale": "npx_centred"}
    gate = {}
    for name, M in versions.items():
        got = [proteome.gate(lib, {k: float(v) for k, v in M.iloc[i].items() if v == v})["scale"] for i in range(len(M))]
        gate[name] = {"expected": expect[name], "correct": round(sum(g == expect[name] for g in got) / len(got), 3),
                      "calls": {s: got.count(s) for s in set(got)}}
    out["scale_gate"] = gate
    res = {}
    for name in ("as_given", "centred", "z_scored"):
        M = versions[name]
        est, pub, ok, inside = [], [], [], []
        for i in range(len(M)):
            r = proteome.protein_age(lib, {k: float(v) for k, v in M.iloc[i].items() if v == v})
            ok.append(r["status"])
            if r["status"] == "ok":
                est.append(r["outputs"]["age_estimate"])
                pub.append(r["outputs"]["published_prediction"])
                lo, hi = r["outputs"]["interval_90"]
                a, b = CAT[cat[i]]
                inside.append(hi >= a and lo <= b)
            else:
                est.append(None)
                pub.append(None)
                inside.append(None)
        sel = [i for i, e in enumerate(est) if e is not None]
        entry = {"status_counts": {s: ok.count(s) for s in set(ok)}}
        if sel:
            e = np.array([est[i] for i in sel])
            p = np.array([pub[i] for i in sel])
            cc = cat[sel]
            m4 = cc < 5
            entry.update({"spearman_estimate_vs_category": round(float(spearmanr(e, cc)[0]), 3),
                          "mean_estimate_by_category": {int(k): round(float(e[cc == k].mean()), 1) for k in sorted(set(cc))},
                          "mean_published_prediction_by_category": {int(k): round(float(p[cc == k].mean()), 1) for k in sorted(set(cc))},
                          "mae_vs_category_midpoint_cat1to4": round(float(np.abs(e[m4] - np.array([MID[c] for c in cc[m4]])).mean()), 1),
                          "mae_published_vs_midpoint_cat1to4": round(float(np.abs(p[m4] - np.array([MID[c] for c in cc[m4]])).mean()), 1),
                          "interval90_overlaps_category": round(float(np.mean([inside[i] for i in sel])), 3),
                          "coverage_age_sensitivity_share": r.get("coverage", {}).get("age_sensitivity_share") if r.get("status") == "ok" else None})
        res[name] = entry
    out["organage"] = res
    # pairs
    random.seed(1)
    idx = list(range(len(X)))
    pairs = []
    while len(pairs) < 600:
        i, j = random.sample(idx, 2)
        if cat[i] != cat[j]:
            pairs.append((i, j))
    for name in ("as_given", "centred"):
        M = versions[name]
        vote_ok, diff_ok, n_vote, n_diff, far_ok, far_n = 0, 0, 0, 0, 0, 0
        for i, j in pairs:
            a = {k: float(v) for k, v in M.iloc[i].items() if v == v}
            b = {k: float(v) for k, v in M.iloc[j].items() if v == v}
            truth = "A" if cat[i] > cat[j] else "B"
            v = compare.compare_age(lib, {k: (a[k], b[k]) for k in a if k in b}, "proteomics")
            if v.get("status") == "ok":
                n_vote += 1
                vote_ok += v["outputs"]["looks_older"] == truth
                if abs(cat[i] - cat[j]) >= 2:
                    far_n += 1
                    far_ok += v["outputs"]["looks_older"] == truth
            r = proteome.relative_pair(lib, a, b)
            if r:
                n_diff += 1
                diff_ok += (r["years_a_minus_b"] > 0) == (truth == "A")
        res_p = {"pairs": len(pairs), "vote_accuracy": round(vote_ok / max(n_vote, 1), 3),
                 "vote_accuracy_categories_2plus_apart": round(far_ok / max(far_n, 1), 3),
                 "organage_difference_accuracy": round(diff_ok / max(n_diff, 1), 3)}
        out.setdefault("pairs", {})[name] = res_p
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
