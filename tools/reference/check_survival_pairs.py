"""Survival v2, two people: how often the person it favours really outlived the other, on the held-out cycle. Evaluation only.

Same standing as check_lab_age_v2_pairs.py: it scores the finished model (data/reference/survival_v2.json.gz) on NHANES
2005-2006 (D), the cycle held out of fitting, and nothing here feeds back into the model. Fixed before this ran: random
pairs of adults (any sex, any ages, 18+), 4,000 pairs drawn with seed 0, kept only when the order is known (the one with
the shorter follow-up died; Harrell's rule), the engine's own P(A survives longer from now) (`p_outlives` over both
marginal curves, as in `compare_survival`), and the P bins 0.5-0.6 ... 0.9-1.0 used for the lab age pairs. Run with the
history answers and without them (labs, body measures, age and sex only), because a host may or may not pass them. Also
the age-and-sex-only reading (the engine with no labs and no history), so the host can see what the labs add.

usage: python3 tools/reference/check_survival_pairs.py     (writes survival_v2_pairs.json next to this file)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nhanes_v2_data as nd  # noqa: E402
from fit_survival_v2 import engine_rows  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "survival_v2_pairs.json"
BINS = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
N_DRAW = 4000


def main() -> None:
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    model = cv.survival_model(Library(REPO))
    df = nd.load(["D"])
    df = df[~df.SEQN.isin(nd.excluded_seqn())]   # individuals that appear in public test sets are left out
    df = df[df.PERMTH_EXM.notna() & df.MORTSTAT.notna() & (df.age_raw >= 18)].reset_index(drop=True)
    t = df.PERMTH_EXM.to_numpy() / 12.0
    d = (df.MORTSTAT == 1).to_numpy()
    rng = np.random.default_rng(0)
    pairs = []
    while len(pairs) < N_DRAW:
        i, j = (int(x) for x in rng.integers(0, len(df), 2))
        if i == j:
            continue
        # order known: the shorter observed time ended in death (and the two times differ)
        if t[i] < t[j] and d[i]:
            pairs.append((i, j, False))       # i died first: j survived longer
        elif t[j] < t[i] and d[j]:
            pairs.append((i, j, True))        # j died first: i survived longer
        else:
            continue
    res = {"held_out": "NHANES 2005-2006 (D), not used in fitting", "pairs": "random adults (any sex, any ages), order known",
           "n_pairs": len(pairs), "settings": {}}
    for name, bg, labs in (("with history", True, True), ("without history", False, True), ("age and sex only", False, False)):
        rows = engine_rows(df, bg)
        curves = {}

        def curve(k: int):
            if k not in curves:
                r = rows[k]
                curves[k] = cv.survival_core(model, r["age"], r["sex"], r["values"] if labs else {}, r["background"])["curve"]
            return curves[k]
        right, conf = [], []
        for i, j, i_longer in pairs:
            p = cv.p_outlives(curve(i), curve(j))
            right.append((p > 0.5) == i_longer if p != 0.5 else 0.5)
            conf.append(max(p, 1 - p))
        right, conf = np.array(right, dtype=float), np.array(conf)
        res["settings"][name] = {
            "concordance": round(float(right.mean()), 3),
            "by_P": {f"{lo:g}-{min(hi, 1.0):g}": {"n": int(((conf >= lo) & (conf < hi)).sum()),
                                                   "right": round(float(right[(conf >= lo) & (conf < hi)].mean()), 3)
                                                   if ((conf >= lo) & (conf < hi)).any() else None}
                     for lo, hi in BINS}}
        print(name, json.dumps(res["settings"][name]), flush=True)
    OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
