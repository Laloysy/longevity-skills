"""Lab age v2, two people: is P(A older than B) calibrated? Evaluation only, on the held-out cycle (NHANES 2017-2018).

Same-sex pairs of different (top-coded) ages drawn at random from the held-out cycle; P from the engine (clinical_v2.p_older
on the two 18..110 distributions). Inputs: all features, and each person keeping a random subset of 21 items (the
fit report's `items_kept_random` setting). Nothing here feeds back into the model.

usage: python3 tools/reference/check_lab_age_v2_pairs.py     (writes lab_age_v2_pairs.json next to this file)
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
OUT = Path(__file__).resolve().parent / "lab_age_v2_pairs.json"
BUCKETS = ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0001))


def main() -> None:
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    lib = Library(REPO)
    meta = json.loads(gzip.open(REPO / cv.LAB_AGE_FILE).read())
    feats = meta["features"][:-1]
    df = nd.load(["J"])
    df = df[df[["albumin", "creatinine", "wbc", "hemoglobin"]].notna().sum(axis=1) >= 2]
    rng = np.random.default_rng(7)
    res = {"held_out": "NHANES 2017-2018 (J)", "pairs": "same sex, different ages, random", "settings": {}}
    for name, keep in (("all features", None), ("21 items kept at random", 21)):
        people = []
        for r in df.to_dict("records"):
            have = [f for f in feats if r.get(f) is not None and r[f] == r[f]]
            if keep is not None and len(have) > keep:
                have = list(rng.choice(have, keep, replace=False))
            sex = "male" if r["sex_code"] == 1 else "female"
            _, d = cv.age_distribution(meta, {f: float(r[f]) for f in have}, sex)
            people.append((cv.extend_tail(lib, d, sex)[1], min(r["age"], 80), sex))
        ps, ys = [], []
        while len(ps) < 3000:
            i, j = rng.choice(len(people), 2, replace=False)
            if people[i][1] == people[j][1] or people[i][2] != people[j][2]:
                continue
            ps.append(cv.p_older(people[i][0], people[j][0]))
            ys.append(people[i][1] > people[j][1])
        ps, ys = np.array(ps), np.array(ys)
        conf, right = np.maximum(ps, 1 - ps), (ps > 0.5) == ys
        res["settings"][name] = {"n_pairs": int(len(ps)), "concordance": round(float(right.mean()), 3),
                                 "by_P": {f"{lo:.1f}-{min(hi, 1):.1f}": {"n": int(((conf >= lo) & (conf < hi)).sum()),
                                                                          "right": round(float(right[(conf >= lo) & (conf < hi)].mean()), 3)}
                                          for lo, hi in BUCKETS}}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
