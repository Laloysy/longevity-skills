"""Age-band models for bulk RNA-seq, one per GTEx tissue, fitted on GTEx v10 public gene TPM (training side; numpy).

Data (public, no access application): GTEx v10 gene TPM by tissue (gs://adult-gtex/bulk-gex/v10/rna-seq/tpms-by-tissue/)
and the public subject phenotypes (10-year age band, sex). Every sample of the donors listed in the exclusion file
(LongevityBench GTEx test donors, `gtex_donors`) is dropped before anything is computed; the list is read from
outside the repository and never copied into it.

One model per tissue, on the complete expression profile:
  f_g = percentile of log1p TPM of gene g among the tissue's expressed genes (median TPM >= 0.5)
  full  the K genes most correlated with age; a joint Gaussian of their standardised features (covariance W W' + D,
        R_FACTORS factors) and age, so that age can be predicted from ANY subset of the genes, each known exactly or
        only within an interval (tools/lk/transcriptome.fg_read); interval-censored normal calibration on out-of-fold
        predictions of complete profiles
  nb    per-gene linear age likelihoods for K_NB genes with a temperature tau, read when absence from a head-of-order
        list carries information (tools/lk/transcriptome.nb_read)
No models per input shape. Validation: 5-fold cross-validation grouped by donor; inside each fold the model, the
calibration and tau use the training part only (inner 4-fold). Each held-out sample is rebuilt in every checked input
form (complete; 50/20/10% of the expressed genes with values; 5/10 complete bins; 20 bins with stated sizes listing
200 genes each plus the 400 most expressed with values; the 100/400/1000 most expressed genes in order) through the
engine's own interval functions and scored (docs/omics-v1.md, v1.2 section).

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


LIST_FITS = [20, 50, 100, 200, 400, 1000]   # head-of-order list sizes with their own linear reader
LIST_ALPHAS = [0.1, 0.3, 1, 3, 10, 30, 100, 300, 1000]
LIST_MIN_SHARE = 0.01  # a gene enters a list reader's vocabulary when it is in the top N of >= 1% of training samples


def heads(T, genes_all, n=max(LIST_FITS)):
    """samples x n gene symbols: each sample's genes in decreasing TPM (stable order), as an uploaded top-N list."""
    order = np.argsort(-T, axis=0, kind="stable")[:n].T
    return genes_all[order]


def list_vocab(H, N):
    from collections import Counter
    c = Counter(g for row in H[:, :N] for g in row)
    keep = sorted(g for g, k in c.items() if k >= max(2, LIST_MIN_SHARE * len(H)))
    return {g: i for i, g in enumerate(keep)}


def list_matrix(H, N, voc):
    """presence of each vocabulary gene in the top N, and its log rank score log(N / (rank - 0.5)) (0 when absent)."""
    p = len(voc)
    X = np.zeros((len(H), 2 * p))
    lw = np.log(N / (np.arange(N) + 0.5))
    for s, row in enumerate(H[:, :N]):
        for k, g in enumerate(row):
            j = voc.get(g)
            if j is not None:
                X[s, j] = 1.0
                X[s, p + j] = lw[k]
    return X


def ridge_path(X, y, alphas):
    """ridge on the raw (centred, not standardised) features for every alpha: (intercept, weights) per alpha, from one
    eigendecomposition. Unstandardised: a gene that is almost always (or almost never) in the list gets little weight, so a
    gene the input names in a way the engine does not recognise costs little (and the held-out pairwise accuracy was
    higher than with standardised features at N = 100, 400 and 1000)."""
    mu = X.mean(0)
    Z = X - mu
    ym = y.mean()
    ev, U = np.linalg.eigh(Z @ Z.T)
    r = U.T @ (y - ym)
    out = {}
    for a in alphas:
        w = Z.T @ (U @ (r / (ev + a)))
        out[a] = (float(ym - mu @ w), w)
    return out


