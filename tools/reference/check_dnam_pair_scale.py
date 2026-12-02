"""Two methylation profiles side by side: does the pair readout hold up, and do its confidence labels match how often
it is right? Evaluation only, on the external series GSE246337 (EPIC v2, 500 adults; not a training series of the
age model, the direction tables or the fusion weights, and not a benchmark test series: the leak check below).

Input form checked: two people's beta values written side by side for the same randomly drawn CpGs (k = 20 and 55 per
pair; at 55 about 16 fall in the age model and 17 in the direction table), pairs drawn at random within the series
with ages at least 1 year apart. Every pair goes through the engine's own two-profile path (assess with panel_text),
so scale judging, gates, vote, posteriors and fusion are all exercised. Reported per confidence label and per bin of
the probability shown to the host: share of pairs, share right; plus how often the two samples were read on
different scales. Fixed before running: series, k, number of pairs (600 per k), seed, bins. Nothing here is fitted.

usage: python3 tools/reference/check_dnam_pair_scale.py [--lib PATH] [--out FILE]
       (default: this checkout; writes dnam_pair_scale_check.json next to this file)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SERIES = Path.home() / "longevity-bench-eval" / "dnam" / "work-r3" / "GSE246337.npz"
EXCLUSION = Path.home() / "longevity-bench-eval" / "splits" / "longevitybench_test_individuals.json"
K_LIST = (20, 55)
N_PAIRS = 600
SEED = 20261202
BINS = [(0.0, 0.1), (0.1, 0.25), (0.25, 0.4), (0.4, 0.6), (0.6, 0.75), (0.75, 0.9), (0.9, 1.01)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", default=str(HERE.parents[1]))
    ap.add_argument("--out", default=str(HERE / "dnam_pair_scale_check.json"))
    a = ap.parse_args()
    sys.path.insert(0, str(Path(a.lib) / "tools"))
    sys.path.insert(0, a.lib)
    from lk import assess
    from lk.library import open_library
    lib = open_library(a.lib)
    ex = json.loads(EXCLUSION.read_text()) if EXCLUSION.is_file() else {}
    if "GSE246337" in set(ex.get("geo_series") or []):
        raise SystemExit("GSE246337 is a benchmark test series: not used")
    z = np.load(SERIES)
    cpgs, ages, m = z["cpgs"], z["ages"].astype(float), z["m"]
    if set(z["samples"].tolist()) & set(ex.get("geo_gsm") or []):
        raise SystemExit("test samples in the series: not used")
    beta = 2.0 ** m / (1.0 + 2.0 ** m)
    rng = np.random.default_rng(SEED)
    res = {"series": "GSE246337", "people": int(len(ages)), "library": a.lib, "pairs_per_k": N_PAIRS, "by_k": {}}
    for k in K_LIST:
        rows = []
        while len(rows) < N_PAIRS:
            i, j = rng.choice(len(ages), 2, replace=False)
            if abs(ages[i] - ages[j]) < 1:
                continue
            pick = rng.choice(len(cpgs), k, replace=False)
            text = "Two blood DNA methylation profiles (beta values):\n" + "\n".join(
                f"{cpgs[p]} (A: {beta[i, p]:.3f}, B: {beta[j, p]:.3f})" for p in pick)
            out = assess.assess(lib, {"panel_text": text})
            pr = out.get("pair") or {}
            ro = pr.get("readouts") or {}
            post = pr.get("age_posterior") or {}
            rows.append({"truth": "A" if ages[i] > ages[j] else "B", "gap": abs(float(ages[i] - ages[j])),
                         "looks": ro.get("looks_older"), "conf": ro.get("confidence"),
                         "p": ro.get("p_A_older"), "share": ro.get("weighted_share_for_A_older"),
                         "posterior": post.get("status") == "ok", "scales": post.get("scales")})
        got = [r for r in rows if r["looks"] in ("A", "B")]
        right = lambda rs: round(float(np.mean([r["looks"] == r["truth"] for r in rs])), 3) if rs else None  # noqa: E731
        by_conf = {c: {"share": round(len([r for r in got if r["conf"] == c]) / len(rows), 3), "right": right([r for r in got if r["conf"] == c])}
                   for c in ("low", "medium", "high")}
        bins = {}
        for lo, hi in BINS:
            rs = [r for r in got if r["p"] is not None and lo <= r["p"] < hi]
            if rs:
                bins[f"{lo:g}-{min(hi, 1):g}"] = {"n": len(rs), "share_A_older": round(float(np.mean([r["truth"] == "A" for r in rs])), 3)}
        with_post = [r for r in got if r["posterior"]]
        res["by_k"][str(k)] = {
            "answered": round(len(got) / len(rows), 3), "right_when_answered": right(got),
            "right_all_pairs": round(sum(r["looks"] == r["truth"] for r in got) / len(rows), 3),
            "by_confidence": by_conf,
            "with_posterior": {"share": round(len(with_post) / len(rows), 3), "right": right(with_post)},
            "vote_only": {"share": round((len(got) - len(with_post)) / len(rows), 3), "right": right([r for r in got if not r["posterior"]])},
            "posterior_on_different_scales": sum(1 for r in with_post if r["scales"] and r["scales"][0] != r["scales"][1]),
            "p_bins_calibration": bins}
        print(k, json.dumps(res["by_k"][str(k)]), flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
