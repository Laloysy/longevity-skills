"""NHANES 2001-2002 all-cause mortality: survival v2 against the library's PhenoAge and chronological age (LinAge2 protocol).

Final evaluation only. This is the only script in the repository that reads 2001-2002, and it scores the finished
model (data/reference/survival_v2.json.gz) after it was fixed: its results were not used to choose the model, the
penalty, the features or any coefficient, and nothing here feeds back into fitting (nhanes_v2_data.load always refuses
1999-2000 and refuses 2001-2002 unless allow_test is passed, which only this script does). The choice of a Cox model
over gradient boosting was structural (boosting on follow-up time gives no 20-year survival), see docs/clinical-v2.md.
Outside the repository, the PhenoAge skill's 2026-10-24 audit read the 1999-2002 public files once for one correlation
(its validation gap_zh); that is unrelated to this comparison.

Cohort, following Fong et al., npj Aging 2025 (LinAge2) where the paper says so:
  * NHANES 2001-2002 participants eligible for mortality linkage, followed through 2019-12-31 (public-use LMF);
  * age 20-84 at the examination (85 is the top code and was excluded in the paper); accidental deaths left out
    (UCOD_LEADING = 004, as in the paper);
  * all nine PhenoAge inputs present, so every score is computed on the same people;
  * 10-year: death within 120 months vs alive at 120 months; "20-year": death at any time in follow-up vs alive at the
    end of follow-up (2001-2002 has 17-19 years, so nobody alive has a full 20 years; the paper's n=2,036 cohort has
    the same limit).
Differences from the paper: it used participants with all 60 LinAge2 parameters (n=2,036, mostly older adults); the
exact age range is not stated in the text. Our cohort is larger and younger, which raises every AUC, chronological age
included; compare the gaps between scores, not the absolute values.

usage: python3 tools/reference/compare_mortality_2001.py     (writes mortality_2001_2002.json next to this file)
"""

from __future__ import annotations

import os

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")   # the many small solves are much slower with threaded BLAS

import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nhanes_v2_data as nd  # noqa: E402
from fit_survival_v2 import engine_rows  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "mortality_2001_2002.json"
PHENO = {"albumin": ("Albumin", "g/L"), "creatinine": ("Creatinine", "umol/L"), "glucose": ("Serum glucose", "mmol/L"),
         "crp": ("C-reactive protein", "mg/L"), "lymphocyte_pct": ("Lymphocyte percent", "%"), "mcv": ("Mean cell volume", "fL"),
         "rdw": ("Red cell distribution width", "%"), "alkaline_phosphatase": ("Alkaline phosphatase", "U/L"), "wbc": ("White blood cell count", "10^9/L")}
LINAGE2 = {"20y (n=2,036, Fig. 1e)": {"LinAge2": 0.8684, "LinAge": 0.8647, "PhenoAge (clinical)": 0.8479, "chronological age": 0.8288},
           "10y (Suppl. Fig. 3, as transcribed in benchmarks/nhanes-mortality/bench.json)": {"LinAge2": 0.8468, "PhenoAge (clinical)": 0.8203, "chronological age": 0.7946}}


def auc(s, y) -> float:
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


def boot(s, y, n=500, seed=1):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() != y[i].max():
            out.append(auc(s[i], y[i]))
    return [round(float(np.quantile(out, 0.025)), 4), round(float(np.quantile(out, 0.975)), 4)]


def boot_diff(a, b, y, n=500, seed=2):
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() != y[i].max():
            d.append(auc(a[i], y[i]) - auc(b[i], y[i]))
    return [round(float(np.quantile(d, 0.025)), 4), round(float(np.quantile(d, 0.975)), 4)]


