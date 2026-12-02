"""Survival v2: probability of being alive 5-20 years on, from age, sex, routine labs, body measurements and history.

Model (chosen over a gradient-boosted Cox model by held-out C index and calibration; both are fitted and reported):
  1. Penalised Cox proportional hazards on the attained-age time scale (entry = age at the examination, left
     truncated), baseline stratified by sex. Covariates: transformed, standardised labs and body measurements with
     squared terms for those with U-shaped risk, and structured background (conditions, smoking, self-rated health,
     activity limitation, education, number and classes of prescription medicines). Age is the time scale, so the
     linear predictor (lp) holds no age term.
  2. A Poisson piecewise-exponential refit of the baseline on person-years: log h(a, t) = s_sex(a) + lp * (theta + gamma * t),
     where s_sex is a linear spline in attained age (knots 30, 45, 60, 75, 90; linear beyond 90, i.e. Gompertz) and
     t = years since the examination (capped at 15) lets the labs' effect fade with time. The spline extends the
     baseline beyond the 16 years of follow-up NHANES has, so 20-year survival is an extrapolation along age.
  3. Missing inputs are never coded as a value: the engine replaces them by their conditional mean given everything
     observed (age and the other inputs) under a per-sex multivariate normal fitted here, and integrates the survival
     curve over the conditional spread of lp (Gauss-Hermite). The same imputation is used for training rows.

Data: NHANES 2003-2018 (C-J) except the held-out cycle 2005-2006 (D, followed 13-14 years); linked mortality through
2019 (public-use LMF). 1999-2002 are never read here. Top-coded ages (80+ from 2007, 85+ before) are left out of the
fit (their entry age is unknown) but the baseline is defined to age 110.

usage: python3 tools/reference/fit_survival_v2.py   -> data/reference/survival_v2.json.gz and a report next to this file
Needs numpy, pandas, scipy, lifelines (concordance only), statsmodels, xgboost.
"""

from __future__ import annotations

import os

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")   # the many small solves are much slower with threaded BLAS

import gzip
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nhanes_v2_data as nd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "reference" / "survival_v2.json.gz"
REPORT = Path(__file__).resolve().parent / "survival_v2_validation.json"
HELD_OUT = ["D"]
TRAIN = [c for c in nd.TRAIN_CYCLES if c not in HELD_OUT]
SEED = 20261130
KNOTS = [30, 45, 60, 75, 90]
T_CAP = 15.0

LABS = {  # feature -> transform
    "albumin": "none", "alkaline_phosphatase": "log", "urea": "log", "creatinine": "log", "glucose": "log", "total_bilirubin": "log1p",
    "uric_acid": "none", "total_cholesterol": "none", "triglycerides": "log", "hdl": "log", "ast": "log", "alt": "log", "ggt": "log",
    "ldh": "log", "total_protein": "none", "globulin": "none", "sodium": "none", "potassium": "none", "chloride": "none",
    "bicarbonate": "none", "calcium": "none", "phosphorus": "none", "iron": "log", "wbc": "log", "lymphocyte_pct": "none",
    "monocyte_pct": "none", "neutrophil_pct": "none", "eosinophil_pct": "log1p", "basophil_pct": "log1p", "rbc": "none",
    "hemoglobin": "none", "hematocrit": "none", "mcv": "none", "mch": "none", "mchc": "none", "rdw": "log", "platelets": "log",
    "mpv": "none", "hba1c": "log", "crp": "log", "vitamin_b12": "log", "bmi": "log", "height": "none", "weight": "log",
    "waist": "none", "sbp": "none", "dbp": "none", "pulse": "none",
    "vitamin_a": "none", "vitamin_e": "log", "cadmium": "log",   # added 2026-12-02 (vitamins 2003-2006, cadmium 2003-2018)
}
QUAD = ["bmi", "sbp", "dbp", "pulse", "glucose", "wbc", "platelets", "hemoglobin", "potassium", "sodium", "albumin", "creatinine",
        "total_cholesterol", "alt", "calcium", "bicarbonate", "weight", "waist"]
CONDITIONS = ["coronary_heart_disease", "heart_failure", "stroke", "cancer", "diabetes", "copd", "chronic_kidney_disease",
              "liver_disease", "hypertension"]