def pair_accuracy(M, y, donors, seed=7):
    band = np.array([int((v - 25) // 10) for v in y])
    n = len(y)
    rng = np.random.RandomState(seed)
    a, b = rng.randint(0, n, 20000), rng.randint(0, n, 20000)
    ok = (band[a] != band[b]) & (np.array(donors)[a] != np.array(donors)[b])
    a, b = a[ok], b[ok]
    return float(((M[a] > M[b]) == (y[a] > y[b])).mean()) if len(a) else 0.5


def list_fit(H, y, donors, N, seed):
    """linear reader of top-N lists: ridge on (presence, log rank score) of the vocabulary genes; alpha by
    inner donor-grouped 4-fold mean squared error; the band calibration (a, b, s) on the inner
    out-of-fold scores at that alpha."""
    fo = folds(donors, 4, seed)
    oof = {a: np.zeros(len(y)) for a in LIST_ALPHAS}
    for i in range(4):
        tr, te = fo != i, fo == i
        voc = list_vocab(H[tr], N)
        Xte = list_matrix(H[te], N, voc)
        for a, (c0, w) in ridge_path(list_matrix(H[tr], N, voc), y[tr], LIST_ALPHAS).items():
            oof[a][te] = c0 + Xte @ w
    sc = {a: float(((oof[a] - y) ** 2).mean()) for a in LIST_ALPHAS}
    best = min(LIST_ALPHAS, key=lambda a: sc[a])
    cal = calibrate(oof[best], y)
    voc = list_vocab(H, N)
    c0, w = ridge_path(list_matrix(H, N, voc), y, [best])[best]
    p = len(voc)
    genes = sorted(voc, key=voc.get)
    freq = np.zeros(p)
    for row in H[:, :N]:
        for g in row:
            jj = voc.get(g)
            if jj is not None:
                freq[jj] += 1
    freq /= len(H)
    return {"genes": genes, "wi": w[:p], "wl": w[p:], "freq": freq, "c0": c0, "alpha": best, "calibration": cal, "inner_pairwise": round(pair_accuracy(oof[best], y, donors), 3)}


def list_score(lm, ranked):
    """numpy-side mirror of transcriptome.list_read for one list already cut to N (the engine's own function is used in
    evaluate; this one is for speed checks only)."""
    idx = {g: j for j, g in enumerate(lm["genes"])}
    N = len(ranked)
    y = lm["c0"]
    for k, g in enumerate(ranked):
        j = idx.get(g)
        if j is not None:
            y += lm["wi"][j] + lm["wl"][j] * math.log(N / (k + 0.5))
    return y


def flat_latent(m, s, ym, vy):
    """numpy mirror of transcriptome.flat_latent: the GTEx donors' age mix (normal, mean ym, variance vy) divided out of a
    normal reading N(m, s^2), so every age in the range counts as equally likely beforehand."""
    prec = max(1.0 / s ** 2 - 1.0 / vy, 1.0 / (4.0 * vy))
    v = 1.0 / prec
    return v * (m / s ** 2 - ym / vy), math.sqrt(v)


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
    calibration (inner 4-fold) and the list readers with their penalty and calibration (inner 4-fold). Each held-out
    sample is then scored in every input form through the engine's own functions."""
    from tools.lk.transcriptome import list_read
    fo = folds(donors, 5, seed)
    uset = set(str(u) for u in U)
    forms = (["full"] + [f"kept{p}" for p in KEPT] + [f"bins{nb}" for nb in BINS] + ["binned_counted"]
             + [f"ranked_top{n}" for n in LIST_FITS])
    P = {f: np.zeros((len(y), 6)) for f in forms}
    Pf = {f: np.zeros((len(y), 6)) for f in forms}
    M = {f: np.zeros(len(y)) for f in forms}
    rng = np.random.RandomState(seed + 5)
    H = heads(T, genes_all)
    alphas = {}
    for i in range(5):
        tr, te = fo != i, fo == i
        dtr = [d for d, t in zip(donors, tr) if t]
        cal = fg_calibration(X[tr], y[tr], dtr, 4, seed + 10 + i)
        m = fg_fit(X[tr], y[tr])
        sub = sub_for_engine(m, U)
        mod = {"universe": [str(u) for u in U], "ref_cdf_log1p_tpm": [0.0, 1.0], "full": sub}
        lists = {}
        for n in LIST_FITS:
            lm = list_fit(H[tr], y[tr], dtr, n, seed + 30 + i)
            lists[str(n)] = {**lm, "wi": list(lm["wi"]), "wl": list(lm["wl"])}
            alphas.setdefault(n, []).append(lm["alpha"])
        vy = m["vy"]
        ym, vyc = float(y[tr].mean()), float(y[tr].var()) + 100.0 / 12
        for s_ in np.where(te)[0]:
            x = X[s_]
            for f in forms:
                if f.startswith("ranked_top"):
                    n = int(f[len("ranked_top"):])
                    got = list_read(lists, [str(g) for g in H[s_, :n]])
                    c = lists[str(got[0])]["calibration"]
                    lat = (c["a"] + c["b"] * got[1], c["s"])
                else:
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
                    else:  # binned_counted
                        groups = sim_binned(T[:, s_], rng)
                        named = [{"count": g["count"], "genes": [str(genes_all[j]) for j in g["genes"]],
                                  "values": {str(genes_all[j]): v for j, v in g["values"].items()} if g["values"] else None} for g in groups]
                        iv = counted_intervals(named, uset) or {}
                    yhat, q = fg_partial(m, iv, sub["genes"])
                    lat = fg_latent(cal, vy, yhat, q)
                P[f][s_], M[f][s_] = normal_band_probs(*lat)
                Pf[f][s_] = normal_band_probs(*flat_latent(lat[0], lat[1], ym, vyc))[0]
    out = {f: metrics(P[f], M[f], y, donors, Pf[f]) for f in forms}
    out["list_alpha_by_fold"] = {str(k): v for k, v in alphas.items()}
    return out


UIDX = None  # row index of each expressed gene in the all-genes matrix (set in build)


def balanced(pick, band):
    cls = [b for b in range(6) if (band == b).any()]
    return float(np.mean([(pick[band == b] == b).mean() for b in cls]))


def metrics(P, M, y, donors, Pf=None, rng_seed=7):
    band = np.array([int((v - 25) // 10) for v in y])
    pick = P.argmax(1)
    out = {"n_samples": int(len(y)), "n_donors": int(len(set(donors))),
           "band_accuracy": round(float((pick == band).mean()), 3),
           "within_one_band": round(float((np.abs(pick - band) <= 1).mean()), 3),
           "mae_years_vs_band_midpoint": round(float(np.abs(M - y).mean()), 2),
           "spearman": round(float(spearmanr(M, y)[0]), 3),
           "mean_prob_true_band": round(float(P[np.arange(len(y)), band].mean()), 3),
           "band_log_loss": round(float(-np.log(np.clip(P[np.arange(len(y)), band], 1e-9, None)).mean()), 3),
           "majority_band_rate": round(float(np.bincount(band, minlength=6).max() / len(y)), 3),
           "balanced_band_accuracy_age_mix": round(balanced(pick, band), 3)}
    if Pf is not None:  # band probabilities with every band equally likely beforehand (what the hook shows)
        pf = Pf.argmax(1)
        cls = [b for b in range(6) if (band == b).any()]
        out["flat_prior"] = {"band_accuracy": round(float((pf == band).mean()), 3),
                             "balanced_band_accuracy": round(balanced(pf, band), 3),
                             "balanced_chance": round(1.0 / len(cls), 3),
                             "within_one_band": round(float((np.abs(pf - band) <= 1).mean()), 3),
                             "balanced_band_log_loss": round(float(np.mean([-np.log(np.clip(Pf[band == b, b], 1e-9, None)).mean() for b in cls])), 3),
                             "predicted_band_shares": [round(float(v), 3) for v in np.bincount(pf, minlength=6) / len(pf)]}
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


def scale_part(T, genes_all, expressed, y, donors, do_eval, with_nb):
    """the models and checks of one expression scale (TPM, or read counts) over the same samples and the same
    expressed-gene universe: within-sample percentiles of log1p values, the factor-Gaussian model, the list readers."""
    global UIDX
    UIDX = np.where(expressed)[0]
    U = genes_all[expressed]
    L = np.log1p(T[expressed])
    X = percentiles(L).T  # samples x |U|
    band = np.array([int((v - 25) // 10) for v in y])
    part = {"ref_cdf_log1p_tpm": reference_cdf(L)}
    val = evaluate(X, y, donors, T, genes_all, U) if do_eval else {}
    m = fg_fit(X, y)
    cal = fg_calibration(X, y, donors, 5, 3)
    r5 = lambda v: float(f"{v:.5g}")  # noqa: E731
    r4 = lambda v: float(f"{v:.4g}")  # noqa: E731
    part["full"] = {"genes": [str(U[i]) for i in m["idx"]], "mean": [round(float(v), 5) for v in m["mu"]],
                    "sd": [r5(v) for v in m["sd"]], "w": [r5(v) for v in m["w"]], "c0": round(m["ym"], 4),
                    "W": [[float(f"{v:.3g}") for v in row] for row in m["W"]], "D": [r4(v) for v in m["D"]], "c": [r5(v) for v in m["c"]],
                    "lam": m["lam"], "full_explained": r5(m["full_explained"]), "age_var": round(m["vy"], 3), "calibration": cal}
    if with_nb:
        uset = set(str(u) for u in U)
        tau = nb_tau(X, y, donors, T, genes_all, U, uset, 5, 4, lambda Xa, ya: sub_for_engine(fg_fit(Xa, ya), U))
        nb = nb_fit(X, y)
        part["nb"] = {"genes": [str(U[i]) for i in nb["idx"]], "a": [r5(v) for v in nb["a"]], "b": [r5(v) for v in nb["b"]],
                      "s": [r5(v) for v in nb["s"]], "tau": tau, "prior": [round(float(v), 4) for v in np.bincount(band, minlength=6) / len(band)]}
    H = heads(T, genes_all)
    part["lists"] = {}
    for n in LIST_FITS:
        lm = list_fit(H, y, donors, n, 40 + n)
        part["lists"][str(n)] = {"genes": lm["genes"], "wi": [r5(v) for v in lm["wi"]], "wl": [r5(v) for v in lm["wl"]],
                                 "freq": [round(float(v), 4) for v in lm["freq"]],
                                 "c0": r5(lm["c0"]), "alpha": lm["alpha"], "calibration": lm["calibration"]}
    part["age_prior"] = {"mean": round(float(y.mean()), 3), "var": round(float(y.var()) + 100.0 / 12, 3),
                         "note": "GTEx donors' age mix as a normal (band midpoints plus the spread within a band); divided "
                                 "out of the readings for band probabilities with every band equally likely beforehand"}
    return part, val


def load_counts(keys, hgnc, cols, genes_all):
    """read counts of the same samples and genes (symbol-summed like the TPM), or None when a file is missing."""
    frames = []
    for k in keys:
        path = GTEX / "counts" / f"gene_reads_v10_{k}.gct.gz"
        if not path.is_file():
            return None
        d = pd.read_csv(path, sep="\t", skiprows=2)
        sym = [hgnc.symbol(desc, ens) for ens, desc in zip(d["Name"], d["Description"])]
        d = d.drop(columns=["Name", "Description"]).astype(np.float32)
        d.index = sym
        frames.append(d[d.index.notna()].groupby(level=0).sum())
    d = pd.concat(frames, axis=1, join="inner") if len(frames) > 1 else frames[0]
    if any(c not in d.columns for c in cols):
        return None
    return d.reindex(index=genes_all, columns=cols).fillna(0.0).values


def build(name, keys, hgnc, ages, drop, do_eval=True):
    t0 = time.time()
    tpm, donors, y, n_dropped = load(keys, hgnc, ages, drop)
    if tpm.shape[1] < MIN_SAMPLES:
        return name, None, {"skipped": f"only {tpm.shape[1]} training samples"}
    genes_all = np.array(tpm.index)
    T = tpm.values  # genes x samples
    expressed = np.median(T, axis=1) >= 0.5
    U = genes_all[expressed]
    val = {"samples_used": int(len(y)), "donors_used": int(len(set(donors))), "samples_of_excluded_donors_dropped": n_dropped,
           "expressed_genes": int(len(U)), "band_counts": {b: int((y == v).sum()) for b, v in MID.items()}}
    model = {"tissue": name, "gtex_files": keys, "universe": [str(g) for g in U]}
    part, v = scale_part(T, genes_all, expressed, y, donors, do_eval, with_nb=True)
    model.update(part)
    val.update(v)
    C = load_counts(keys, hgnc, list(tpm.columns), genes_all)
    if C is not None:  # the same models on read counts (an upload may be counts, whatever its label says)
        part, v = scale_part(C, genes_all, expressed, y, donors, do_eval, with_nb=False)
        model["counts"] = part
        val["counts"] = v
    val["seconds"] = round(time.time() - t0, 1)
    short = lambda d: {k: x.get("pairwise_accuracy") for k, x in d.items() if isinstance(x, dict) and "pairwise_accuracy" in x and k in ("full", "binned_counted", "ranked_top400")}  # noqa: E731
    print(f"{name}: n={len(y)} tpm {json.dumps(short(val))} counts {json.dumps(short(val.get('counts') or {}))} {val['seconds']}s",
          file=sys.stderr, flush=True)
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
                         "partial_inputs": "every input except a top-N list becomes a percentile interval per given gene "
                                           "(exact value, rank interval, group span); the factor-Gaussian model predicts age from "
                                           "any subset of its genes; a top-N list is read by the linear reader fitted on GTEx top-N lists "
                                           "of that size (bins covering only the head: the tempered per-gene likelihood)",
                         "counts": "the same models fitted on GTEx read counts of the same samples (model['counts']); the "
                                   "engine picks the scale from the values or, for a list, from both scales' top-N lists"},
            "k_full": K_FULL, "factors": R_FACTORS, "lambda": LAMBDA, "k_nb": K_NB,
            "partial_input_checks": {"ranked_lists": LIST_FITS, "bins": BINS, "kept_percent": KEPT, "binned_counted": list(BINNED)},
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
