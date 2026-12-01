"""Age-band models for bulk RNA-seq, one per GTEx tissue, fitted on GTEx v10 public gene TPM (training side; numpy).

Data (public, no access application): GTEx v10 gene TPM by tissue (gs://adult-gtex/bulk-gex/v10/rna-seq/tpms-by-tissue/)
and the public subject phenotypes (10-year age band, sex). Every sample of the donors listed in the exclusion file
(LongevityBench GTEx test donors, `gtex_donors`) is dropped before anything is computed; the list is read from
outside the repository and never copied into it.

One model per tissue, on the complete expression profile only:
  f_g = percentile of log1p TPM of gene g among the tissue's expressed genes (median TPM >= 0.5)
Partial inputs (only some genes, expression bins, an ordered gene list) are not given models of their own: at inference
they are mapped onto this model by the general partial-rank method of tools/lk/transcriptome.py (`rank_matched`: the
order of the given genes, mapped to the percentile scale by a monotone curve fitted on the model genes present; genes
not given enter at their training mean). The cross-validation below scores the full model on such inputs built from the
held-out samples (an ordered list of the 100 / 400 / 1000 most expressed genes, 5 or 10 equal-count expression bins,
half of the genes at random), through the same functions the engine uses.
The model is a ridge regression of the age-band midpoint on the K genes most correlated with age in the training
data; its output is mapped to an age distribution by an interval-censored normal calibration
(true age ~ N(a + b * yhat, s^2), observed as its 10-year band), fitted on out-of-fold predictions.
Validation: 5-fold cross-validation grouped by donor; the calibration inside each fold is fitted on inner
out-of-fold predictions of the training part only. Earlier versions also fitted separate top-N list and binned models;
they were removed from the product (docs/omics-v1.md has the before/after comparison).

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
sys.path.insert(0, str(ROOT))
from tools.lk.transcriptome import counted_intervals, partial_intervals, value_intervals  # noqa: E402  (the engine's own input mapping)
OMICS = Path(os.environ.get("LONGEVITY_OMICS", os.path.expanduser("~/longevity-bench-eval/omics")))
GTEX = OMICS / "gtex"
EXCLUDE = Path(os.path.expanduser("~/longevity-bench-eval/splits/longevitybench_test_individuals.json"))
OUT = ROOT / "data" / "reference"
BANDS = [(20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 80)]
MID = {f"{lo}-{hi - 1}": lo + 5 for lo, hi in BANDS}
LISTS = [100, 400, 1000]  # partial-input checks: ordered lists of the N most expressed genes
BINS = [5, 10]            # partial-input checks: equal-count expression bins over the expressed genes
K_FULL = 1000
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


R_FACTORS = 60    # factors of the gene covariance (fixed beforehand on one development tissue, muscle_skeletal)
LAMBDA = 1.0      # ridge added to the diagonal of the standardised gene covariance (same)
K_NB = 3000       # genes of the per-gene likelihood reader (head-of-order lists)
TAUS = [0.3, 0.2, 0.1, 0.05, 0.03, 0.02, 0.01, 0.005, 0.002, 0.001]
KEPT = [50, 20, 10]   # partial-input checks: this percent of the expressed genes given with values, no scale
BINNED = (20, 400, 200)  # partial-input check: 20 equal-count bins over detected genes with stated sizes, 200 listed each,
                         # the 400 most expressed with values, the number not detected
AGES = np.arange(20.5, 80, 1.0)
BAND_OF_AGE = np.clip(((AGES - 20) // 10).astype(int), 0, 5)


def select(X, y, k):
    Xc = X - X.mean(0)
    yc = y - y.mean()
    den = np.sqrt((Xc ** 2).sum(0)) * math.sqrt((yc ** 2).sum()) + 1e-12
    r = (Xc.T @ yc) / den
    return np.argsort(-np.abs(r))[:k]


def fg_fit(X, y, k=K_FULL, r=R_FACTORS, lam=LAMBDA):
    """Joint Gaussian of standardised features and age: feature covariance W W' + D (probabilistic PCA, r factors),
    covariances with age c. The engine (transcriptome.fg_read) predicts age from any subset of the genes."""
    idx = select(X, y, k)
    Xs = X[:, idx]
    mu = Xs.mean(0)
    sd = Xs.std(0)
    sd[sd < 1e-6] = 1e-6
    Z = (Xs - mu) / sd
    n = len(y)
    ym = float(y.mean())
    yc = y - ym
    _, S, Vt = np.linalg.svd(Z, full_matrices=False)
    ev = S ** 2 / n
    noise = float(ev[r:].mean()) if len(ev) > r else 0.0
    W = Vt[:r].T * np.sqrt(np.clip(ev[:r] - noise, 0, None))
    D = np.clip(1.0 - (W ** 2).sum(1), 0.05, None)
    c = Z.T @ yc / n
    m = {"idx": idx, "mu": mu, "sd": sd, "W": W, "D": D, "c": c, "ym": ym, "vy": float(yc.var()), "lam": lam}
    beta = _fg_beta(m, np.ones(len(idx), bool), np.zeros(len(idx)))
    m["full_explained"] = float(c @ beta)
    m["w"] = beta / sd  # weights on the raw percentiles when every model gene is given exactly
    return m


def _fg_beta(m, ok, e):
    W = m["W"][ok]
    Di = 1.0 / (m["D"][ok] + e[ok] + m["lam"])
    A = np.eye(W.shape[1]) + (W.T * Di) @ W
    t = Di * m["c"][ok]
    return t - Di * (W @ np.linalg.solve(A, W.T @ t))


def fg_full(m, X):
    """predictions for complete profiles (every model gene exact)."""
    return m["ym"] + (X[:, m["idx"]] - m["mu"]) @ m["w"]


def tn_moments(lo, hi, mu, s):
    """numpy mirror of transcriptome._tn."""
    exact = (hi - lo) < 1e-9
    hi2 = np.where(exact, lo + 1e-9, hi)
    a, b = (lo - mu) / s, (hi2 - mu) / s
    zr = norm.cdf(b) - norm.cdf(a)
    z = np.clip(zr, 1e-12, None)
    pa, pb = norm.pdf(a), norm.pdf(b)
    m = mu + s * (pa - pb) / z
    v = s * s * (1 + (a * pa - b * pb) / z - ((pa - pb) / z) ** 2)
    far = zr < 1e-10
    m = np.where(far, np.where(a > 0, lo, hi2), np.clip(m, lo, hi2))
    v = np.where(far, 0.0, np.clip(v, 0, (hi2 - lo) ** 2 / 4))
    return np.where(exact, lo, m), np.where(exact, 0.0, v)


def fg_partial(m, iv, genes):
    """(yhat, q) for one sample given as {gene: (lo, hi)} (numpy mirror of transcriptome.fg_read)."""
    lo = np.full(len(genes), np.nan)
    hi = lo.copy()
    for t, g in enumerate(genes):
        v = iv.get(g)
        if v is not None:
            lo[t], hi[t] = v
    ok = ~np.isnan(lo)
    if not ok.any():
        return m["ym"], 0.0
    x, v = tn_moments(lo[ok], hi[ok], m["mu"][ok], m["sd"][ok])
    e = np.zeros(len(genes))
    e[ok] = v / m["sd"][ok] ** 2
    z = (x - m["mu"][ok]) / m["sd"][ok]
    beta = _fg_beta(m, ok, e)
    return m["ym"] + float(beta @ z), min(1.0, max(0.0, float(m["c"][ok] @ beta) / m["full_explained"]))


def fg_latent(cal, vy, yhat, q):
    return cal["a"] + cal["b"] * yhat, math.sqrt(cal["s"] ** 2 + (1 - q) * max(vy - cal["s"] ** 2, 0.0))


def nb_fit(X, y, k=K_NB):
    idx = select(X, y, k)
    A = np.vstack([np.ones_like(y), y]).T
    coef, _, _, _ = np.linalg.lstsq(A, X[:, idx], rcond=None)
    s = (X[:, idx] - A @ coef).std(0) + 1e-4
    return {"idx": idx, "a": coef[0], "b": coef[1], "s": s}


def nb_loglik(m, genes, iv, absent):
    """summed per-gene log-likelihood over AGES (numpy mirror of transcriptome.nb_read before tempering)."""
    lo = np.full(len(genes), np.nan)
    hi = lo.copy()
    for t, g in enumerate(genes):
        v = iv.get(g, absent)
        if v is not None:
            lo[t], hi[t] = v
    ok = ~np.isnan(lo)
    mu = m["a"][ok][None, :] + m["b"][ok][None, :] * AGES[:, None]
    s = m["s"][ok][None, :]
    l, h = lo[ok][None, :], hi[ok][None, :]
    exact = (h - l) < 1e-9
    up = np.where(h >= 1.0, 1.0, norm.cdf((h - mu) / s))
    dn = np.where(l <= 0.0, 0.0, norm.cdf((l - mu) / s))
    p = np.where(exact, norm.logpdf((l - mu) / s) - np.log(s), np.log(np.clip(up - dn, 1e-300, None)))
    return p.sum(1)


def nb_post(ll, tau, prior):
    lp = tau * ll + np.log(np.clip(prior[BAND_OF_AGE], 1e-9, None))
    lp -= lp.max()
    p = np.exp(lp)
    return p / p.sum()


def grid_probs(post):
    P = np.array([post[BAND_OF_AGE == b].sum() for b in range(6)])
    mean = float((post * AGES).sum())
    return P, mean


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


def normal_band_probs(m, s):
    """band probabilities of N(m, s^2) truncated to 20-80 (as transcriptome._band_probs)."""
    m = min(95.0, max(5.0, m))
    edges = [20, 30, 40, 50, 60, 70, 80]
    cdf = np.array([norm.cdf((e - m) / s) for e in edges])
    P = np.diff(cdf) / max(cdf[-1] - cdf[0], 1e-9)
    a, b = (20 - m) / s, (80 - m) / s
    mean = m + s * (norm.pdf(a) - norm.pdf(b)) / max(cdf[-1] - cdf[0], 1e-9)
    return P, float(mean)


def folds(donors, k, seed):
    u = sorted(set(donors))
    rng = np.random.RandomState(seed)
    rng.shuffle(u)
    f = {d: i % k for i, d in enumerate(u)}
    return np.array([f[d] for d in donors])


def fg_calibration(X, y, donors, k, seed):
    """calibration of the factor-Gaussian model on k-fold out-of-fold predictions of complete profiles."""
    fo = folds(donors, k, seed)
    pred = np.zeros(len(y))
    for i in range(k):
        m = fg_fit(X[fo != i], y[fo != i])
        pred[fo == i] = fg_full(m, X[fo == i])
    return calibrate(pred, y)


def head_list(tpm_all, genes_all, n):
    order = np.argsort(-tpm_all, kind="stable")[:n]
    return {str(genes_all[j]): float(n - k) for k, j in enumerate(order)}


def nb_tau(X, y, donors, T, genes_all, U, uset, k, seed, fg_sub_fn):
    """temperature of the per-gene likelihood: the TAUS value with the lowest out-of-fold band log loss on head-of-order
    lists (the LISTS sizes) of held-out training donors."""
    fo = folds(donors, k, seed)
    band = np.array([int((v - 25) // 10) for v in y])
    lls, prs, ys = [], [], []
    for i in range(k):
        tr, te = fo != i, fo == i
        nb = nb_fit(X[tr], y[tr])
        sub = fg_sub_fn(X[tr], y[tr])
        genes = [str(U[j]) for j in nb["idx"]]
        prior = np.bincount(band[tr], minlength=6) / tr.sum()
        for s_ in np.where(te)[0]:
            for n in LISTS:
                iv, absent = partial_intervals(head_list(T[:, s_], genes_all, n), sub, complete=False, universe=uset)
                if absent is None:
                    continue
                lls.append(nb_loglik(nb, genes, iv, absent))
                prs.append(prior)
                ys.append(band[s_])
    best = None
    for tau in TAUS:
        loss = -np.mean([np.log(max(grid_probs(nb_post(l, tau, p))[0][b], 1e-9)) for l, p, b in zip(lls, prs, ys)])
        if best is None or loss < best[0]:
            best = (loss, tau)
    return best[1]


def sim_binned(tpm_all, rng, nb=BINNED[0], top=BINNED[1], listed=BINNED[2]):
    """a binned summary of one sample: the `top` most expressed with values, `nb` equal-count bins over the other
    detected genes with their sizes and `listed` genes of each named, and the number of genes not detected."""
    det = np.where(tpm_all > 0)[0]
    order = det[np.argsort(-tpm_all[det], kind="stable")]
    groups = [{"count": int(min(top, len(order))), "genes": list(order[:top]), "values": {j: float(tpm_all[j]) for j in order[:top]}}]
    rest = order[top:]
    edges = np.linspace(0, len(rest), nb + 1).astype(int)
    for i in range(nb):
        g = rest[edges[i]:edges[i + 1]]
        if len(g):
            pick = rng.choice(len(g), min(listed, len(g)), replace=False)
            groups.append({"count": int(len(g)), "genes": list(g[pick]), "values": None})
    groups.append({"count": int((tpm_all <= 0).sum()), "genes": [], "values": None})
    return groups


def sub_for_engine(m, U):
    return {"genes": [str(U[j]) for j in m["idx"]], "mean": [float(v) for v in m["mu"]], "sd": [float(v) for v in m["sd"]]}


def evaluate(X, y, donors, T, genes_all, U, seed=1):
    """outer 5-fold by donor. Inside each fold, on the training part only: the factor-Gaussian model and its
    calibration (inner 4-fold), the per-gene likelihood reader and its temperature (inner 4-fold). Each held-out
    sample is then scored in every input form, the intervals built by the engine's own functions."""
    fo = folds(donors, 5, seed)
    uset = set(str(u) for u in U)
    forms = (["full"] + [f"kept{p}" for p in KEPT] + [f"bins{nb}" for nb in BINS] + ["binned_counted"]
             + [f"ranked_top{n}" for n in LISTS])
    P = {f: np.zeros((len(y), 6)) for f in forms}
    M = {f: np.zeros(len(y)) for f in forms}
    band = np.array([int((v - 25) // 10) for v in y])
    rng = np.random.RandomState(seed + 5)
    taus = []
    for i in range(5):
        tr, te = fo != i, fo == i
        dtr = [d for d, t in zip(donors, tr) if t]
        cal = fg_calibration(X[tr], y[tr], dtr, 4, seed + 10 + i)
        m = fg_fit(X[tr], y[tr])
        sub = sub_for_engine(m, U)
        mod = {"universe": [str(u) for u in U], "ref_cdf_log1p_tpm": [0.0, 1.0], "full": sub}
        tau = nb_tau(X[tr], y[tr], dtr, T[:, tr], genes_all, U, uset, 4, seed + 20 + i,
                     lambda Xa, ya: sub_for_engine(fg_fit(Xa, ya), U))
        taus.append(tau)
        nb = nb_fit(X[tr], y[tr])
        nb_genes = [str(U[j]) for j in nb["idx"]]
        prior = np.bincount(band[tr], minlength=6) / tr.sum()
        vy = m["vy"]
        for s_ in np.where(te)[0]:
            x = X[s_]
            for f in forms:
                absent = None
                if f == "full":
                    iv = {sub["genes"][t]: (float(x[j]), float(x[j])) for t, j in enumerate(m["idx"])}
                elif f.startswith("kept"):
                    keep = rng.rand(len(U)) < int(f[4:]) / 100
                    upos_vals = np.log1p(T[UIDX, s_])
                    vals = {str(U[j]): float(upos_vals[j]) for j in np.where(keep)[0]}
                    iv, _how, _c = value_intervals(vals, mod, None)
                elif f.startswith("bins"):
                    nbins = int(f[4:])
                    level = np.floor(x * nbins).astype(int)
                    iv, _ = partial_intervals({str(g): float(v) for g, v in zip(U, level)}, sub, complete=True)
                elif f == "binned_counted":
                    groups = sim_binned(T[:, s_], rng)
                    named = [{"count": g["count"], "genes": [str(genes_all[j]) for j in g["genes"]],
                              "values": {str(genes_all[j]): v for j, v in g["values"].items()} if g["values"] else None} for g in groups]
                    iv = counted_intervals(named, uset) or {}
                else:
                    n = int(f[len("ranked_top"):])
                    iv, absent = partial_intervals(head_list(T[:, s_], genes_all, n), sub, complete=False, universe=uset)
                if absent is not None:  # a head of the order: the per-gene likelihood reader
                    p_, mean = grid_probs(nb_post(nb_loglik(nb, nb_genes, iv, absent), tau, prior))
                else:
                    yhat, q = fg_partial(m, iv, sub["genes"])
                    p_, mean = normal_band_probs(*fg_latent(cal, vy, yhat, q))
                P[f][s_], M[f][s_] = p_, mean
    out = {f: metrics(P[f], M[f], y, donors) for f in forms}
    out["nb_tau_by_fold"] = taus
    return out


UIDX = None  # row index of each expressed gene in the all-genes matrix (set in build)


def metrics(P, M, y, donors, rng_seed=7):
    band = np.array([int((v - 25) // 10) for v in y])
    pick = P.argmax(1)
    out = {"n_samples": int(len(y)), "n_donors": int(len(set(donors))),
           "band_accuracy": round(float((pick == band).mean()), 3),
           "within_one_band": round(float((np.abs(pick - band) <= 1).mean()), 3),
           "mae_years_vs_band_midpoint": round(float(np.abs(M - y).mean()), 2),
           "spearman": round(float(spearmanr(M, y)[0]), 3),
           "mean_prob_true_band": round(float(P[np.arange(len(y)), band].mean()), 3),
           "band_log_loss": round(float(-np.log(np.clip(P[np.arange(len(y)), band], 1e-9, None)).mean()), 3),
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
    global UIDX
    t0 = time.time()
    tpm, donors, y, n_dropped = load(keys, hgnc, ages, drop)
    if tpm.shape[1] < MIN_SAMPLES:
        return name, None, {"skipped": f"only {tpm.shape[1]} training samples"}
    genes_all = np.array(tpm.index)
    T = tpm.values  # genes x samples
    expressed = np.median(T, axis=1) >= 0.5
    UIDX = np.where(expressed)[0]
    U = genes_all[expressed]
    L = np.log1p(T[expressed])
    X = percentiles(L).T  # samples x |U|
    band = np.array([int((v - 25) // 10) for v in y])
    val = {"samples_used": int(len(y)), "donors_used": int(len(set(donors))), "samples_of_excluded_donors_dropped": n_dropped,
           "expressed_genes": int(len(U)), "band_counts": {b: int((y == v).sum()) for b, v in MID.items()}}
    model = {"tissue": name, "gtex_files": keys, "universe": [str(g) for g in U], "ref_cdf_log1p_tpm": reference_cdf(L)}
    if do_eval:
        val.update(evaluate(X, y, donors, T, genes_all, U))
    m = fg_fit(X, y)
    cal = fg_calibration(X, y, donors, 5, 3)
    uset = set(str(u) for u in U)
    tau = nb_tau(X, y, donors, T, genes_all, U, uset, 5, 4, lambda Xa, ya: sub_for_engine(fg_fit(Xa, ya), U))
    nb = nb_fit(X, y)
    r5 = lambda v: float(f"{v:.5g}")  # noqa: E731
    r4 = lambda v: float(f"{v:.4g}")  # noqa: E731
    model["full"] = {"genes": [str(U[i]) for i in m["idx"]], "mean": [round(float(v), 5) for v in m["mu"]],
                     "sd": [r5(v) for v in m["sd"]], "w": [r5(v) for v in m["w"]], "c0": round(m["ym"], 4),
                     "W": [[r4(v) for v in row] for row in m["W"]], "D": [r4(v) for v in m["D"]], "c": [r5(v) for v in m["c"]],
                     "lam": m["lam"], "full_explained": r5(m["full_explained"]), "age_var": round(m["vy"], 3), "calibration": cal}
    model["nb"] = {"genes": [str(U[i]) for i in nb["idx"]], "a": [r5(v) for v in nb["a"]], "b": [r5(v) for v in nb["b"]],
                   "s": [r5(v) for v in nb["s"]], "tau": tau, "prior": [round(float(v), 4) for v in np.bincount(band, minlength=6) / len(band)]}
    val["seconds"] = round(time.time() - t0, 1)
    print(f"{name}: n={len(y)} tau={tau} {json.dumps({k: v.get('pairwise_accuracy') for k, v in val.items() if isinstance(v, dict) and 'pairwise_accuracy' in v})} {val['seconds']}s", file=sys.stderr, flush=True)
    return name, model, val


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
    meta = {"schema": "longevity-gtex-tx-age/2", "trained_on": "GTEx v10 gene TPM (public), subject phenotypes AGE (10-year bands)",
            "excluded": "all samples of a held-out donor list (146 donors; the list is read from outside the repository)",
            "features": {"full": "within-sample percentile of log1p TPM among the tissue's expressed genes",
                         "partial_inputs": "no models per input shape: every input becomes a percentile interval per given gene "
                                           "(exact value, rank interval, group span); the factor-Gaussian model predicts age from "
                                           "any subset of its genes, and a head-of-order list (absence informative) is read by the "
                                           "tempered per-gene likelihood"},
            "k_full": K_FULL, "factors": R_FACTORS, "lambda": LAMBDA, "k_nb": K_NB,
            "partial_input_checks": {"ranked_lists": LISTS, "bins": BINS, "kept_percent": KEPT, "binned_counted": list(BINNED)},
            "bands": list(MID),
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