OTHER = ["smoking_current", "smoking_former", "self_rated_health", "activity_limited", "education", "rx_count"]
RX = [f"rx_{t}" for t in nd.DRUG_CLASSES]
BACKGROUND = CONDITIONS + OTHER + RX
BASE = list(LABS) + BACKGROUND            # variables of the imputation normal (plus age, always observed)
Z_CLIP = 5.0


def transform(kind: str, x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    if kind == "none":
        return x
    if kind == "log":
        return np.log(np.where(x > 0, x, np.nan))
    if kind == "log1p":
        return np.log1p(np.where(x >= 0, x, np.nan))
    raise ValueError(kind)


def prepare(df: pd.DataFrame, scale: dict | None = None):
    """Transformed and standardised base variables; returns (matrix with NaN, scale)."""
    cols = {}
    for f, k in LABS.items():
        cols[f] = transform(k, df[f].to_numpy())
    for f in BACKGROUND:
        v = df[f].to_numpy(dtype=float)
        cols[f] = np.log1p(v) if f == "rx_count" else v
    M = np.column_stack([cols[f] for f in BASE])
    if scale is None:
        mu = np.nanmean(M, axis=0)
        sd = np.nanstd(M, axis=0)
        sd[sd == 0] = 1.0
        scale = {"mean": mu.tolist(), "sd": sd.tolist()}
    Z = (M - np.array(scale["mean"])) / np.array(scale["sd"])
    nb = len(LABS)
    Z[:, :nb] = np.clip(Z[:, :nb], -Z_CLIP, Z_CLIP)
    return Z, scale


def fit_normal(Z: np.ndarray, age: np.ndarray, sex: np.ndarray) -> dict:
    """Per-sex mean and covariance of [age_z, base variables] (pairwise complete), made positive definite."""
    out = {}
    for s in ("male", "female"):
        A = np.column_stack([(age[sex == s] - 50) / 15, Z[sex == s]])
        d = pd.DataFrame(A)
        mu = d.mean().to_numpy()
        C = d.cov(min_periods=200).to_numpy()
        C = np.where(np.isnan(C), 0.0, C)
        w, V = np.linalg.eigh((C + C.T) / 2)
        w = np.maximum(w, 1e-3 * w.max())
        C = (V * w) @ V.T
        out[s] = {"mean": mu, "cov": C}
    return out


def impute(Z: np.ndarray, age: np.ndarray, sex: np.ndarray, normal: dict):
    """Conditional mean and variance of each missing base variable given the observed ones and age.

    Rows that share a sex and a missing pattern are solved together."""
    mean = Z.copy()
    var = np.zeros_like(Z)
    full = np.column_stack([(age - 50) / 15, Z])
    miss_all = np.isnan(full)
    keys = {}
    for i in range(len(Z)):
        if miss_all[i].any():
            keys.setdefault((sex[i], miss_all[i].tobytes()), []).append(i)
    for (s_, _), rows in keys.items():
        rows = np.array(rows)
        nm = normal[s_]
        miss = miss_all[rows[0]]
        o = ~miss
        Soo = nm["cov"][np.ix_(o, o)]
        Smo = nm["cov"][np.ix_(miss, o)]
        K = np.linalg.solve(Soo, Smo.T).T
        cm = nm["mean"][miss][None, :] + (full[np.ix_(rows, o)] - nm["mean"][o][None, :]) @ K.T
        cv = np.maximum(np.diag(nm["cov"][np.ix_(miss, miss)] - K @ Smo.T), 0)
        idx = np.where(miss)[0] - 1
        mean[np.ix_(rows, idx)] = cm
        var[np.ix_(rows, idx)] = cv[None, :]
    return mean, var


def design(Zm: np.ndarray, Zv: np.ndarray, with_background: bool = True) -> pd.DataFrame:
    cols = {}
    for j, f in enumerate(BASE):
        if not with_background and f in BACKGROUND:
            continue
        cols[f] = Zm[:, j]
    for f in QUAD:
        j = BASE.index(f)
        cols[f + "^2"] = np.clip(Zm[:, j] ** 2 + Zv[:, j], 0, 16)
    return pd.DataFrame(cols)


def spline(a: np.ndarray) -> np.ndarray:
    a = np.asarray(a, dtype=float)
    return np.column_stack([a - 60] + [np.maximum(a - k, 0) for k in KNOTS])


def person_years(df: pd.DataFrame, lp: np.ndarray, step: float = 1.0) -> pd.DataFrame:
    rows = []
    for i, r in enumerate(df.itertuples()):
        fu = r.PERMTH_EXM / 12.0
        t = 0.0
        while t < fu - 1e-9:
            dt = min(step, fu - t)
            died = 1.0 if (r.MORTSTAT == 1 and t + dt >= fu - 1e-9) else 0.0
            rows.append((r.sex == "male", r.entry + t + dt / 2, min(t + dt / 2, T_CAP), dt, died, lp[i]))
            t += dt
    return pd.DataFrame(rows, columns=["male", "age", "t", "exposure", "died", "lp"])


def fit_baseline(py: pd.DataFrame) -> dict:
    import statsmodels.api as sm
    X = []
    for male in (True, False):
        S = spline(py.age.to_numpy()) * (py.male.to_numpy() == male)[:, None]
        X.append(S)
        X.append((py.male.to_numpy() == male).astype(float)[:, None])
    X.append(py.lp.to_numpy()[:, None])
    X.append((py.lp * py.t).to_numpy()[:, None])
    X = np.hstack(X)
    res = sm.GLM(py.died.to_numpy(), X, family=sm.families.Poisson(), offset=np.log(py.exposure.to_numpy())).fit()
    b = res.params
    k = len(KNOTS) + 1
    return {"male": {"slopes": b[0:k].tolist(), "intercept": float(b[k])},
            "female": {"slopes": b[k + 1:2 * k + 1].tolist(), "intercept": float(b[2 * k + 1])},
            "theta": float(b[-2]), "gamma": float(b[-1]), "knots": KNOTS, "t_cap": T_CAP}


def log_h0(base: dict, sex: str, a: np.ndarray) -> np.ndarray:
    p = base[sex]
    return p["intercept"] + spline(a) @ np.array(p["slopes"])


def surv(base: dict, sex: str, age: float, lp: float, years: float, step: float = 0.25) -> float:
    ts = np.arange(0, years, step) + step / 2
    h = np.exp(log_h0(base, sex, age + ts) + lp * (base["theta"] + base["gamma"] * np.minimum(ts, base["t_cap"])))
    return float(np.exp(-h.sum() * step))


def cox_fit(X: np.ndarray, entry: np.ndarray, exit_: np.ndarray, event: np.ndarray, strata: np.ndarray, pen: float) -> np.ndarray:
    """Penalised Cox (Breslow ties) with left truncation and strata; L-BFGS on the mean negative log partial likelihood
    plus 0.5 * pen * |beta|^2. Risk sets {j: entry_j < t <= exit_j} come from cumulative sums over sorted times, so one
    evaluation is O(n p)."""
    from scipy.optimize import minimize
    groups = []
    for s_ in np.unique(strata):
        i = np.where(strata == s_)[0]
        ev = i[event[i] == 1]
        oe = i[np.argsort(exit_[i])]
        on = i[np.argsort(entry[i])]
        t = exit_[ev]
        # number of people with exit >= t, entry >= t (counted from the end of each sorted list)
        a = len(i) - np.searchsorted(exit_[oe], t, side="left")
        b = len(i) - np.searchsorted(entry[on], t, side="left")
        groups.append((ev, oe, on, a, b))
    n_ev = int(event.sum())

    def f(beta):
        lp = X @ beta
        lp = lp - lp.max()
        w = np.exp(lp)
        val, grad = 0.0, np.zeros_like(beta)
        for ev, oe, on, a, b in groups:
            we, wn = w[oe], w[on]
            c0e = np.concatenate([np.cumsum(we[::-1])[::-1], [0.0]])
            c0n = np.concatenate([np.cumsum(wn[::-1])[::-1], [0.0]])
            c1e = np.vstack([np.cumsum((we[:, None] * X[oe])[::-1], axis=0)[::-1], np.zeros((1, X.shape[1]))])
            c1n = np.vstack([np.cumsum((wn[:, None] * X[on])[::-1], axis=0)[::-1], np.zeros((1, X.shape[1]))])
            ie, inn = len(oe) - a, len(on) - b
            S0 = c0e[ie] - c0n[inn]
            S1 = c1e[ie] - c1n[inn]
            val += np.sum(lp[ev] - np.log(S0))
            grad += X[ev].sum(axis=0) - (S1 / S0[:, None]).sum(axis=0)
        return -val / n_ev + 0.5 * pen * beta @ beta, -grad / n_ev + pen * beta

    res = minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 2000, "gtol": 1e-7})
    return res.x