def main() -> None:
    t0 = time.time()
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    from lk.run import run as run_method
    lib = Library(REPO)
    model = cv.survival_model(lib)
    df = nd.load(["B"], allow_test=True)
    df = df[df.MORTSTAT.notna() & df.PERMTH_EXM.notna()]
    n_linked = len(df)
    df = df[(df.age_raw >= 20) & (df.age_raw <= 84)]
    df = df[~((df.MORTSTAT == 1) & (df.UCOD == 4))]
    df = df.dropna(subset=list(PHENO)).copy()
    ph = []
    for r in df.to_dict("records"):
        rows = [{"item": n, "value": repr(float(r[f])), "unit": u} for f, (n, u) in PHENO.items()]
        o = run_method(lib, "accelerated-biological-aging-risk", {"age": float(r["age_raw"]), "sex": r["sex"], "measurements": rows})
        ph.append(float(o["outputs"]["phenoage"]["value"]) if o.get("status") == "ok" else math.nan)
    df["phenoage"] = ph
    df = df[df.phenoage.notna()]
    scores = {}
    for name, bgflag, only in (("survival_v2_full", True, None), ("survival_v2_labs_body", False, None),
                               ("survival_v2_phenoage_inputs_only", False, list(PHENO))):
        p10, p20, lhaz, lp = [], [], [], []
        for row in engine_rows(df, bgflag):
            vals = {k: v for k, v in row["values"].items() if only is None or k in only}
            o = cv.survival_core(model, row["age"], row["sex"], vals, row["background"], horizons=(10, 20))
            p10.append(1 - o["survival"]["10"]); p20.append(1 - o["survival"]["20"]); lhaz.append(o["log_hazard_at_exam"]); lp.append(o["lp"])
        scores[name] = {"p10": np.array(p10), "p20": np.array(p20), "log_hazard": np.array(lhaz), "lp_without_age": np.array(lp)}
    months = df.PERMTH_EXM.to_numpy()
    died = (df.MORTSTAT == 1).to_numpy()
    age = df.age_raw.to_numpy()
    res = {"cohort": {"cycle": "NHANES 2001-2002", "linked_adults_18plus": int(n_linked), "age_range": "20-84", "n": int(len(df)),
                      "deaths_any": int(died.sum()), "max_follow_up_years": round(float(months.max() / 12), 1),
                      "exclusions": "top-coded 85, accidental deaths, any of the nine PhenoAge inputs missing"},
           "linage2_paper": LINAGE2, "tasks": {}}
    for label, keep_fn, y_fn, horizon in (("10y", lambda: died & (months <= 120) | (months >= 120), lambda: died & (months <= 120), "p10"),
                                          ("20y (all follow-up)", lambda: np.ones(len(died), bool), lambda: died, "p20")):
        for subset, smask in (("20-84", np.ones(len(died), bool)), ("40-84", age >= 40)):
            keep = keep_fn() & smask
            y = y_fn()[keep].astype(int)
            t = {"n": int(keep.sum()), "deaths": int(y.sum())}
            t["chronological age"] = {"auc": round(auc(age[keep], y), 4), "ci95": boot(age[keep], y)}
            t["PhenoAge (library)"] = {"auc": round(auc(df.phenoage.to_numpy()[keep], y), 4), "ci95": boot(df.phenoage.to_numpy()[keep], y)}
            for name, sc in scores.items():
                t[f"{name}: predicted risk ({horizon})"] = {"auc": round(auc(sc[horizon][keep], y), 4), "ci95": boot(sc[horizon][keep], y)}
                t[f"{name}: linear predictor with age (log hazard at exam)"] = {"auc": round(auc(sc["log_hazard"][keep], y), 4)}
                t[f"{name}: linear predictor without age"] = {"auc": round(auc(sc["lp_without_age"][keep], y), 4)}
            full = scores["survival_v2_full"][horizon][keep]
            t["difference survival_v2_full - PhenoAge, ci95"] = boot_diff(full, df.phenoage.to_numpy()[keep], y)
            t["difference survival_v2_labs_body - PhenoAge, ci95"] = boot_diff(scores["survival_v2_labs_body"][horizon][keep], df.phenoage.to_numpy()[keep], y)
            t["difference survival_v2_full - age, ci95"] = boot_diff(full, age[keep], y)
            res["tasks"][f"{label}, age {subset}"] = t
    res["seconds"] = round(time.time() - t0, 1)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
