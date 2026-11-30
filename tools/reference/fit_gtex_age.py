"""Age-band models for bulk RNA-seq, one per GTEx tissue, fitted on GTEx v10 public gene TPM (training side; numpy).

Data (public, no access application): GTEx v10 gene TPM by tissue (gs://adult-gtex/bulk-gex/v10/rna-seq/tpms-by-tissue/)
and the public subject phenotypes (10-year age band, sex). Every sample of the donors listed in the exclusion file
(LongevityBench GTEx test donors, `gtex_donors`) is dropped before anything is computed; the list is read from
outside the repository and never copied into it.

Features are within-sample ranks, so the model takes any of: full gene -> expression, expression bins, or an ordered
top-N gene list.
  full model   f_g = percentile of log1p TPM of gene g among the tissue's expressed genes (median TPM >= 0.5)
  top-N model  h_g = 1 - (position - 1) / N when gene g is among the N most expressed genes, else 0 (N in TOPN)
Each model is a ridge regression of the age-band midpoint on the K genes most correlated with age in the training
data; its output is mapped to an age distribution by an interval-censored normal calibration
(true age ~ N(a + b * yhat, s^2), observed as its 10-year band), fitted on out-of-fold predictions.
Validation: 5-fold cross-validation grouped by donor; the calibration inside each fold is fitted on inner
out-of-fold predictions of the training part only.

usage: python3 tools/reference/fit_gtex_age.py [--tissues whole_blood,muscle_skeletal] [--jobs 6]
writes data/reference/gtex_tx_age_models.json.gz and data/reference/gtex_tx_age_validation.json
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # one BLAS thread per process; tissues run in parallel processes
os.environ.setdefault("OMP_NUM_THREADS", "1")
import argparse
import gzip
import json
import math
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm, rankdata, spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hgnc_map import HGNC_Map  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OMICS = Path(os.environ.get("LONGEVITY_OMICS", os.path.expanduser("~/longevity-bench-eval/omics")))
GTEX = OMICS / "gtex"
EXCLUDE = Path(os.path.expanduser("~/longevity-bench-eval/splits/longevitybench_test_individuals.json"))
OUT = ROOT / "data" / "reference"
BANDS = [(20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 80)]
MID = {f"{lo}-{hi - 1}": lo + 5 for lo, hi in BANDS}
TOPN = [50, 100, 200, 400, 1000]
BINS = [3, 5, 10, 20]  # equal-count expression bins (within-sample percentile bins)
K_FULL, K_TOP = 1000, 500
MIN_SAMPLES = 60
GROUPS = {  # pooled models for GTEx broad tissue types with several sites (cell lines excluded)
    "adipose": ["adipose_subcutaneous", "adipose_visceral_omentum"],
    "artery": ["artery_aorta", "artery_coronary", "artery_tibial"],
    "brain": None,  # every brain_* file
    "colon": ["colon_sigmoid", "colon_transverse"],
    "esophagus": ["esophagus_gastroesophageal_junction", "esophagus_mucosa", "esophagus_muscularis"],
    "heart": ["heart_atrial_appendage", "heart_left_ventricle"],
    "skin": ["skin_not_sun_exposed_suprapubic", "skin_sun_exposed_lower_leg"],
    "kidney": ["kidney_cortex", "kidney_medulla"],
    "cervix": ["cervix_ectocervix", "cervix_endocervix"],
}


def excluded_donors():
    d = json.loads(EXCLUDE.read_text())
    donors = set(d["gtex_donors"])
    donors |= {"-".join(s.split("-")[:2]) for s in d.get("gtex_samples", [])}
    return donors


def phenotypes():
    p = pd.read_csv(GTEX / "meta" / "GTEx_Analysis_v10_Annotations_SubjectPhenotypesDS.txt", sep="\t")
    return dict(zip(p["SUBJID"], p["AGE"])), dict(zip(p["SUBJID"], p["SEX"]))


def read_tissue(key, hgnc):
    """symbol x sample TPM (float32), sample ids."""
    path = GTEX / "tpm" / f"gene_tpm_v10_{key}.gct.gz"
    d = pd.read_csv(path, sep="\t", skiprows=2)
    sym = [hgnc.symbol(desc, ens) for ens, desc in zip(d["Name"], d["Description"])]
    d = d.drop(columns=["Name", "Description"]).astype(np.float32)
    d.index = sym
    d = d[d.index.notna()]
    d = d.groupby(level=0).sum()
    return d


def load(keys, hgnc, ages, drop):
    frames = []
    for k in keys:
        d = read_tissue(k, hgnc)
        frames.append(d)
    d = pd.concat(frames, axis=1, join="inner") if len(frames) > 1 else frames[0]
    donors = ["-".join(c.split("-")[:2]) for c in d.columns]
    keep = [i for i, dn in enumerate(donors) if dn not in drop and ages.get(dn) in MID]
    n_dropped = sum(1 for dn in donors if dn in drop)
    d = d.iloc[:, keep]
    donors = [donors[i] for i in keep]
    y = np.array([MID[ages[dn]] for dn in donors], dtype=float)
    return d, donors, y, n_dropped


def percentiles(mat):
    """rank within each column (sample) -> (rank - 0.5) / n, rows = genes."""
    r = rankdata(mat, axis=0)
    return ((r - 0.5) / mat.shape[0]).astype(np.float32)


def topn_features(tpm, n):
    """samples x genes matrix of 1 - (pos-1)/n for the top-n genes of each sample (order among all genes)."""
    order = np.argsort(-tpm, axis=0, kind="stable")[:n]  # n x samples
    out = np.zeros((tpm.shape[1], tpm.shape[0]), dtype=np.float32)
    for s in range(tpm.shape[1]):
        out[s, order[:, s]] = 1.0 - np.arange(n) / n
    return out


def ridge_fit(X, y, alphas=(0.3, 1, 3, 10, 30, 100, 300, 1000, 3000, 10000, 30000)):
    """standardised ridge, alpha by generalised cross-validation. returns w (raw scale), mean, c0, alpha."""
    mu = X.mean(0)
    sd = X.std(0)
    sd[sd < 1e-6] = 1.0
    Z = ((X - mu) / sd).astype(np.float64)
    yc = y - y.mean()
    n, p = Z.shape
    primal = n > p
    ev, U = np.linalg.eigh(Z.T @ Z if primal else Z @ Z.T)
    ev = np.clip(ev, 0, None)
    Uy = U.T @ (Z.T @ yc) if primal else U.T @ yc
    best = None
    for a in alphas:
        h = ev / (ev + a)
        if primal:
            beta = U @ (Uy / (ev + a))
            fit = Z @ beta
        else:
            fit = U @ (h * Uy)
        gcv = np.mean((yc - fit) ** 2) / (1 - h.sum() / n) ** 2
        if best is None or gcv < best[0]:
            best = (gcv, a)
    a = best[1]
    beta = U @ (Uy / (ev + a)) if primal else Z.T @ (U @ (Uy / (ev + a)))
    return beta / sd, mu, float(y.mean()), a


def select(X, y, k):
    Xc = X - X.mean(0)
    yc = y - y.mean()
    den = np.sqrt((Xc ** 2).sum(0)) * math.sqrt((yc ** 2).sum()) + 1e-12
    r = (Xc.T @ yc) / den
    return np.argsort(-np.abs(r))[:k]


def fit_model(X, y, k):
    idx = select(X, y, k)
    w, mu, c0, a = ridge_fit(X[:, idx], y)
    return {"idx": idx, "w": w, "mu": mu, "c0": c0, "alpha": a}


def predict(m, X):
    return m["c0"] + (X[:, m["idx"]] - m["mu"]) @ m["w"]


def calibrate(yhat, y):
    """MLE of (a, b, s): true age ~ N(a + b yhat, s), observed in its 10-year band."""
    lo = y - 5.0
    hi = y + 5.0
    lo = np.where(lo <= 20, -np.inf, lo)
    hi = np.where(hi >= 80, np.inf, hi)  # GTEx tops out at 79; keep the last band open so the tails are not cut

    def nll(t):
        a, b, ls = t
        s = math.exp(ls)
        m = a + b * yhat
        p = norm.cdf((hi - m) / s) - norm.cdf((lo - m) / s)
        return -np.sum(np.log(np.clip(p, 1e-12, None)))

    x0 = [0.0, 1.0, math.log(max(np.std(y - yhat), 3.0))]
    r = minimize(nll, x0, method="Nelder-Mead", options={"maxiter": 2000, "xatol": 1e-4, "fatol": 1e-6})
    a, b, ls = r.x
    return {"a": float(a), "b": float(b), "s": float(math.exp(ls))}


def band_probs(cal, yhat):
    m = cal["a"] + cal["b"] * yhat
    edges = [-np.inf, 30, 40, 50, 60, 70, np.inf]
    cdf = np.stack([norm.cdf((e - m) / cal["s"]) for e in edges], 1)
    return np.diff(cdf, axis=1), np.clip(m, 20, 79.9)


def folds(donors, k, seed):
    u = sorted(set(donors))
    rng = np.random.RandomState(seed)
    rng.shuffle(u)
    f = {d: i % k for i, d in enumerate(u)}
    return np.array([f[d] for d in donors])


def oof(X, y, donors, k, kfeat, seed=0):
    fo = folds(donors, k, seed)
    pred = np.zeros(len(y))
    for i in range(k):
        tr, te = fo != i, fo == i
        m = fit_model(X[tr], y[tr], kfeat)
        pred[te] = predict(m, X[te])
    return pred


def evaluate(X, y, donors, kfeat, seed=1):
    """outer 5-fold by donor; calibration from inner 4-fold OOF of the training part."""
    fo = folds(donors, 5, seed)
    P = np.zeros((len(y), 6))
    M = np.zeros(len(y))
    for i in range(5):
        tr, te = fo != i, fo == i
        dtr = [d for d, t in zip(donors, tr) if t]
        inner = oof(X[tr], y[tr], dtr, 4, kfeat, seed + 10 + i)
        cal = calibrate(inner, y[tr])
        m = fit_model(X[tr], y[tr], kfeat)
        p, mean = band_probs(cal, predict(m, X[te]))
        P[te], M[te] = p, mean
    return metrics(P, M, y, donors)


def metrics(P, M, y, donors, rng_seed=7):
    band = np.array([int((v - 25) // 10) for v in y])
    pick = P.argmax(1)
    out = {"n_samples": int(len(y)), "n_donors": int(len(set(donors))),
           "band_accuracy": round(float((pick == band).mean()), 3),
           "within_one_band": round(float((np.abs(pick - band) <= 1).mean()), 3),
           "mae_years_vs_band_midpoint": round(float(np.abs(M - y).mean()), 2),
           "spearman": round(float(spearmanr(M, y)[0]), 3),
           "mean_prob_true_band": round(float(P[np.arange(len(y)), band].mean()), 3),
           "majority_band_rate": round(float(np.bincount(band, minlength=6).max() / len(y)), 3)}
    rng = np.random.RandomState(rng_seed)
    n = len(y)
    a = rng.randint(0, n, 20000)
    b = rng.randint(0, n, 20000)
    ok = (band[a] != band[b]) & (np.array(donors)[a] != np.array(donors)[b])
    a, b = a[ok], b[ok]
    out["pairwise_accuracy"] = round(float(((M[a] > M[b]) == (y[a] > y[b])).mean()), 3)
    gap2 = np.abs(band[a] - band[b]) >= 2
    out["pairwise_accuracy_bands_2plus_apart"] = round(float(((M[a] > M[b]) == (y[a] > y[b]))[gap2].mean()), 3)
    out["n_pairs_scored"] = int(len(a))
    return out


def reference_cdf(L):
    """typical within-sample distribution of log1p TPM over the expressed genes: 101 quantiles (mean over samples)."""
    q = np.quantile(L, np.linspace(0, 1, 101), axis=0).mean(1)
    return [round(float(v), 4) for v in q]


def build(name, keys, hgnc, ages, drop, do_eval=True):
    t0 = time.time()
    tpm, donors, y, n_dropped = load(keys, hgnc, ages, drop)
    if tpm.shape[1] < MIN_SAMPLES:
        return name, None, {"skipped": f"only {tpm.shape[1]} training samples"}
    genes_all = np.array(tpm.index)
    T = tpm.values  # genes x samples
    expressed = np.median(T, axis=1) >= 0.5
    U = genes_all[expressed]
    L = np.log1p(T[expressed])
    F = percentiles(L).T  # samples x |U|
    val = {"samples_used": int(len(y)), "donors_used": int(len(set(donors))), "samples_of_excluded_donors_dropped": n_dropped,
           "expressed_genes": int(len(U)), "band_counts": {b: int((y == v).sum()) for b, v in MID.items()}}
    model = {"tissue": name, "gtex_files": keys, "universe": [str(g) for g in U], "ref_cdf_log1p_tpm": reference_cdf(L)}
    if do_eval:
        val["full"] = evaluate(F, y, donors, K_FULL)
        val["full_half_of_genes_missing"] = evaluate_masked(F, y, donors, K_FULL, 0.5)
    m = fit_model(F, y, K_FULL)
    cal = calibrate(oof(F, y, donors, 5, K_FULL, 3), y)
    model["full"] = {"genes": [str(U[i]) for i in m["idx"]], "mean": [round(float(v), 5) for v in m["mu"]],
                     "w": [float(f"{v:.5g}") for v in m["w"]], "c0": round(m["c0"], 4), "ridge_alpha": m["alpha"], "calibration": cal}
    model["topn"] = {}
    for n in TOPN:
        H = topn_features(T, n)  # over all mapped genes
        seen = (H > 0).mean(0) >= 0.02
        cols = np.where(seen)[0]
        Hs = H[:, cols]
        kk = min(K_TOP, len(cols))
        if do_eval:
            val[f"top{n}"] = evaluate(Hs, y, donors, kk)
        mt = fit_model(Hs, y, kk)
        calt = calibrate(oof(Hs, y, donors, 5, kk, 3), y)
        model["topn"][str(n)] = {"genes": [str(genes_all[cols[i]]) for i in mt["idx"]], "mean": [round(float(v), 5) for v in mt["mu"]],
                                 "w": [float(f"{v:.5g}") for v in mt["w"]], "c0": round(mt["c0"], 4), "calibration": calt}
    # binned input: models on percentiles quantised to nb equal-count bins (value = bin midpoint)
    model["bins"] = {}
    for nb in BINS:
        Fb = ((np.floor(F * nb) + 0.5) / nb).astype(np.float32)
        if do_eval:
            val[f"bins{nb}"] = evaluate(Fb, y, donors, K_FULL)
        mb = fit_model(Fb, y, K_FULL)
        calb = calibrate(oof(Fb, y, donors, 5, K_FULL, 3), y)
        model["bins"][str(nb)] = {"genes": [str(U[i]) for i in mb["idx"]], "mean": [round(float(v), 5) for v in mb["mu"]],
                                  "w": [float(f"{v:.5g}") for v in mb["w"]], "c0": round(mb["c0"], 4), "calibration": calb}
    val["seconds"] = round(time.time() - t0, 1)
    print(f"{name}: n={len(y)} {json.dumps({k: v for k, v in val.items() if k in ('full', 'top400')})} {val['seconds']}s", file=sys.stderr, flush=True)
    return name, model, val


def evaluate_masked(X, y, donors, kfeat, keep_frac, seed=1):
    """the full model on held-out samples where only a random keep_frac of the genes was given (the rest = training mean)."""
    fo = folds(donors, 5, seed)
    rng = np.random.RandomState(seed + 99)
    P = np.zeros((len(y), 6))
    M = np.zeros(len(y))
    for i in range(5):
        tr, te = fo != i, fo == i
        dtr = [d for d, t in zip(donors, tr) if t]
        cal = calibrate(oof(X[tr], y[tr], dtr, 4, kfeat, seed + 10 + i), y[tr])
        m = fit_model(X[tr], y[tr], kfeat)
        Xt = X[te][:, m["idx"]].copy()
        mask = rng.rand(*Xt.shape) > keep_frac
        Xt[mask] = np.broadcast_to(m["mu"], Xt.shape)[mask]
        p, mean = band_probs(cal, m["c0"] + (Xt - m["mu"]) @ m["w"])
        P[te], M[te] = p, mean
    return metrics(P, M, y, donors)


def slug_files():
    return sorted(re.sub(r"^gene_tpm_v10_|\.gct\.gz$", "", p.name) for p in (GTEX / "tpm").glob("gene_tpm_v10_*.gct.gz"))


def job(args):
    name, keys, do_eval = args
    hgnc = HGNC_Map()
    ages, _ = phenotypes()
    return build(name, keys, hgnc, ages, excluded_donors(), do_eval)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tissues")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--no-eval", action="store_true")
    a = ap.parse_args()
    files = slug_files()
    todo = [(k, [k]) for k in files]
    for g, members in GROUPS.items():
        mem = [f for f in files if f.startswith("brain_")] if members is None else [m for m in members if m in files]
        if len(mem) >= 2:
            todo.append((g, mem))
    if a.tissues:
        want = set(a.tissues.split(","))
        todo = [t for t in todo if t[0] in want]
    t0 = time.time()
    models, vals = {}, {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for name, model, val in ex.map(job, [(n, k, not a.no_eval) for n, k in todo]):
            vals[name] = val
            if model:
                models[name] = model
    meta = {"schema": "longevity-gtex-tx-age/1", "trained_on": "GTEx v10 gene TPM (public), subject phenotypes AGE (10-year bands)",
            "excluded": "all samples of the LongevityBench GTEx test donors (exclusion list read from outside the repository)",
            "features": {"full": "within-sample percentile of log1p TPM among the tissue's expressed genes",
                         "topn": "1 - (position-1)/N for the N most expressed genes"},
            "k_full": K_FULL, "k_top": K_TOP, "topn": TOPN, "bands": list(MID),
            "tier": "library_reference", "provenance": "same_source_different_individuals"}
    OUT.mkdir(parents=True, exist_ok=True)
    out_models = OUT / "gtex_tx_age_models.json.gz"
    if a.tissues and out_models.is_file():  # partial refit: merge into the existing file
        old = json.loads(gzip.open(out_models, "rt").read())
        old["models"].update(models)
        models = old["models"]
        oldv = json.loads((OUT / "gtex_tx_age_validation.json").read_text())
        oldv["tissues"].update(vals)
        vals = oldv["tissues"]
    with gzip.open(out_models, "wt", encoding="utf-8") as fh:
        json.dump({**meta, "models": models}, fh, separators=(",", ":"))
    (OUT / "gtex_tx_age_validation.json").write_text(json.dumps({**meta, "tissues": vals, "wall_seconds": round(time.time() - t0)},
                                                                indent=1, ensure_ascii=False) + "\n")
    print(f"done {len(models)} models in {time.time() - t0:.0f}s; {out_models} {out_models.stat().st_size} bytes", file=sys.stderr)


if __name__ == "__main__":
    main()