def cindex(time_: np.ndarray, event: np.ndarray, risk: np.ndarray) -> float:
    from lifelines.utils import concordance_index
    return float(concordance_index(time_, -risk, event))


def main() -> None:
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    df = nd.load(nd.TRAIN_CYCLES)
    df = df[df.MORTSTAT.notna() & df.PERMTH_EXM.notna()].copy()
    core = ["albumin", "creatinine", "wbc", "hemoglobin"]
    df = df[df[core].notna().sum(axis=1) >= 2]
    top = ((df.cycle.isin(["C", "D"])) & (df.age_raw >= 85)) | ((~df.cycle.isin(["C", "D"])) & (df.age_raw >= 80))
    df["top_coded"] = top
    df["entry"] = df.age_raw + 0.5
    df["PERMTH_EXM"] = df.PERMTH_EXM.clip(lower=0.5)
    tr = df[df.cycle.isin(TRAIN) & ~df.top_coded].copy()
    te = df[df.cycle.isin(HELD_OUT)].copy()     # held-out: everyone, top-coded at their coded age (85)
    Ztr, scale = prepare(tr)
    normal = fit_normal(Ztr, tr.entry.to_numpy(), tr.sex.to_numpy())
    Zm, Zv = impute(Ztr, tr.entry.to_numpy(), tr.sex.to_numpy(), normal)
    print("imputed", round(time.time() - t0, 1), flush=True)
    Xtr = design(Zm, Zv)
    tr["exit"] = tr.entry + tr.PERMTH_EXM / 12.0
    tr["event"] = (tr.MORTSTAT == 1).astype(int)
    # penaliser by an internal split of the training people (not the held-out cycle)
    ids = tr.SEQN.to_numpy()
    inner = rng.uniform(size=len(tr)) < 0.15
    tune = {}
    Xa = Xtr.to_numpy()
    entry_a, exit_a, ev_a, sx_a = tr.entry.to_numpy(), tr.exit.to_numpy(), tr.event.to_numpy(), tr.sex.to_numpy()
    for pen in (1e-4, 1e-3, 1e-2, 3e-2):
        tt = time.time()
        b = cox_fit(Xa[~inner], entry_a[~inner], exit_a[~inner], ev_a[~inner], sx_a[~inner], pen)
        # concordance within the inner split on the follow-up scale: rank by lp + a Gompertz age term
        risk = Xa[inner] @ b + 0.085 * entry_a[inner]
        tune[pen] = round(cindex(tr.loc[inner, "PERMTH_EXM"].to_numpy(), ev_a[inner], risk), 4)
        print("penalty", pen, tune[pen], round(time.time() - tt, 1), "s", flush=True)
    best = max(tune.values())
    pen = max(p_ for p_, c_ in tune.items() if c_ >= best - 0.0005)   # strongest penalty within 0.0005 of the best C: steadier coefficients on collinear inputs
    beta = pd.Series(cox_fit(Xa, entry_a, exit_a, ev_a, sx_a, pen), index=Xtr.columns)
    lp_tr = Xa @ beta.to_numpy()
    lp_center = float(np.mean(lp_tr))
    lp_tr = lp_tr - lp_center
    print("cox done", round(time.time() - t0, 1), flush=True)
    py = person_years(tr, lp_tr)
    base = fit_baseline(py)
    fit_seconds = round(time.time() - t0, 1)

    # population lp distribution by sex and age (for likelihood ratios against people of the same age and sex)
    pop = {}
    qs = np.arange(0.05, 1.0, 0.1)
    all_train = df[df.cycle.isin(TRAIN)].copy()
    Za, _ = prepare(all_train, scale)
    Zam, Zav = impute(Za, all_train.entry.clip(upper=85.5).to_numpy(), all_train.sex.to_numpy(), normal)
    lp_all = design(Zam, Zav).to_numpy() @ beta.to_numpy() - lp_center
    for s in ("male", "female"):
        rowsq = []
        for a in range(18, 86):
            sel = (all_train.sex.to_numpy() == s) & (np.abs(all_train.age_raw.clip(upper=85).to_numpy() - a) <= 3)
            rowsq.append([round(float(v), 4) for v in np.quantile(lp_all[sel], qs)])
        pop[s] = rowsq

    model = {"schema": "longevity-survival-v2/1", "name": "survival-v2", "tier": "library_reference",
             "labs": [{"name": f, "transform": LABS[f], "unit": nd.FEATURES[f]} for f in LABS],
             "background": BACKGROUND, "base": BASE, "quad": QUAD, "z_clip": Z_CLIP,
             "scale": {"mean": [round(v, 6) for v in scale["mean"]], "sd": [round(v, 6) for v in scale["sd"]]},
             "beta": {k: round(float(v), 6) for k, v in beta.items()}, "lp_center": round(lp_center, 6),
             "normal": {s: {"mean": [round(float(v), 5) for v in normal[s]["mean"]],
                            "cov": [[round(float(v), 6) for v in row] for row in normal[s]["cov"]],
                            "precision": [[round(float(v), 6) for v in row] for row in np.linalg.inv(normal[s]["cov"])]} for s in normal},
             "baseline": base, "population_lp_quantiles": {"ages": [18, 85], "q": qs.round(2).tolist(), **pop},
             "training": {"data": "NHANES 2003-2004, 2007-2018 (cycles C, E-J) with the public-use linked mortality file (deaths through 2019-12-31)",
                          "held_out": "NHANES 2005-2006 (D)", "excluded_cycles": "1999-2000 never loaded; 2001-2002 read only after the model was final, to score it (tools/reference/compare_mortality_2001.py); neither used for fitting, tuning or feature choice",
                          "n_people": int(len(tr)), "deaths": int(tr.event.sum()), "person_years": round(float(py.exposure.sum())),
                          "max_follow_up_years": round(float(tr.PERMTH_EXM.max() / 12), 1), "penalizer": pen, "penalizer_tuning_c": tune,
                          "fit_seconds": fit_seconds, "top_coded_left_out": int(df[df.cycle.isin(TRAIN)].top_coded.sum())}}

    print("baseline done", base["theta"], base["gamma"], round(time.time() - t0, 1), flush=True)
    # ---- held-out validation (cycle D) through the standard-library engine ----
    report = validate(model, te, df, tr, Xtr, rng)
    model["validation"] = report["summary"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(model, fh, separators=(",", ":"))
    REPORT.write_text(json.dumps({"training": model["training"], "baseline": base, **report}, indent=1, ensure_ascii=False, default=float))
    print(json.dumps(report["summary"], indent=1, default=float))
    print("size", OUT.stat().st_size, "seconds", round(time.time() - t0, 1))


def engine_rows(df: pd.DataFrame, with_background: bool = True):
    """Each person as the engine's input: model-unit values by feature name, background answers."""
    out = []
    for r in df.to_dict("records"):
        vals = {f: float(r[f]) for f in LABS if r.get(f) is not None and not (isinstance(r[f], float) and math.isnan(r[f]))}
        bg = {}
        if with_background:
            for f in BACKGROUND:
                v = r.get(f)
                if v is not None and not (isinstance(v, float) and math.isnan(v)):
                    bg[f] = float(v)
        out.append({"age": float(min(r["age_raw"], 85)), "sex": r["sex"], "values": vals, "background": bg})
    return out


def validate(model: dict, te: pd.DataFrame, df: pd.DataFrame, tr: pd.DataFrame, Xtr: pd.DataFrame, rng) -> dict:
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    from lk.run import run as run_method
    time_ = te.PERMTH_EXM.to_numpy() / 12.0
    event = (te.MORTSTAT == 1).to_numpy().astype(int)
    res = {}
    preds = {}
    for name, bgflag in (("v2_full", True), ("v2_labs_body_only", False)):
        p5, p10, p15, lp = [], [], [], []
        for row in engine_rows(te, bgflag):
            o = cv.survival_core(model, row["age"], row["sex"], row["values"], row["background"], horizons=(5, 10, 15))
            p5.append(1 - o["survival"]["5"]); p10.append(1 - o["survival"]["10"]); p15.append(1 - o["survival"]["15"]); lp.append(o["lp"])
        preds[name] = {"p5": np.array(p5), "p10": np.array(p10), "p15": np.array(p15), "lp": np.array(lp)}
    print("engine predictions done", flush=True)
    # age and sex only: the engine with nothing but age and sex
    p10 = [1 - cv.survival_core(model, float(min(a, 85)), s, {}, {}, horizons=(10,))["survival"]["10"] for a, s in zip(te.age_raw, te.sex)]
    preds["age_sex_only"] = {"p10": np.array(p10)}
    # PhenoAge from the library's published method
    lib = Library(REPO)
    ph = []
    names = {"albumin": ("Albumin", "g/L"), "creatinine": ("Creatinine", "umol/L"), "glucose": ("Serum glucose", "mmol/L"),
             "crp": ("C-reactive protein", "mg/L"), "lymphocyte_pct": ("Lymphocyte percent", "%"), "mcv": ("Mean cell volume", "fL"),
             "rdw": ("Red cell distribution width", "%"), "alkaline_phosphatase": ("Alkaline phosphatase", "U/L"), "wbc": ("White blood cell count", "10^9/L")}
    for r in te.to_dict("records"):
        if any(r.get(f) is None or (isinstance(r[f], float) and math.isnan(r[f])) for f in names):
            ph.append(np.nan); continue
        rows = [{"item": n, "value": repr(float(r[f])), "unit": u} for f, (n, u) in names.items()]
        try:
            o = run_method(lib, "accelerated-biological-aging-risk", {"age": float(min(r["age_raw"], 85)), "sex": r["sex"], "measurements": rows})
            ph.append(float(o["outputs"]["phenoage"]["value"]) if o.get("status") == "ok" else np.nan)
        except Exception:  # noqa: BLE001
            ph.append(np.nan)
    ph = np.array(ph)
    print("phenoage done", flush=True)
    ok = ~np.isnan(ph)
    c = {}
    c["v2_full"] = cindex(time_, event, preds["v2_full"]["p10"])
    c["v2_labs_body_only"] = cindex(time_, event, preds["v2_labs_body_only"]["p10"])
    c["age_sex_only"] = cindex(time_, event, preds["age_sex_only"]["p10"])
    c["n"] = int(len(te)); c["deaths"] = int(event.sum())
    c_ph = {"n": int(ok.sum()), "phenoage": cindex(time_[ok], event[ok], ph[ok]),
            "v2_full_same_people": cindex(time_[ok], event[ok], preds["v2_full"]["p10"][ok]),
            "v2_labs_body_only_same_people": cindex(time_[ok], event[ok], preds["v2_labs_body_only"]["p10"][ok]),
            "age_sex_only_same_people": cindex(time_[ok], event[ok], preds["age_sex_only"]["p10"][ok])}
    # calibration at 10 years: everyone in D was followed >= 13 years unless they died
    y10 = ((event == 1) & (time_ <= 10)).astype(int)
    cal = {}
    import statsmodels.api as sm
    for name in ("v2_full", "v2_labs_body_only", "age_sex_only"):
        p = np.clip(preds[name]["p10"], 1e-4, 1 - 1e-4)
        lg = np.log(p / (1 - p))
        fit = sm.GLM(y10, sm.add_constant(lg), family=sm.families.Binomial()).fit()
        dec = pd.qcut(p, 10, labels=False, duplicates="drop")
        table = [{"pred": round(float(p[dec == k].mean()), 3), "obs": round(float(y10[dec == k].mean()), 3), "n": int((dec == k).sum())} for k in range(int(dec.max()) + 1)]
        cal[name] = {"slope": round(float(fit.params[1]), 3), "intercept": round(float(fit.params[0]), 3),
                     "mean_pred": round(float(p.mean()), 4), "observed": round(float(y10.mean()), 4), "deciles": table}
    # band calibration: predicted P(death in 0-5), (5-10], alive at 10 vs observed
    bands = {}
    for name in ("v2_full", "v2_labs_body_only"):
        p5, p10 = preds[name]["p5"], preds[name]["p10"]
        obs = [float(np.mean((event == 1) & (time_ <= 5))), float(np.mean((event == 1) & (time_ > 5) & (time_ <= 10))), float(np.mean(1 - y10))]
        pred = [float(p5.mean()), float((p10 - p5).mean()), float((1 - p10).mean())]
        by_age = {}
        for lo, hi in ((18, 40), (40, 60), (60, 70), (70, 80), (80, 86)):
            s = (te.age_raw.to_numpy() >= lo) & (te.age_raw.to_numpy() < hi)
            by_age[f"{lo}-{hi - 1}"] = {"n": int(s.sum()), "pred_10y_death": round(float(p10[s].mean()), 3), "obs_10y_death": round(float(y10[s].mean()), 3),
                                        "pred_0_5": round(float(p5[s].mean()), 3), "obs_0_5": round(float(np.mean(((event == 1) & (time_ <= 5))[s])), 3)}
        bands[name] = {"bands": ["0-5", "5-10", "10+"], "pred": [round(v, 4) for v in pred], "obs": [round(v, 4) for v in obs], "by_age": by_age}
    # gradient-boosted Cox comparator (xgboost) on the follow-up time scale with age as a feature
    gbm = gbm_comparator(df, te, tr)
    summary = {"held_out": "NHANES 2005-2006 (D)", "c_index": c, "c_index_phenoage_subset": c_ph, "calibration_10y": cal,
               "band_calibration": bands, "gbm_comparator": gbm,
               "clinical_cox_v1": "not available: the library has no earlier clinical Cox model to compare with"}
    return {"summary": summary}


def gbm_comparator(df: pd.DataFrame, te: pd.DataFrame, tr: pd.DataFrame) -> dict:
    import xgboost as xgb
    feats = list(LABS) + BACKGROUND
    def mat(d):
        X = d[feats].to_numpy(dtype=float)
        return np.hstack([X, d[["age_raw"]].to_numpy(dtype=float), (d.sex == "male").to_numpy(dtype=float)[:, None]])
    trn = df[df.cycle.isin(TRAIN)]
    y = np.where(trn.MORTSTAT == 1, trn.PERMTH_EXM / 12.0, -trn.PERMTH_EXM / 12.0)
    rng = np.random.default_rng(1)
    inner = rng.uniform(size=len(trn)) < 0.15
    dtr = xgb.DMatrix(mat(trn[~inner]), label=y[~inner])
    dva = xgb.DMatrix(mat(trn[inner]), label=y[inner])
    params = {"objective": "survival:cox", "eta": 0.03, "max_depth": 3, "subsample": 0.8, "colsample_bytree": 0.8, "min_child_weight": 20,
              "lambda": 1.0, "eval_metric": "cox-nloglik", "nthread": 12}
    b = xgb.train(params, dtr, 3000, evals=[(dva, "val")], early_stopping_rounds=100, verbose_eval=False)
    rng_ = (0, b.best_iteration + 1)
    risk = b.predict(xgb.DMatrix(mat(te)), iteration_range=rng_, output_margin=True)
    t = te.PERMTH_EXM.to_numpy() / 12.0
    e = (te.MORTSTAT == 1).to_numpy().astype(int)
    # 10-year calibration with a Breslow baseline from the training people
    rtr = b.predict(xgb.DMatrix(mat(trn)), iteration_range=rng_, output_margin=True)
    ttr, etr = trn.PERMTH_EXM.to_numpy() / 12.0, (trn.MORTSTAT == 1).to_numpy()
    w = np.exp(rtr - rtr.max())
    order = np.argsort(ttr)
    at_risk = np.cumsum(w[order][::-1])[::-1]
    dead = etr[order] & (ttr[order] <= 10)
    H10 = float(np.sum(1.0 / at_risk[dead])) * math.exp(-rtr.max())
    p10 = np.clip(1 - np.exp(-H10 * np.exp(risk)), 1e-4, 1 - 1e-4)
    y10 = ((e == 1) & (t <= 10)).astype(int)
    import statsmodels.api as sm
    fit = sm.GLM(y10, sm.add_constant(np.log(p10 / (1 - p10))), family=sm.families.Binomial()).fit()
    return {"c_index": round(cindex(t, e, risk), 4), "rounds": int(b.best_iteration + 1),
            "calibration_10y": {"slope": round(float(fit.params[1]), 3), "intercept": round(float(fit.params[0]), 3),
                                "mean_pred": round(float(p10.mean()), 4), "observed": round(float(y10.mean()), 4)},
            "note": "risk score only: without a baseline beyond 16 years of follow-up it cannot give 20-year survival"}


if __name__ == "__main__":
    main()
