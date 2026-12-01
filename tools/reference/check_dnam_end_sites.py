"""How much age information a methylation profile holds when it lists only a sample's end sites.

Input form checked: for one sample, the k CpGs with the lowest and the k with the highest values on the array
(k = 100 by default), each with its beta value rounded to two decimals. Two site universes are checked, because the
form changes with the array: the whole 450K array, and only the probes of the 27K array (a 27K sample's end sites are
CpG-island promoters, many of them in published clocks).

Why this check exists: the external check written by fit_dnam_partial_age.py drew the end sites from the ~22,000
probes read of its external series, so the reference model matched a median of 1 CpG; that number says little about the
form itself. Here the end sites are drawn from complete arrays.

Test (fixed before running; the same 2-year rule the engine uses for its evidence levels): on each public whole-blood
series with complete arrays and an age spread, 5-fold cross-validation within the series (the most favourable case:
same laboratory, same processing) of a ridge regression on (a) which sites are listed, (b) the same plus the listed
values and the mean level of each end. A model for this form would be shipped only if its mean absolute error were at
least 2 years below always guessing the training folds' median age in every series checked. Across series it can only
be worse (the end levels and the tie order at the floor depend on processing), so a failure here is final.

Leakage: series and samples are checked against the held-out exclusion list (read from outside the repository).

usage: python3 tools/reference/check_dnam_end_sites.py --work <dir with GSE*.npz from fit_dnam_partial_age.py prepare>
           --hm27 <HM27 manifest .tsv.gz (probeID column)> [--write-card data/reference/dnam_partial_age_blood.json]
Needs numpy.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import time
from pathlib import Path

# small dense algebra: one BLAS thread (many threads on these sizes thrash and run ~1000x slower)
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

SERIES = {"GSE40279": "Hannum 2013, whole blood, 656 adults 19-101 (450K)",
          "GSE36054": "Alisch 2012, blood leukocytes, 132 children 1-17 (450K)"}
K = 100
FOLDS = 5
MARGIN_YEARS = 2.0
ALPHAS = np.logspace(-2, 4, 25)


def exclusion(path: Path):
    ex = json.loads(path.read_text())
    return set(ex.get("geo_series") or []), set(ex.get("geo_gsm") or [])


def hm27_ids(path: Path) -> set:
    with gzip.open(path, "rt") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        col = head.index("probeID")
        return {line.split("\t")[col] for line in fh if line.strip()}


def end_sites(m: np.ndarray, rng) -> tuple:
    """Per sample: indices of the k lowest and k highest finite values (ties broken at random) and their betas,
    rounded to two decimals as profiles are usually written."""
    sets, vals = [], []
    for r in m:
        idx = np.nonzero(np.isfinite(r))[0]
        v = r[idx] + rng.normal(0, 1e-4, len(idx))
        lo = idx[np.argpartition(v, K)[:K]]
        hi = idx[np.argpartition(-v, K)[:K]]
        beta = np.round(2.0 ** r / (1 + 2.0 ** r), 2)
        sets.append((lo, hi))
        vals.append((beta[lo], beta[hi]))
    return sets, vals


def design(sets, vals, n_sites: int):
    cols = sorted({int(c) for lo, hi in sets for c in np.concatenate([lo, hi + n_sites])})
    ci = {c: i for i, c in enumerate(cols)}
    p = len(cols)
    member = np.zeros((len(sets), p), np.float32)
    full = np.zeros((len(sets), 2 * p + 2), np.float32)
    for i, ((lo, hi), (bl, bh)) in enumerate(zip(sets, vals)):
        j = [ci[int(c)] for c in np.concatenate([lo, hi + n_sites])]
        member[i, j] = 1
        full[i, j] = 1
        full[i, [p + x for x in j]] = np.concatenate([bl, bh])
        full[i, -2], full[i, -1] = bl.mean(), bh.mean()
    return member, full, p


def ridge_fit_predict(xtr, ytr, xte):
    """Ridge with an intercept; the penalty chosen on the training fold by exact leave-one-out error."""
    # dual form (people << sites): the kernel X X' has the same nonzero spectrum as the SVD of X
    mu, ym = xtr.mean(0, dtype=np.float64), ytr.mean()
    xc = (xtr - mu).astype(np.float64)
    kern = xc @ xc.T
    ev, u = np.linalg.eigh(kern)
    ev = np.clip(ev, 0, None)
    uty = u.T @ (ytr - ym)
    best = None
    for a in ALPHAS:
        d = ev / (ev + a)
        fitted = u @ (d * uty)
        h = (u ** 2) @ d + 1.0 / len(ytr)
        loo = np.mean(((ytr - ym - fitted) / (1 - h)) ** 2)
        if best is None or loo < best[0]:
            best = (loo, a)
    a = best[1]
    dual = u @ (uty / (ev + a))   # alpha_dual = (K + a I)^-1 (y - ym)
    kte = (xte - mu).astype(np.float64) @ xc.T
    return kte @ dual + ym, float(a)


def cv(x, y, seed: int):
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(y))
    pred, base = np.zeros(len(y)), np.zeros(len(y))
    for f in range(FOLDS):
        te = order[f::FOLDS]
        tr = np.setdiff1d(order, te)
        pred[te], _ = ridge_fit_predict(x[tr], y[tr], x[te])
        base[te] = np.median(y[tr])
    return {"mae": round(float(np.mean(np.abs(pred - y))), 2), "median_guess_mae": round(float(np.mean(np.abs(base - y))), 2),
            "r": round(float(np.corrcoef(pred, y)[0, 1]), 3)}


def main():
    ap = argparse.ArgumentParser()
    root = Path.home() / "longevity-bench-eval"
    ap.add_argument("--work", type=Path, default=root / "dnam" / "work")
    ap.add_argument("--hm27", type=Path, default=root / "dnam" / "raw" / "hm27" / "HM27.hg19.manifest.tsv.gz")
    ap.add_argument("--exclusion", type=Path, default=root / "splits" / "longevitybench_test_individuals.json")
    ap.add_argument("--write-card", type=Path, help="add the result to this model card JSON as model_card.end_sites_check")
    a = ap.parse_args()
    t0 = time.time()
    ex_series, ex_gsm = exclusion(a.exclusion)
    hm = hm27_ids(a.hm27)
    out = {"form": f"the {K} lowest and {K} highest CpGs of one sample, betas rounded to two decimals",
           "test": f"{FOLDS}-fold cross-validation within each series (most favourable case), ridge regression; "
                   f"a model is shipped only if its error is at least {MARGIN_YEARS:g} years below always guessing the training "
                   "folds' median age in every series (rule fixed before running)",
           "series": {}, "leak_check": {"exclusion_series": len(ex_series), "exclusion_samples": len(ex_gsm)}}
    passed = True
    for g, what in SERIES.items():
        if g in ex_series:
            raise SystemExit(f"{g} is on the exclusion list")
        z = np.load(a.work / f"{g}.npz")
        hits = sorted(set(map(str, z["samples"])) & ex_gsm)
        if hits:
            raise SystemExit(f"{g}: {len(hits)} samples on the exclusion list")
        cpgs, m, y = z["cpgs"], z["m"], z["ages"].astype(float)
        res = {"what": what, "people": int(len(y)), "age_range": [float(y.min()), float(y.max())], "on_exclusion_list": 0}
        for uni, keep in (("whole_450k_array", np.ones(len(cpgs), bool)), ("27k_probes_only", np.array([str(c) in hm for c in cpgs]))):
            sub = m[:, keep]
            sets, vals = end_sites(sub, np.random.default_rng(0))
            member, full, p = design(sets, vals, sub.shape[1])
            r = {"sites_on_array": int(sub.shape[1]), "distinct_sites_listed": p,
                 "listed_sites": cv(member, y, 1), "listed_sites_values_and_levels": cv(full, y, 1)}
            for key in ("listed_sites", "listed_sites_values_and_levels"):
                if r[key]["median_guess_mae"] - r[key]["mae"] < MARGIN_YEARS:
                    r[key]["passes"] = False
                else:
                    r[key]["passes"] = True
            passed = passed and all(r[k]["passes"] for k in ("listed_sites", "listed_sites_values_and_levels"))
            res[uni] = r
            print(g, uni, json.dumps(r), flush=True)
        out["series"][g] = res
    out["passes"] = passed
    out["conclusion"] = ("no model for this form: even within one series the error is not "
                         f"{MARGIN_YEARS:g} years below guessing the median" if not passed else "a model may be fitted")
    out["seconds"] = round(time.time() - t0)
    (a.work / "end_sites_check.json").write_text(json.dumps(out, indent=1))
    if a.write_card:
        meta = json.loads(a.write_card.read_text())
        meta["model_card"]["end_sites_check"] = {k: v for k, v in out.items() if k != "seconds"}
        a.write_card.write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"passes": passed, "seconds": out["seconds"]}))


if __name__ == "__main__":
    main()
