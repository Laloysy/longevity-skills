"""Per-gene age association in every GTEx v10 tissue (training side; numpy, pandas).

Data (public, no access application): GTEx v10 gene TPM by tissue and the subject phenotypes (AGE in 10-year bands,
SEX, DTHHRDY = Hardy death-circumstance scale), as already downloaded for fit_gtex_age.py. Every sample of the held-out
donor list (read from outside the repository) is removed first, as for the age models.

Per tissue and gene: log1p(TPM), centred on each sample's median over the tissue's expressed genes, regressed on age (band midpoint, years) with sex and the Hardy scale (categories,
missing as its own category) as covariates; genes kept when their median TPM in the tissue is at least 1. The age
t-statistic is written as z (rounded to 0.1, capped at +-40). With the 10-year bands the age resolution is coarse; z
gives direction and strength, not an effect size.

Output:
  data/reference/gtex_tx_age_assoc.csv.gz   gene x tissue z (empty = not expressed in that tissue)
  data/reference/gtex_tx_age_assoc.json     per tissue: donors, samples, genes; covariates; exclusion note

usage: python3 tools/reference/build_gtex_age_assoc.py [--jobs 4]
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit_gtex_age import GTEX, MID, OUT, excluded_donors, read_tissue, slug_files  # noqa: E402
from hgnc_map import HGNC_Map  # noqa: E402

MIN_TPM = 1.0       # median TPM for a gene to count as expressed in a tissue (fixed beforehand)
MIN_DONORS = 60     # tissues with fewer usable donors are skipped (same floor as the age models)


def _covariates():
    p = pd.read_csv(GTEX / "meta" / "GTEx_Analysis_v10_Annotations_SubjectPhenotypesDS.txt", sep="\t")
    return {r.SUBJID: (r.AGE, r.SEX, r.DTHHRDY) for r in p.itertuples()}


def job(key):
    hgnc = HGNC_Map()
    cov = _covariates()
    drop = excluded_donors()
    d = read_tissue(key, hgnc)
    donors = ["-".join(c.split("-")[:2]) for c in d.columns]
    keep = [i for i, dn in enumerate(donors) if dn not in drop and dn in cov and cov[dn][0] in MID]
    if len(keep) < MIN_DONORS:
        return key, None, {"samples": len(keep), "skipped": True}
    d = d.iloc[:, keep]
    donors = [donors[i] for i in keep]
    d = d[d.median(axis=1) >= MIN_TPM]
    y = np.log1p(d.to_numpy(dtype=np.float64))                # genes x samples
    y = y - np.median(y, axis=0, keepdims=True)                # relative to each sample's median expressed gene (TPM is
                                                                # compositional; array studies normalise each sample alike)
    age = np.array([MID[cov[dn][0]] for dn in donors], dtype=float)
    sex = np.array([1.0 if cov[dn][1] == 2 else 0.0 for dn in donors])
    hardy = [str(cov[dn][2]) if cov[dn][2] == cov[dn][2] else "na" for dn in donors]
    levels = sorted(set(hardy))
    C = np.column_stack([np.ones(len(donors)), sex] + [np.array([h == lv for h in hardy], float) for lv in levels[1:]])
    # residualise age and every gene on the covariates, then the t of the age slope (df = n - k - 1)
    beta_a = np.linalg.lstsq(C, age, rcond=None)[0]
    ra = age - C @ beta_a
    B = np.linalg.lstsq(C, y.T, rcond=None)[0]
    ry = y - (C @ B).T
    n, k = len(donors), C.shape[1]
    sxx = float(ra @ ra)
    slope = (ry @ ra) / sxx
    resid = ry - np.outer(slope, ra)
    se = np.sqrt((resid ** 2).sum(1) / (n - k - 1) / sxx)
    t = np.where(se > 0, slope / np.where(se > 0, se, 1), 0.0)
    z = pd.Series(np.clip(np.round(t, 1), -40, 40), index=d.index, name=key)
    return key, z, {"donors": len(set(donors)), "samples": n, "genes": int(len(z)), "hardy_levels": levels}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tissues")
    a = ap.parse_args()
    keys = slug_files()
    if a.tissues:
        keys = [k for k in keys if k in set(a.tissues.split(","))]
    t0 = time.time()
    cols, meta = [], {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for key, z, info in ex.map(job, keys):
            meta[key] = info
            if z is not None:
                cols.append(z)
            print(key, info, f"{time.time() - t0:.0f}s", flush=True)
    wide = pd.concat(cols, axis=1).sort_index()
    wide.index.name = "gene"
    wide.to_csv(OUT / "gtex_tx_age_assoc.csv.gz", float_format="%.1f", compression={"method": "gzip", "mtime": 0})
    doc = {"schema": "longevity-gtex-tx-age-assoc/1",
           "source": "GTEx v10 gene TPM and subject phenotypes (public, open access)",
           "model": "log1p(TPM) minus the sample's median over expressed genes ~ age (10-year band midpoint) + sex + Hardy scale (categories); z = t of the age slope",
           "expressed": f"median TPM >= {MIN_TPM:g} in the tissue",
           "excluded": "all samples of a held-out donor list (146 donors; the list is read from outside the repository)",
           "tissues": meta}
    (OUT / "gtex_tx_age_assoc.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
