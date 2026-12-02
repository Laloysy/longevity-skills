"""Check: band probabilities with the GTEx donors' actual band mix instead of its normal approximation.

The engine's band probabilities come from a normal reading N(m, s^2) of age (interval-censored calibration of the
age regression). Averaged over a tissue's donors, such readings put the band shares of a normal with the donors' mean
and variance (the model's `age_prior`). The real GTEx age mix is not normal: few donors in their 20s-30s and 70s,
many in their 60s. Bayes' rule says the band probability with the real mix is

    p'(band | reading) proportional to p(band | reading) * mix(band) / normal_share(band)

(the reading's own information is unchanged; only the prior it carries is replaced). This script measures, by the
same donor-grouped 5-fold cross-validation as fit_gtex_age.py (model, calibration and both priors from the training
part only), whether that replacement makes the band probabilities better, for complete profiles and for the binned
summary with stated sizes, on both expression scales.

It also measures how well a held-out sample's genes co-vary like the tissue's training samples (the engine's misfit,
z' (W W' + D + E + lam)^-1 z per gene) for each input form, and stores the median and 95th percentile. An upload
whose misfit is above that 95th percentile carries noise the GTEx simulation does not (another quantification
pipeline, other gene models): the engine then adds the smallest extra per-gene noise variance that brings its misfit
down to the median (errors in variables), which shrinks the reading and widens its spread instead of trusting it as if
it were a GTEx sample. The same rule is applied to the held-out samples here, so the scores include it.

Adoption rule fixed before running: adopt when, over the tissues, the median band log loss AND the median band
accuracy are both no worse with the real mix, for both forms and both scales. The per-tissue numbers are written to
data/reference/gtex_tx_band_mix_check.json (and the engine reports them as the validation of what it shows).

usage: python3 tools/reference/check_gtex_band_mix.py [--tissues thyroid,brain] [--jobs 4]
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fit_gtex_age as F  # noqa: E402
from tools.lk.transcriptome import counted_intervals  # noqa: E402

OUT = F.OUT / "gtex_tx_band_mix_check.json"
EDGES = [20, 30, 40, 50, 60, 70, 80]


def normal_shares(mean, var):
    s = float(np.sqrt(var))
    c = np.array([norm.cdf((e - mean) / s) for e in EDGES])
    return np.diff(c) / max(c[-1] - c[0], 1e-9)


def mix_weights(y_train):
    """real band mix of the training donors (add-one smoothed) over the normal approximation the readings carry."""
    band = np.array([int((v - 25) // 10) for v in y_train])
    mix = (np.bincount(band, minlength=6) + 1.0) / (len(band) + 6.0)
    return mix / normal_shares(float(y_train.mean()), float(y_train.var()) + 100.0 / 12)


def apply_mix(P, w):
    Q = P * w
    return Q / Q.sum(1, keepdims=True)


def scores(P, y):
    band = np.array([int((v - 25) // 10) for v in y])
    pick = P.argmax(1)
    cls = [b for b in range(6) if (band == b).any()]
    pt = np.clip(P[np.arange(len(y)), band], 1e-9, None)
    order = np.argsort(-P, 1)
    rank_of_true = np.array([int(np.where(order[i] == band[i])[0][0]) for i in range(len(y))])
    return {"band_accuracy": round(float((pick == band).mean()), 3),
            "band_log_loss": round(float(-np.log(pt).mean()), 3),
            "balanced_band_accuracy": round(float(np.mean([(pick[band == b] == b).mean() for b in cls])), 3),
            "majority_band_rate": round(float(np.bincount(band, minlength=6).max() / len(y)), 3),
            "within_one_band": round(float((np.abs(pick - band) <= 1).mean()), 3),
            # how often the true band is the model's 1st, 2nd, 3rd... most likely band (what overriding it costs)
            "true_band_rank_shares": [round(float((rank_of_true == k).mean()), 3) for k in range(6)],
            "predicted_band_shares": [round(float(v), 3) for v in np.bincount(pick, minlength=6) / len(pick)],
            "mean_top_probability": round(float(P.max(1).mean()), 3)}


def read_np(m, lo, hi, ok, extra=0.0):
    """numpy mirror of transcriptome.fg_read on given genes (ok mask): (yhat, q, misfit)."""
    x, v = F.tn_moments(lo[ok], hi[ok], m["mu"][ok], m["sd"][ok])
    e = v / m["sd"][ok] ** 2
    z = (x - m["mu"][ok]) / m["sd"][ok]
    W = m["W"][ok]
    Di = 1.0 / (m["D"][ok] + e + m["lam"] + extra)
    A = np.eye(W.shape[1]) + (W.T * Di) @ W
    def inv_apply(t):
        dt = Di * t
        return dt - Di * (W @ np.linalg.solve(A, W.T @ dt))
    bz = inv_apply(m["c"][ok])
    yhat = m["ym"] + float(bz @ z)
    q = min(1.0, max(0.0, float(m["c"][ok] @ bz) / m["full_explained"]))
    mis = float(z @ inv_apply(z)) / int(ok.sum())
    return yhat, q, mis


def deflate(m, lo, hi, ok, target):
    """smallest extra noise variance bringing the misfit down to `target` (bisection; the misfit falls as it grows)."""
    a, b = 0.0, 1.0
    while read_np(m, lo, hi, ok, b)[2] > target and b < 1e4:
        b *= 4
    for _ in range(25):
        c = (a + b) / 2
        if read_np(m, lo, hi, ok, c)[2] > target:
            a = c
        else:
            b = c
    return b


def cv_scale(T, genes_all, expressed, y, donors, seed=1):
    F.UIDX = np.where(expressed)[0]
    U = genes_all[expressed]
    X = F.percentiles(np.log1p(T[expressed])).T
    uset = set(str(u) for u in U)
    fo = F.folds(donors, 5, seed)
    rng = np.random.RandomState(seed + 5)
    forms = ("full", "binned_counted")
    reads = {f: [None] * len(y) for f in forms}   # (fold model, cal, lo, hi, ok) per sample
    mis = {f: np.zeros(len(y)) for f in forms}
    W8 = {}
    for i in range(5):
        tr, te = fo != i, fo == i
        dtr = [d for d, t in zip(donors, tr) if t]
        cal = F.fg_calibration(X[tr], y[tr], dtr, 4, seed + 10 + i)
        m = F.fg_fit(X[tr], y[tr])
        sub = F.sub_for_engine(m, U)
        W8[i] = mix_weights(y[tr])
        for s_ in np.where(te)[0]:
            for f in forms:
                if f == "full":
                    iv = {sub["genes"][t]: (float(X[s_, j]), float(X[s_, j])) for t, j in enumerate(m["idx"])}
                else:
                    groups = F.sim_binned(T[:, s_], rng)
                    named = [{"count": g["count"], "genes": [str(genes_all[j]) for j in g["genes"]],
                              "values": {str(genes_all[j]): v for j, v in g["values"].items()} if g["values"] else None}
                             for g in groups]
                    iv = counted_intervals(named, uset) or {}
                lo = np.full(len(sub["genes"]), np.nan)
                hi = lo.copy()
                for t, g in enumerate(sub["genes"]):
                    if g in iv:
                        lo[t], hi[t] = iv[g]
                ok = ~np.isnan(lo)
                reads[f][s_] = (m, cal, lo, hi, ok, i)
                mis[f][s_] = read_np(m, lo, hi, ok)[2]
    out = {}
    for f in forms:
        med, p95 = float(np.median(mis[f])), float(np.percentile(mis[f], 95))
        P, Q, R = (np.zeros((len(y), 6)) for _ in range(3))
        lat_m = np.zeros(len(y))
        for s_ in range(len(y)):
            m, cal, lo, hi, ok, i = reads[f][s_]
            yhat, q, mf = read_np(m, lo, hi, ok)
            lat = F.fg_latent(cal, m["vy"], yhat, q)
            P[s_] = F.normal_band_probs(*lat)[0]
            Q[s_] = apply_mix(P[s_][None, :], W8[i])[0]
            if mf > p95:
                yhat, q, _ = read_np(m, lo, hi, ok, deflate(m, lo, hi, ok, med))
                lat = F.fg_latent(cal, m["vy"], yhat, q)
            R[s_] = apply_mix(F.normal_band_probs(*lat)[0][None, :], W8[i])[0]
            lat_m[s_] = lat[0]
        out[f] = {"normal_mix": scores(P, y), "real_mix_only": scores(Q, y), "real_mix": scores(R, y),
                  "misfit_median": round(med, 4), "misfit_p95": round(p95, 4),
                  "reading_sd_years": round(float(lat_m.std()), 2)}
    return out


def job(args):
    name, keys = args
    t0 = time.time()
    hgnc = F.HGNC_Map()
    ages, _ = F.phenotypes()
    tpm, donors, y, _n = F.load(keys, hgnc, ages, F.excluded_donors())
    if tpm.shape[1] < F.MIN_SAMPLES:
        return name, None
    genes_all = np.array(tpm.index)
    T = tpm.values
    expressed = np.median(T, axis=1) >= 0.5
    res = {"samples": int(len(y)), "tpm": cv_scale(T, genes_all, expressed, y, donors)}
    C = F.load_counts(keys, hgnc, list(tpm.columns), genes_all)
    if C is not None:
        res["counts"] = cv_scale(C, genes_all, expressed, y, donors)
    band = np.array([int((v - 25) // 10) for v in y])
    mix = (np.bincount(band, minlength=6) + 1.0) / (len(band) + 6.0)
    res["mix_weights"] = [round(float(v), 4) for v in mix / normal_shares(float(y.mean()), float(y.var()) + 100.0 / 12)]
    print(f"{name}: {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    return name, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tissues")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    files = F.slug_files()
    todo = [(k, [k]) for k in files]
    for g, members in F.GROUPS.items():
        mem = [f for f in files if f.startswith("brain_")] if members is None else [m for m in members if m in files]
        if len(mem) >= 2:
            todo.append((g, mem))
    if a.tissues:
        want = set(a.tissues.split(","))
        todo = [t for t in todo if t[0] in want]
    res = {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for name, r in ex.map(job, todo):
            if r:
                res[name] = r
    old = json.loads(OUT.read_text())["tissues"] if (a.tissues and OUT.is_file()) else {}
    old.update(res)
    summary = {}
    for scale in ("tpm", "counts"):
        for f in ("full", "binned_counted"):
            rows = [v[scale][f] for v in old.values() if scale in v]
            if rows:
                summary[f"{scale}/{f}"] = {k: {"normal_mix": round(float(np.median([r["normal_mix"][k] for r in rows])), 3),
                                               "real_mix": round(float(np.median([r["real_mix"][k] for r in rows])), 3)}
                                           for k in ("band_accuracy", "band_log_loss", "balanced_band_accuracy")}
                summary[f"{scale}/{f}"]["tissues"] = len(rows)
    adopt = all(s["band_log_loss"]["real_mix"] <= s["band_log_loss"]["normal_mix"]
                and s["band_accuracy"]["real_mix"] >= s["band_accuracy"]["normal_mix"] for s in summary.values())
    OUT.write_text(json.dumps({"rule": "adopt the real band mix when the median band log loss and the median band accuracy "
                                       "over tissues are both no worse, for both forms and both scales",
                               "adopt": adopt, "summary": summary, "tissues": old}, indent=1) + "\n")
    print(json.dumps(summary, indent=1), "adopt:", adopt)


if __name__ == "__main__":
    main()
