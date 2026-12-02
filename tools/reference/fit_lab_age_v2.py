"""Lab age v2: "what age do these routine labs and body measurements look like", as a distribution over age.

A LightGBM multiclass model over 5-year age bins (18-19, 20-24, ..., 75-79, 80+), trained with random masking of the
inputs so that it works on any subset of the features and treats a missing value as "not measured". The output is the
probability of each bin; the engine spreads each bin's probability evenly over its years (80+ is one point), which
gives a point estimate, a 90% interval, the probability of any age band and P(A older than B).

Data: NHANES 2003-2016 (C-I) train, 2017-2018 (J) held out; adults 18+, not pregnant (nhanes_v2_data.py). Features are
the routine check-up labs and body measurements NHANES has in those cycles (nhanes_v2_data.FEATURES) plus sex; none
was chosen by looking at any benchmark. 1999-2002 are never read.

usage: python3 tools/reference/fit_lab_age_v2.py            (writes data/reference/lab_age_v2.json.gz and a report)
Needs numpy, pandas, lightgbm.
"""

from __future__ import annotations

import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nhanes_v2_data as nd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "reference" / "lab_age_v2.json.gz"
REPORT = Path(__file__).resolve().parent / "lab_age_v2_validation.json"
TRAIN = ["C", "D", "E", "F", "G", "H", "I"]
HELD_OUT = ["J"]
EDGES = [18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80]   # bin k = [EDGES[k], EDGES[k+1]); last = 80+
FEATS = [f for f in nd.FEATURES] + ["sex"]
GROUPS = {   # blocks a real report often lacks as a whole
    "cbc_diff": ["lymphocyte_pct", "monocyte_pct", "neutrophil_pct", "eosinophil_pct", "basophil_pct"],
    "cbc": ["wbc", "rbc", "hemoglobin", "hematocrit", "mcv", "mch", "mchc", "rdw", "platelets", "mpv"],
    "lipids": ["total_cholesterol", "triglycerides", "hdl"],
    "electrolytes": ["sodium", "potassium", "chloride", "bicarbonate", "calcium", "phosphorus"],
    "liver": ["ast", "alt", "ggt", "ldh", "alkaline_phosphatase", "total_bilirubin"],
    "body": ["bmi", "height", "weight", "waist"],
    "bp": ["sbp", "dbp", "pulse"],
    "extra": ["iron", "vitamin_b12", "crp", "hba1c", "uric_acid"],
    "micronutrients_metals": ["vitamin_a", "vitamin_e", "cadmium"],   # measured in only some cycles (2003-2006; cadmium 2003-2018)
}
SEED = 20261130


def age_bin(age: np.ndarray) -> np.ndarray:
    return np.searchsorted(EDGES, np.minimum(age, 80), side="right") - 1


def matrix(df: pd.DataFrame) -> np.ndarray:
    X = df[[f for f in FEATS if f != "sex"]].to_numpy(dtype=float)
    sex = (df["sex"] == "male").to_numpy(dtype=float)[:, None]
    return np.hstack([X, sex])


