"""Lab age v2, one person: how often is the highest-probability age band right, and is the point estimate pulled toward
the middle? Evaluation only, on the held-out cycle (NHANES 2017-2018). Nothing here feeds back into the model.

Band sets fixed before this ran (common ways to cut adult age, not taken from any benchmark):
  10-year: 18-29, 30-39, 40-49, 50-59, 60-69, 70+      15-year: 18-29, 30-44, 45-59, 60-74, 75+      20-year: 18-39, 40-59, 60+
Inputs: all features, and each person keeping a random subset of 21 items (the fit report's `items_kept_random` setting).
Reported per setting and band set: accuracy and balanced accuracy (mean recall over bands) of the band with the highest
probability, recall per band, the mean probability given to each band against the share of people truly in it
(calibration in the large), and the point estimate's mean error by true age group (the pull toward the middle).

usage: python3 tools/reference/check_lab_age_v2_bands.py     (writes lab_age_v2_bands.json next to this file)
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nhanes_v2_data as nd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "lab_age_v2_bands.json"
BAND_SETS = {
    "10-year": [(18, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 200)],
    "15-year": [(18, 30), (30, 45), (45, 60), (60, 75), (75, 200)],
    "20-year": [(18, 40), (40, 60), (60, 200)],
}
AGE_GROUPS = [(18, 30), (30, 45), (45, 60), (60, 75), (75, 200)]


def label(lo: int, hi: int) -> str:
    return f"{lo}+" if hi >= 200 else f"{lo}-{hi - 1}"


def main() -> None:
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    lib = Library(REPO)
    meta = json.loads(gzip.open(REPO / cv.LAB_AGE_FILE).read())
    feats = meta["features"][:-1]
    df = nd.load(["J"])
    df = df[df[["albumin", "creatinine", "wbc", "hemoglobin"]].notna().sum(axis=1) >= 2]
    rng = np.random.default_rng(11)
    res = {"held_out": "NHANES 2017-2018 (J)", "n": int(len(df)), "band_sets": {k: [label(*b) for b in v] for k, v in BAND_SETS.items()},
           "note": "2017-2018 changed the chemistry analyser; on age- and sex-matched values albumin, chloride and bilirubin read "
                   "lower and LDH higher than in 2003-2016, which shifts this cycle's estimates older. These numbers include that "
                   "shift, as a report from another laboratory would.", "settings": {}}
    for name, keep in (("all features", None), ("21 items kept at random", 21)):
        ages, dists, est = [], [], []
        for r in df.to_dict("records"):
            have = [f for f in feats if r.get(f) is not None and r[f] == r[f]]
            if keep is not None and len(have) > keep:
                have = list(rng.choice(have, keep, replace=False))
            sex = "male" if r["sex_code"] == 1 else "female"
            a, d = cv.extend_tail(lib, cv.age_distribution(meta, {f: float(r[f]) for f in have}, sex)[1], sex)
            dists.append(d)
            est.append(sum(x * p for x, p in zip(a, d)))
            ages.append(float(r["age"]))
        grid = np.array(a)
        D, true, est = np.array(dists), np.array(ages), np.array(est)
        out = {"point_estimate_mean_error_by_true_age": {}}
        for lo, hi in AGE_GROUPS:
            m = (true >= lo) & (true < hi)
            out["point_estimate_mean_error_by_true_age"][label(lo, hi)] = round(float((est[m] - true[m]).mean()), 1)
        for bname, bands in BAND_SETS.items():
            P = np.stack([D[:, (grid >= lo) & (grid < hi)].sum(axis=1) for lo, hi in bands], axis=1)
            gold = np.array([next(i for i, (lo, hi) in enumerate(bands) if lo <= t < hi) for t in true])
            pick = P.argmax(axis=1)
            recall = [float(np.mean(pick[gold == i] == i)) for i in range(len(bands))]
            out[bname] = {"accuracy": round(float(np.mean(pick == gold)), 3), "balanced_accuracy": round(float(np.mean(recall)), 3),
                          "chance_balanced": round(1 / len(bands), 3),
                          "most_common_band_accuracy": round(float(np.bincount(gold).max() / len(gold)), 3),
                          "recall": {label(*b): round(x, 3) for b, x in zip(bands, recall)},
                          "mean_probability": {label(*b): round(float(P[:, i].mean()), 3) for i, b in enumerate(bands)},
                          "true_share": {label(*b): round(float(np.mean(gold == i)), 3) for i, b in enumerate(bands)}}
        res["settings"][name] = out
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
