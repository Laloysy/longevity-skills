"""Survival v2, two people who BOTH died during follow-up: who died first. Evaluation only.

Why: check_survival_pairs.py scores random adult pairs whose order is known; most of those differ by decades of age or
have one person still alive, so its concordance (about 0.9) says little about two people of similar age who are both
known to have died, where "who survived longer after the examination" is the same as "who died first". This file
scores the finished model (data/reference/survival_v2.json.gz) on that setting; nothing here feeds back into fitting.

Fixed before this ran (2026-12-02):
  * cohorts: NHANES 2005-2006 (D, held out of fitting) and NHANES 2001-2002 (B, evaluation only, never fitted);
    adults 18+, benchmark test individuals dropped (nd.excluded_seqn);
  * pairs: 4,000 per setting, seed 0; "decedents" = both died during follow-up with different follow-up times (order
    known for certain); "order known" = Harrell's rule as in check_survival_pairs.py (one may still be alive);
  * age-gap strata by round numbers: 0-5, 5-10, 10+ years (the engine reports the stratum matching the input's gap);
  * readings compared, each picking the person it says lives longer:
      R0 unconditional   P(T_A > T_B) from both marginal curves (the engine's current p_outlives);
      R1 age-sex only    R0 with no labs and no history;
      R2 both-die        P(T_A > T_B | both die within H), H = IF_DIES_HORIZON (20 y, the longest horizon the model
                         reports; the same constant the single-person if_dies_within reading uses), from the curves
                         truncated at H and renormalised;
      R2b                R2 with age and sex only;
      R3 hazard now      the one with the lower log hazard at the examination lives longer;
      R4 younger         the younger one lives longer (ties: half);
  * P bins 0.5-0.6 ... 0.9-1.0 for R0 and R2, as for the other pair checks;
  * adoption rule for a both-die reading in the engine: R2 is shown as the reading for "both are known to have died" only
    if, on decedent pairs within 5 years of age, it beats R0 by at least 0.02 in D with the 95% bootstrap interval of the
    difference above 0, and is not worse than R0 in B. Otherwise R0 stays and only these numbers are reported.

usage: python3 tools/reference/check_survival_decedent_pairs.py   (writes survival_v2_decedent_pairs.json next to it)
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
OUT = Path(__file__).resolve().parent / "survival_v2_decedent_pairs.json"
BINS = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
GAPS = [(0.0, 5.0), (5.0, 10.0), (10.0, 200.0)]
N_DRAW = 4000
N_BOOT = 1000


def draw(t, d, age, decedents_only: bool, gap, rng):
    idx = np.flatnonzero(d) if decedents_only else np.arange(len(t))
    pairs, tries = [], 0
    while len(pairs) < N_DRAW and tries < 5_000_000:
        tries += 1
        i, j = (int(x) for x in rng.choice(idx, 2))
        if i == j or not (gap[0] <= abs(age[i] - age[j]) <= gap[1] if gap[0] == 0 else gap[0] < abs(age[i] - age[j]) <= gap[1]):
            continue
        if t[i] < t[j] and d[i]:
            pairs.append((i, j, False))
        elif t[j] < t[i] and d[j]:
            pairs.append((i, j, True))
    return pairs


def main() -> None:
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    model = cv.survival_model(Library(REPO))
    H = cv.IF_DIES_HORIZON
    res = {"why": "two people both known to have died: who died first (= who survived longer after the examination)",
           "horizon_years_for_R2": H, "n_pairs_per_setting": N_DRAW, "cohorts": {}}
    for cycle, allow in (("D", False), ("B", True)):
        df = nd.load([cycle], allow_test=allow)
        df = df[~df.SEQN.isin(nd.excluded_seqn())]
        df = df[df.PERMTH_EXM.notna() & df.MORTSTAT.notna() & (df.age_raw >= 18)].reset_index(drop=True)
        t = df.PERMTH_EXM.to_numpy() / 12.0
        d = (df.MORTSTAT == 1).to_numpy()
        age = np.minimum(df.age_raw.to_numpy(dtype=float), 85.0)
        rows = engine_rows(df, True)
        cache = {}

        def core(k: int, labs: bool):
            key = (k, labs)
            if key not in cache:
                r = rows[k]
                c = cv.survival_core(model, r["age"], r["sex"], r["values"] if labs else {}, r["background"] if labs else {})
                cache[key] = (c["curve"], c["log_hazard_at_exam"])
            return cache[key]

        def trunc(c):
            sh = cv.at(c, H)
            n = int(round(H / cv.STEP))
            return [max(0.0, (x - sh) / (1 - sh)) for x in c[:n + 1]] + [0.0]

        cyc = {"n_adults": int(len(df)), "n_died": int(d.sum()), "max_follow_up_years": round(float(t.max()), 1), "settings": {}}
        rng = np.random.default_rng(0)
        for who in ("decedents", "order known"):
            for gap in GAPS:
                pairs = draw(t, d, age, who == "decedents", gap, rng)
                if len(pairs) < 200:
                    continue
                right = {k: [] for k in ("R0", "R1", "R2", "R2b", "R3", "R4")}
                conf = {"R0": [], "R2": []}
                for i, j, i_longer in pairs:
                    (ci, hi), (cj, hj) = core(i, True), core(j, True)
                    (ai, _), (aj, _) = core(i, False), core(j, False)
                    p = {"R0": cv.p_outlives(ci, cj), "R1": cv.p_outlives(ai, aj),
                         "R2": cv.p_outlives(trunc(ci), trunc(cj)), "R2b": cv.p_outlives(trunc(ai), trunc(aj)),
                         "R3": 0.5 + 0.5 * np.sign(hj - hi), "R4": 0.5 + 0.5 * np.sign(age[j] - age[i])}
                    for k, v in p.items():
                        right[k].append(0.5 if v == 0.5 else float((v > 0.5) == i_longer))
                    for k in conf:
                        conf[k].append(max(p[k], 1 - p[k]))
                r = {k: np.array(v) for k, v in right.items()}
                diff = r["R2"] - r["R0"]
                bs = np.random.default_rng(1)
                boots = [float(diff[bs.integers(0, len(diff), len(diff))].mean()) for _ in range(N_BOOT)]
                s = {"n": len(pairs), "concordance": {k: round(float(v.mean()), 3) for k, v in r.items()},
                     "R2_minus_R0": round(float(diff.mean()), 3),
                     "R2_minus_R0_ci95": [round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3)]}
                for k in conf:
                    cf = np.array(conf[k])
                    s[f"{k}_right_by_P"] = {f"{lo:g}-{min(hi, 1.0):g}": {"n": int(((cf >= lo) & (cf < hi)).sum()),
                                                                          "right": round(float(r[k][(cf >= lo) & (cf < hi)].mean()), 3)
                                                                          if ((cf >= lo) & (cf < hi)).any() else None}
                                            for lo, hi in BINS}
                name = f"{who}, age gap {gap[0]:g}-{gap[1]:g}" if gap[1] < 200 else f"{who}, age gap over {gap[0]:g}"
                cyc["settings"][name] = s
                print(cycle, name, json.dumps({k: s[k] for k in ("n", "concordance", "R2_minus_R0", "R2_minus_R0_ci95")}), flush=True)
        res["cohorts"][{"D": "NHANES 2005-2006 (held out of fitting)", "B": "NHANES 2001-2002 (evaluation only)"}[cycle]] = cyc
    OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
