"""Validation of `longevity combine` (tools/lk/combine.py): which zero-parameter rule predicts the lifespan effect of two
interventions applied together from their two single effects, and how far off it is.

Registered before any data was read (2026-12-06; kept verbatim in the output under `preregistration`):
  candidates  mult    1+D = (1+a)(1+b)               independent action (log-additive null)
              add     D = a + b, floor -99%
              strong  D = the single effect with the larger |effect| (one masks the other)
              min     D = min(a, b) (the shorter-lived single dominates)
              half    mean of mult and strong (partial masking)
  references  zero (D = 0) and mean ((a+b)/2); never chosen
  rule        lowest mean absolute error (percentage points) over all records; when the paper-clustered bootstrap 95%
              interval of (MAE_best - MAE_mult) contains 0, keep mult (the textbook null, fewest assumptions).
  bands       quantiles of log(1+D) - log(1+D_hat) of the chosen rule, reported as its error band (no parameter is fitted);
              direction against each single (does the combination outlive it?) scored as agreement, in |D_hat - single|
              bins fixed beforehand: <5, 5-15, 15-30, >=30 percentage points.

Data: the C. elegans (taxon 6239) records of the SynergyAge database (Bunu et al., Sci Data 2020, doi
10.1038/s41597-020-0550-5; sqlite file of longevity-genie/bio-mcp-data). Only rows with tax_id = 6239 are read (the SQL
selects them); fly and mouse rows, which another use of this database draws on, are never loaded. A record is a
genotype with exactly two components (`a;b`) whose two single-component genotypes, with the same allele names, were
measured in the same paper at the same temperature; each effect is the database's percent change of mean lifespan
against that paper's wild type (replicate rows of a single averaged). DrugAge (build of 2024-11-29) was checked as a
second source: its export holds no paired single/combination records, so it is not used.

usage: python3 tools/reference/validate_combine.py PATH/synergy-age.sqlite
"""
import collections
import hashlib
import json
import math
import random
import re
import sqlite3
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.lk import combine  # noqa: E402

OUT = ROOT / combine.VALIDATION_FILE
PREREG = ("Registered 2026-12-06 before the validation data were downloaded. Candidates: mult 1+D=(1+a)(1+b); add D=a+b "
          "(floor -99%); strong D=the single with larger |effect|; min D=min(a,b); half=(mult+strong)/2. References (not "
          "selectable): D=0, D=(a+b)/2. Rule: lowest MAE (percentage points) over all records; if the paper-clustered "
          "bootstrap 95% CI of MAE_best-MAE_mult contains 0, keep mult. Pairwise direction and error bands are reported, "
          "not used for the choice. Fly and mouse records of the database are not used.")
CANDIDATES = ("mult", "add", "strong", "min", "half")
REFERENCES = ("ref_zero", "ref_mean")
PAIR_BINS = [(0.0, 5.0), (5.0, 15.0), (15.0, 30.0), (30.0, None)]
MAG_BINS = [(0.0, 10.0), (10.0, 30.0), (30.0, 60.0), (60.0, None)]


def rules():
    m = combine.multiplicative
    return {"mult": m,
            "add": lambda a, b: max(a + b, -99.0),
            "strong": lambda a, b: a if abs(a) >= abs(b) else b,
            "min": lambda a, b: min(a, b),
            "half": lambda a, b: (m([a, b]) + (a if abs(a) >= abs(b) else b)) / 2,
            "ref_zero": lambda a, b: 0.0,
            "ref_mean": lambda a, b: (a + b) / 2}


def _wrap(f, name):
    return (lambda a, b: f([a, b])) if name == "mult" else f


def records(db_path):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    rows = db.execute("SELECT id, name, temp, pmid, effect FROM models WHERE tax_id = 6239").fetchall()
    norm = lambda s: re.sub(r"\s+", "", s or "")
    by = collections.defaultdict(list)
    for r in rows:
        by[(r[3], norm(r[2]), norm(r[1]))].append(r)
    out, seen = [], set()
    for _id, name, temp, pmid, eff in rows:
        if eff is None or not name or name == "wild type":
            continue
        parts = [p for p in name.split(";") if p.strip()]
        if len(parts) != 2:
            continue
        key = (pmid, norm(temp), norm(name))
        if key in seen:
            continue
        singles = []
        for p in parts:
            vals = [x[4] for x in by.get((pmid, norm(temp), norm(p)), []) if x[4] is not None]
            if not vals:
                break
            singles.append(statistics.mean(vals))
        if len(singles) != 2:
            continue
        seen.add(key)
        d = statistics.mean(x[4] for x in by[key] if x[4] is not None)
        if min(singles[0], singles[1], d) <= -100:
            continue
        out.append({"pmid": pmid, "a": singles[0], "b": singles[1], "d": d})
    return out


