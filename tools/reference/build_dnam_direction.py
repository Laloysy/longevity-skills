"""Build the methylation age-direction table used by `compare-age` from several published blood age EWAS.

Each source gives, per CpG, a test statistic for the association between methylation and chronological age. The
sources are put on one scale (a z statistic) and combined by inverse variance on the correlation scale: for source i
with n_i people, r_i ~ z_i / sqrt(n_i) with variance 1 / n_i, so the pooled r is sum(n_i r_i) / sum(n_i) and the pooled
z is sum(sqrt(n_i) z_i) / sqrt(sum(n_i)) (the sqrt(n)-weighted Stouffer combination).

Sources (none is a LongevityBench source; all CC BY 4.0):
  gs     McCartney et al., Genome Med 2020 (doi 10.1186/s13073-019-0693-z; data doi 10.7488/ds/2709), Generation
         Scotland EPIC, forward limma (M ~ age + covariates); discovery n=2,586 and replication n=4,450;
         z = (t_discovery + t_replication) / sqrt(2), n = 7,036; used only where the two waves agree in sign.
  nsphs  Johansson et al., PLoS One 2013 (doi 10.1371/journal.pone.0067378), Table S1, Northern Sweden Population
         Health Study 450K, beta ~ age + sex + BMI, n=421; z = sign(slope) * Phi^-1(1 - P/2).
  gs23   Bernabeu et al., Genome Med 2023 (doi 10.1186/s13073-023-01161-y; data doi 10.7488/ds/3792), Generation
         Scotland EPIC n=18,413, REVERSE regression age ~ CpG + 20 DNAm PCs + covariates: a partial effect, not a
         marginal one (sign agreement with the forward EWAS is about 50% below |t| 10). Included with --with-gs23,
         which the shipped table uses: on pairs within left-out training series (chosen before the external check) the
         three-source table voted as well as or better than the other two; see docs/dnam-partial-age.md.

A CpG is kept when the pooled |z| >= 4.417 (two-sided P < 1e-5) and no source with |z| >= 4.417 points the other way.

Usage:
  python3 tools/reference/build_dnam_direction.py --atlas ~/longevity-bench-eval/atlas/raw \
      --out data/reference/dnam_age_direction.csv.gz --with-gs23
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import math
from pathlib import Path
from statistics import NormalDist

Z_KEEP = 4.417  # two-sided P = 1e-5
N = {"gs": 7036, "nsphs": 421, "gs23": 18413}
_ND = NormalDist()


def z_from_p(p: float, sign: float) -> float:
    p = max(min(p, 1.0), 1e-300)
    if p < 1e-15:  # Phi^-1 loses precision; use the asymptotic tail expansion
        lp = math.log(p / 2)
        z = math.sqrt(-2 * lp - math.log(-2 * lp) - math.log(2 * math.pi))
    else:
        z = -_ND.inv_cdf(p / 2)
    return math.copysign(z, sign)


def read_gs(path: Path) -> dict:
    out = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            t1, t2 = float(r["Discovery.t"]), float(r["Replication.t"])
            if t1 * t2 <= 0:
                continue
            out[r["ProbeID"]] = (t1 + t2) / math.sqrt(2)
    return out


def read_nsphs(path: Path) -> dict:
    out = {}
    text = path.read_bytes().decode("latin-1").replace("\r\n", "\n").replace("\r", "\n")
    for r in csv.DictReader(io.StringIO(text)):
        try:
            p, b = float(r["P-value"]), float(r["beta"])
        except (KeyError, ValueError):
            continue
        if b != 0 and r["IlmnID"].startswith("cg"):
            out[r["IlmnID"]] = z_from_p(p, b)
    return out


def read_gs23(path: Path) -> dict:
    out = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            se = float(r["cpg_se"])
            if se > 0:
                out[r["cpg"]] = float(r["cpg_beta"]) / se
    return out


def build(atlas: Path, with_gs23: bool):
    srcs = {"gs": read_gs(atlas / "dnam_mccartney2019_gs_agesex" / "Supplementary_Table1_Limma_Age_EWAS_w1w3_Autosomes.csv"),
            "nsphs": read_nsphs(atlas / "dnam_johansson2013_nsphs" / "extracted" / "Supporting_tableS1_rev.csv")}
    if with_gs23:
        srcs["gs23"] = read_gs23(atlas / "dnam_bernabeu2023_gs_ewas" / "ewas_age_linear.tsv")
    cpgs = sorted(set().union(*srcs.values()))
    rows, stats = [], {"candidates": len(cpgs)}
    for c in cpgs:
        have = {k: v[c] for k, v in srcs.items() if c in v}
        z = sum(math.sqrt(N[k]) * v for k, v in have.items()) / math.sqrt(sum(N[k] for k in have))
        if abs(z) < Z_KEEP:
            continue
        if any(abs(v) >= Z_KEEP and v * z < 0 for v in have.values()):
            stats["conflict"] = stats.get("conflict", 0) + 1
            continue
        rows.append((c, round(z, 3), "+".join(sorted(have))))
    stats["kept"] = len(rows)
    for k in srcs:
        stats[f"kept_with_{k}"] = sum(1 for r in rows if k in r[2].split("+"))
    stats["kept_only_nsphs"] = sum(1 for r in rows if r[2] == "nsphs")
    return rows, stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--atlas", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--with-gs23", action="store_true")
    a = ap.parse_args()
    rows, stats = build(a.atlas.expanduser(), a.with_gs23)
    with gzip.open(a.out, "wt", encoding="utf-8", newline="", compresslevel=9) as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["cpg", "z", "sources"])
        w.writerows(rows)
    print(stats)


if __name__ == "__main__":
    main()