def mask(X: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Random subsets: each row keeps each feature with its own probability; some rows also lose whole blocks."""
    X = X.copy()
    n, p = X.shape
    keep_p = rng.uniform(0.08, 1.0, size=(n, 1))
    drop = rng.uniform(size=(n, p)) > keep_p
    idx = {f: i for i, f in enumerate(FEATS)}
    for cols in GROUPS.values():
        rows = rng.uniform(size=n) < 0.25
        for c in cols:
            drop[rows, idx[c]] = True
    drop[:, idx["sex"]] = rng.uniform(size=n) < 0.1
    X[drop] = np.nan
    return X


def export(booster) -> dict:
    """LightGBM trees as compact arrays the standard-library engine walks (tools/lk/clinical_v2.py)."""
    dump = booster.dump_model()
    trees = []
    for t in dump["tree_info"]:
        feat, thr, dleft, mtype, left, right, leaf = [], [], [], [], [], [], []

        def walk(node):
            if "leaf_value" in node:
                leaf.append(round(float(node["leaf_value"]), 7))
                return -len(leaf)       # leaves are -1, -2, ...
            i = len(feat)
            feat.append(node["split_feature"]); thr.append(float(node["threshold"]))
            dleft.append(1 if node["default_left"] else 0)
            mtype.append({"None": 0, "Zero": 1, "NaN": 2}[node["missing_type"]])
            left.append(None); right.append(None)
            assert node["decision_type"] == "<="
            left[i] = walk(node["left_child"])
            right[i] = walk(node["right_child"])
            return i

        walk(t["tree_structure"])
        trees.append({"f": feat, "t": thr, "d": dleft, "m": mtype, "l": left, "r": right, "v": leaf})
    return {"num_class": dump["num_class"], "trees": trees}


def predict_exported(model: dict, x: list) -> list:
    """Mirror of the engine's walk, used to check the export."""
    import math
    k = model["num_class"]
    raw = [0.0] * k
    for i, t in enumerate(model["trees"]):
        node = 0
        if not t["f"]:
            raw[i % k] += t["v"][0]
            continue
        while node >= 0:
            v = x[t["f"][node]]
            m = t["m"][node]
            missing = v is None or (isinstance(v, float) and math.isnan(v))
            if m == 2 and missing:
                go_left = t["d"][node] == 1
            elif m == 1 and (missing or v == 0.0):
                go_left = t["d"][node] == 1
            else:
                vv = 0.0 if missing else v
                go_left = vv <= t["t"][node]
            node = t["l"][node] if go_left else t["r"][node]
        raw[i % k] += t["v"][-node - 1]
    top = max(raw)
    e = [math.exp(r - top) for r in raw]
    s = sum(e)
    return [v / s for v in e]


def distribution(P: np.ndarray):
    """Bin probabilities -> per-year probability on 18..80 (80 = 80+)."""
    ages = np.arange(18, 81)
    W = np.zeros((len(EDGES), len(ages)))
    for k in range(len(EDGES)):
        lo = EDGES[k]
        hi = EDGES[k + 1] if k + 1 < len(EDGES) else 81
        W[k, (ages >= lo) & (ages < hi)] = 1.0 / (hi - lo)
    return ages, P @ W


def summary(P: np.ndarray, true_age: np.ndarray) -> dict:
    ages, D = distribution(P)
    est = D @ ages
    cdf = D.cumsum(axis=1)
    lo = ages[(cdf >= 0.05).argmax(axis=1)]
    hi = ages[(cdf >= 0.95).argmax(axis=1)]
    err = np.abs(est - true_age)
    dec_edges = [18, 30, 40, 50, 60, 70, 81]
    dec_p = np.stack([D[:, (ages >= dec_edges[i]) & (ages < dec_edges[i + 1])].sum(axis=1) for i in range(6)], axis=1)
    dec_true = np.searchsorted(dec_edges, true_age, side="right") - 1
    ll = -np.mean(np.log(np.clip(dec_p[np.arange(len(true_age)), dec_true], 1e-9, None)))
    return {"n": int(len(true_age)), "mae": round(float(err.mean()), 2), "median_ae": round(float(np.median(err)), 2),
            "r": round(float(np.corrcoef(est, true_age)[0, 1]), 3),
            "coverage_90": round(float(np.mean((true_age >= lo) & (true_age <= hi))), 3),
            "mean_interval_width": round(float(np.mean(hi - lo)), 1),
            "decade_band_accuracy": round(float(np.mean(dec_p.argmax(axis=1) == dec_true)), 3),
            "decade_band_log_loss": round(float(ll), 3),
            "decade_band_mean_p_true": round(float(np.mean(dec_p[np.arange(len(true_age)), dec_true])), 3)}


def old_reference(te: pd.DataFrame, Xte: np.ndarray, Xr: np.ndarray) -> dict:
    """The v1 Gaussian reference model (data/reference/nhanes_age_reference.json) on the same held-out people."""
    sys.path.insert(0, str(REPO / "tools"))
    from lk import aliases, reference
    from lk.library import Library
    lib = Library(REPO)
    unit = {a: next(iter(t)) for a, t in reference.CONVERT.items()}
    res = {}
    for name, X in (("all_features", Xte), ("routine_checkup_30", Xr)):
        est, lo, hi, true = [], [], [], []
        for i in range(len(X)):
            rows = []
            for j, f in enumerate(FEATS[:-1]):
                if f in unit and f in aliases.ANALYTES and not np.isnan(X[i, j]):
                    rows.append({"item": aliases.ANALYTES[f]["en"][0], "value": repr(float(X[i, j])), "unit": unit[f]})
            out = reference.estimate_age(lib, rows, te.sex.iloc[i])
            if out.get("status") != "ok":
                continue
            est.append(out["outputs"]["age_estimate"]); lo.append(out["outputs"]["interval_90"][0]); hi.append(out["outputs"]["interval_90"][1])
            true.append(te.age.iloc[i])
        est, lo, hi, true = map(np.array, (est, lo, hi, true))
        err = np.abs(est - true)
        res[name] = {"n": int(len(true)), "mae": round(float(err.mean()), 2), "median_ae": round(float(np.median(err)), 2),
                     "r": round(float(np.corrcoef(est, true)[0, 1]), 3), "coverage_90": round(float(np.mean((true >= lo) & (true <= hi))), 3)}
    return res


def main() -> None:
    import lightgbm as lgb
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    df = nd.load(TRAIN + HELD_OUT)
    core = ["albumin", "creatinine", "wbc", "hemoglobin"]
    df = df[df[core].notna().sum(axis=1) >= 2]          # took part in the blood draw
    tr, te = df[df.cycle.isin(TRAIN)], df[df.cycle.isin(HELD_OUT)]
    # missingness that depends on age would teach the model the wrong thing; report it
    miss_check = {}
    for f in FEATS[:-1]:
        m = tr[f].isna()
        if 0.02 < m.mean() < 0.98:
            miss_check[f] = {"missing_share": round(float(m.mean()), 3),
                             "mean_age_missing": round(float(tr.age[m].mean()), 1), "mean_age_present": round(float(tr.age[~m].mean()), 1)}
    ids = tr.SEQN.unique()
    val_ids = set(rng.choice(ids, size=len(ids) // 10, replace=False))
    fit, val = tr[~tr.SEQN.isin(val_ids)], tr[tr.SEQN.isin(val_ids)]
    copies = 5
    Xf = np.vstack([matrix(fit)] + [mask(matrix(fit), rng) for _ in range(copies)])
    yf = np.concatenate([age_bin(fit.age.to_numpy())] * (copies + 1))
    Xv = np.vstack([matrix(val)] + [mask(matrix(val), rng) for _ in range(2)])
    yv = np.concatenate([age_bin(val.age.to_numpy())] * 3)
    params = {"objective": "multiclass", "num_class": len(EDGES), "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 200,
              "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0, "max_bin": 63,
              "verbose": -1, "seed": SEED, "num_threads": 12}
    dtrain = lgb.Dataset(Xf, yf, feature_name=FEATS, free_raw_data=False)
    dval = lgb.Dataset(Xv, yv, reference=dtrain)
    booster = lgb.train(params, dtrain, num_boost_round=1500, valid_sets=[dval],
                        callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(100)])
    fit_seconds = round(time.time() - t0, 1)
    model = export(booster)
    # check the export against LightGBM on held-out rows, masked and unmasked
    Xte = matrix(te)
    Xcheck = np.vstack([Xte[:200], mask(Xte[:200], rng)])
    P_lgb = booster.predict(Xcheck)
    P_exp = np.array([predict_exported(model, [None if np.isnan(v) else float(v) for v in row]) for row in Xcheck])
    export_err = float(np.abs(P_lgb - P_exp).max())
    assert export_err < 1e-5, export_err

    # ---- held-out validation ----
    true = te.age.to_numpy()
    val_rep = {"all_features": summary(booster.predict(Xte), true)}
    guess = np.full(len(true), tr.age.mean())
    val_rep["guess_training_mean"] = {"mae": round(float(np.abs(guess - true).mean()), 2)}
    # missing-item curve: keep k randomly chosen measured items (plus sex) per person
    curve = {}
    meas = np.arange(len(FEATS) - 1)
    for k in (5, 9, 15, 21):
        Xk = Xte.copy()
        for i in range(len(Xk)):
            have = meas[~np.isnan(Xk[i, :-1])]
            if len(have) <= k:
                continue
            drop = rng.choice(have, size=len(have) - k, replace=False)
            Xk[i, drop] = np.nan
        curve[str(k)] = summary(booster.predict(Xk), true)
    curve["all"] = val_rep["all_features"]
    val_rep["items_kept_random"] = curve
    # routine Chinese check-up style panel (fixed list; chosen from what such reports carry, not from any benchmark)
    routine = ["albumin", "alkaline_phosphatase", "urea", "creatinine", "glucose", "total_bilirubin", "uric_acid", "total_cholesterol",
               "triglycerides", "hdl", "alt", "ast", "ggt", "total_protein", "wbc", "rbc", "hemoglobin", "hematocrit", "mcv", "mch",
               "mchc", "rdw", "platelets", "lymphocyte_pct", "neutrophil_pct", "bmi", "height", "weight", "sbp", "dbp"]
    Xr = Xte.copy()
    for j, f in enumerate(FEATS[:-1]):
        if f not in routine:
            Xr[:, j] = np.nan
    val_rep["routine_checkup_30"] = summary(booster.predict(Xr), true)
    val_rep["by_sex"] = {s: summary(booster.predict(Xte[(te.sex == s).to_numpy()]), true[(te.sex == s).to_numpy()]) for s in ("male", "female")}

    val_rep["old_reference_model"] = old_reference(te, Xte, Xr)

    out = {"schema": "longevity-lab-age-v2/1", "name": "lab-age-v2", "tier": "library_reference",
           "method": "LightGBM multiclass over 5-year age bins, trained with random masking of inputs (any subset works)",
           "bins": EDGES, "features": FEATS, "units": {**nd.FEATURES, "sex": "1 male, 0 female"},
           "training": {"data": "NHANES 2003-2004 to 2015-2016 (cycles C-I), adults 18+, not pregnant, took part in the blood draw",
                        "held_out": "NHANES 2017-2018 (J)", "excluded_cycles": "1999-2000 and 2001-2002 not used for fitting, tuning or feature choice (1999-2000 never loaded; 2001-2002 read only by the final mortality comparison, which does not use this model)",
                        "n_train_people": int(len(tr)), "n_held_out": int(len(te)), "rounds": booster.best_iteration or booster.current_iteration(),
                        "augmentation": f"{copies} masked copies per person; each feature kept with a per-row probability U(0.08,1); blocks dropped with p=0.25; sex hidden with p=0.1",
                        "harmonisation": "see tools/reference/nhanes_v2_data.py docstring", "age_top_code": 80,
                        "fit_seconds": fit_seconds, "export_max_abs_error": export_err},
           "ranges": {f: [round(float(tr[f].quantile(0.001)), 4), round(float(tr[f].quantile(0.999)), 4)] for f in FEATS[:-1]},
           "validation": val_rep, "model": model}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(out, fh, separators=(",", ":"))
    rep = {k: v for k, v in out.items() if k != "model"}
    rep["missingness_vs_age"] = miss_check
    REPORT.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print(json.dumps(rep["validation"], indent=1))
    print("trees", len(model["trees"]), "size", OUT.stat().st_size, "seconds", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