def mae(rs, f):
    return statistics.mean(abs(f(r["a"], r["b"]) - r["d"]) for r in rs)


def pairwise(rs, f):
    ok = tot = 0.0
    for r in rs:
        p = f(r["a"], r["b"])
        for s in (r["a"], r["b"]):
            obs = r["d"] - s
            if obs == 0:
                continue
            tot += 1
            ok += 0.5 if p == s else float((p > s) == (obs > 0))
    return ok / tot, int(tot)


def _bin(x, bins):
    for lo, hi in bins:
        if lo <= x and (hi is None or x < hi):
            return [lo, hi]
    return None


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    db_path = Path(argv[1])
    recs = records(db_path)
    papers = collections.defaultdict(list)
    for r in recs:
        papers[r["pmid"]].append(r)
    fs = {k: _wrap(f, k) for k, f in rules().items()}
    res = {}
    for k, f in fs.items():
        pw, n = pairwise(recs, f)
        res[k] = {"mae_pp": round(mae(recs, f), 2),
                  "median_abs_error_pp": round(statistics.median(abs(f(r["a"], r["b"]) - r["d"]) for r in recs), 2),
                  "direction_vs_single": round(pw, 3), "direction_pairs": n}
    best = min(CANDIDATES, key=lambda k: res[k]["mae_pp"])
    rng = random.Random(0)
    keys = sorted(papers)
    diffs = []
    for _ in range(2000):
        sample = [r for p in (rng.choice(keys) for _ in keys) for r in papers[p]]
        diffs.append(mae(sample, fs[best]) - mae(sample, fs["mult"]))
    diffs.sort()
    ci = [round(diffs[49], 3), round(diffs[1950], 3)]
    chosen = "mult" if (best == "mult" or ci[0] <= 0 <= ci[1]) else best
    f = fs[chosen]
    resid = sorted(math.log(1 + r["d"] / 100) - math.log(1 + f(r["a"], r["b"]) / 100) for r in recs)
    q = lambda p: round(resid[min(len(resid) - 1, int(p * len(resid)))], 4)
    pair_bins = collections.OrderedDict((tuple(b), [0, 0]) for b in PAIR_BINS)
    for r in recs:
        p = f(r["a"], r["b"])
        for s in (r["a"], r["b"]):
            obs = r["d"] - s
            if obs == 0 or p == s:
                continue
            b = tuple(_bin(abs(p - s), PAIR_BINS))
            pair_bins[b][0] += 1
            pair_bins[b][1] += (p > s) == (obs > 0)
    mag = collections.OrderedDict((tuple(b), []) for b in MAG_BINS)
    for r in recs:
        p = f(r["a"], r["b"])
        mag[tuple(_bin(abs(p), MAG_BINS))].append(abs(p - r["d"]))
    doc = {
        "schema": "longevity-combine-validation/1",
        "preregistration": PREREG,
        "data": {"source": "SynergyAge (Bunu et al., Sci Data 2020, doi 10.1038/s41597-020-0550-5), C. elegans records only",
                 "file_sha256": hashlib.sha256(db_path.read_bytes()).hexdigest(),
                 "records": len(recs), "papers": len(papers),
                 "record": "two-component genotype with both single components (same allele names) in the same paper at the "
                           "same temperature; effects are percent change of mean lifespan against that paper's wild type",
                 "not_used": "fly and mouse records of the same database (never loaded); DrugAge export has no paired "
                             "single/combination records",
                 "median_single_effect_pp": round(statistics.median([r["a"] for r in recs] + [r["b"] for r in recs]), 1),
                 "median_abs_single_effect_pp": round(statistics.median([abs(r["a"]) for r in recs] + [abs(r["b"]) for r in recs]), 1)},
        "results": res,
        "lowest_mae": best,
        "lowest_minus_mult_mae_ci95": ci,
        "chosen": chosen,
        "log_residual_quantiles": {str(p): q(p) for p in (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)},
        "direction_by_gap": [{"gap_pp": list(b), "n": v[0], "agreement": round(v[1] / v[0], 3) if v[0] else None}
                             for b, v in pair_bins.items()],
        "abs_error_by_predicted_size": [{"abs_predicted_pp": list(b), "n": len(v),
                                         "mae_pp": round(statistics.mean(v), 1) if v else None,
                                         "median_abs_error_pp": round(statistics.median(v), 1) if v else None}
                                        for b, v in mag.items()],
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: doc[k] for k in ("lowest_mae", "chosen", "lowest_minus_mult_mae_ci95")}), res["mult"], len(recs))


if __name__ == "__main__":
    main(sys.argv)
