"""NHANES 2001-2002 decedents: when did death come, read from survival v2 two ways. Evaluation only.

Same standing as compare_mortality_2001.py: it scores the finished model (data/reference/survival_v2.json.gz) and
nothing here feeds back into fitting; the horizon (20 years, the longest the model reports) and the bands were fixed
before this ran. Benchmark test individuals (nd.excluded_seqn) are dropped.

Question checked: among people who died during follow-up (up to 18.5 years), which of 0-5, 5-10, 10-15, 15+ years after
the examination did death fall in? Readings compared, each taking the band with the highest probability:
  * unconditional: P(death in each band), the last band "15+" being S(15) (it includes everyone who outlives 15 years);
  * if_dies_within: P(band | death within 20 years), the engine's `if_dies_within` output.
Balanced accuracy (mean recall over the four bands) and plain accuracy, with and without the history answers.
Added 2026-12-02 (bins fixed before this ran, nothing fitted): for the if_dies_within reading with history, the
age-and-sex-only baseline (the same-age, same-sex average curve's highest band, i.e. what age and sex alone say) and how
often the highest band was right by how far it led the second (lead < 0.10, 0.10-0.20, >= 0.20), so that a host can tell
a near tie from a clear call.

usage: python3 tools/reference/check_death_bands_2001.py     (writes death_bands_2001_2002.json next to this file)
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
OUT = Path(__file__).resolve().parent / "death_bands_2001_2002.json"
BANDS = [("0-5", 0.0, 5.0), ("5-10", 5.0, 10.0), ("10-15", 10.0, 15.0), ("15+", 15.0, float("inf"))]


def bacc(gold: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean([np.mean(pred[gold == c] == c) for c in range(len(BANDS))]))


def main() -> None:
    sys.path.insert(0, str(REPO / "tools"))
    from lk import clinical_v2 as cv
    from lk.library import Library
    model = cv.survival_model(Library(REPO))
    df = nd.load(["B"], allow_test=True)
    df = df[~df.SEQN.isin(nd.excluded_seqn())]
    df = df[(df.MORTSTAT == 1) & df.PERMTH_EXM.notna() & (df.age_raw >= 18)]
    years = df.PERMTH_EXM.to_numpy() / 12.0
    gold = np.searchsorted([5.0, 10.0, 15.0], years, side="right")
    res = {"cohort": {"cycle": "NHANES 2001-2002", "who": "adults who died during follow-up", "n": int(len(df)),
                      "max_follow_up_years": round(float(years.max()), 1),
                      "gold_share": {b[0]: round(float(np.mean(gold == i)), 3) for i, b in enumerate(BANDS)}},
           "horizon_years": cv.IF_DIES_HORIZON, "readings": {}}
    LEAD_BINS = [(0.0, 0.10), (0.10, 0.20), (0.20, 1.01)]
    for bg in (True, False):
        unc, cond, base, lead = [], [], [], []
        for row in engine_rows(df, bg):
            core = cv.survival_core(model, row["age"], row["sex"], row["values"], row["background"], bands="0-5,5-10,10-15,15+",
                                    with_population=True)
            c = core["curve"]
            u = cv.band_probs(c, BANDS)
            k = cv.if_dies_within(c, BANDS)["band_probability"]
            unc.append(int(np.argmax(list(u.values()))))
            cond.append(int(np.argmax(list(k.values()))))
            srt = sorted(k.values())
            lead.append(srt[-1] - srt[-2])
            base.append(int(np.argmax(list(core["if_dies_within"]["population_band_probability"].values()))))
        if bg:
            cp, ld, bp = np.array(cond), np.array(lead), np.array(base)
            res["age_sex_only_baseline"] = {"what": "highest band of the same-age, same-sex average (age and sex alone)",
                                            "balanced_accuracy": round(bacc(gold, bp), 3), "accuracy": round(float(np.mean(gold == bp)), 3)}
            res["by_lead"] = {f"{lo:g}-{min(hi, 1):g}": {"share": round(float(np.mean((ld >= lo) & (ld < hi))), 3),
                                                        "right": round(float(np.mean(cp[(ld >= lo) & (ld < hi)] == gold[(ld >= lo) & (ld < hi)])), 3)}
                              for lo, hi in LEAD_BINS}
        for name, pred in (("unconditional", np.array(unc)), ("if_dies_within", np.array(cond))):
            res["readings"][f"{name}, {'with' if bg else 'without'} history"] = {
                "balanced_accuracy": round(bacc(gold, pred), 3), "accuracy": round(float(np.mean(gold == pred)), 3),
                "predicted_share": {b[0]: round(float(np.mean(pred == i)), 3) for i, b in enumerate(BANDS)}}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
