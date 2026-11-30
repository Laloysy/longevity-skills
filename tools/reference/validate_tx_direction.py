"""External check of the non-GTEx transcript age-direction table on GTEx (training side; pandas).

GTEx v10 public TPM is independent of every study in tx_age_direction_nongtex.csv.gz. All samples of the
LongevityBench GTEx test donors are dropped first (exclusion list read from outside the repository).
Per GTEx tissue:
  sign agreement   genes with |z| >= 3 in the table: share whose Spearman correlation with the age-band midpoint in
                   GTEx has the same sign (all such genes, and those with GTEx p < 0.01)
  pairwise votes   600 random pairs of different donors in different age bands, through the engine's vote
                   (compare.compare_age, modality transcriptomics): full profiles (log1p TPM) and top-400 lists
usage: python3 tools/reference/validate_tx_direction.py [--tissues whole_blood,skin_sun_exposed_lower_leg]
"""
import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fit_gtex_age as F  # noqa: E402
from hgnc_map import HGNC_Map  # noqa: E402
from tools.lk import compare  # noqa: E402
from tools.lk.library import Library  # noqa: E402

DEFAULT = ["whole_blood", "skin_sun_exposed_lower_leg", "skin_not_sun_exposed_suprapubic", "adipose_subcutaneous",
           "adipose_visceral_omentum", "muscle_skeletal", "kidney_cortex", "brain_cerebellum", "brain_frontal_cortex_ba9",
           "cells_ebv-transformed_lymphocytes", "lung", "liver", "thyroid", "artery_tibial", "colon_transverse"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tissues")
    a = ap.parse_args()
    lib = Library(ROOT)
    h = HGNC_Map()
    ages, _ = F.phenotypes()
    drop = F.excluded_donors()
    tissues = a.tissues.split(",") if a.tissues else DEFAULT
    out = {}
    for t in tissues:
        path = F.GTEX / "tpm" / f"gene_tpm_v10_{t}.gct.gz"
        if not path.is_file():
            out[t] = {"skipped": "file not downloaded"}
            continue
        tpm, donors, y, nd = F.load([t], h, ages, drop)
        table_tissue, own = compare.tx_table_for(lib, t)
        ref = compare._load(lib, "transcriptomics").get(table_tissue, {})
        L = np.log1p(tpm.values)
        genes = list(tpm.index)
        gi = {g: i for i, g in enumerate(genes)}
        strong = [g for g, (z, _z, _p) in ref.items() if abs(z) >= 3 and g in gi and np.median(tpm.values[gi[g]]) >= 0.5]
        agree, agree_sig, n_sig = 0, 0, 0
        for g in strong:
            rho, p = spearmanr(L[gi[g]], y)
            if rho != rho:
                continue
            same = (rho > 0) == (ref[g][0] > 0)
            agree += same
            if p < 0.01:
                n_sig += 1
                agree_sig += same
        random.seed(3)
        band = (y - 25) // 10
        pairs = []
        while len(pairs) < 600:
            i, j = random.sample(range(len(y)), 2)
            if band[i] != band[j] and donors[i] != donors[j]:
                pairs.append((i, j))
        keep = [g for g in genes if g in ref]
        ki = [gi[g] for g in keep]
        res = {}
        for mode in ("full_profile", "top400_list"):
            ok, n, far_ok, far_n = 0, 0, 0, 0
            for i, j in pairs:
                if mode == "full_profile":
                    pr = {g: (float(L[k, i]), float(L[k, j])) for g, k in zip(keep, ki)}
                else:
                    ti = np.argsort(-tpm.values[:, i], kind="stable")[:400]
                    tj = np.argsort(-tpm.values[:, j], kind="stable")[:400]
                    la = {genes[k]: 400.0 - r for r, k in enumerate(ti)}
                    lb = {genes[k]: 400.0 - r for r, k in enumerate(tj)}
                    pr = {g: (la.get(g, 0.0), lb.get(g, 0.0)) for g in set(la) | set(lb)}
                v = compare.compare_age(lib, pr, "transcriptomics", t)
                if v.get("status") != "ok" or v["outputs"]["looks_older"] == "tie":
                    continue
                truth = "A" if y[i] > y[j] else "B"
                n += 1
                ok += v["outputs"]["looks_older"] == truth
                if abs(band[i] - band[j]) >= 2:
                    far_n += 1
                    far_ok += v["outputs"]["looks_older"] == truth
            res[mode] = {"pairs_scored": n, "accuracy": round(ok / max(n, 1), 3),
                         "accuracy_bands_2plus_apart": round(far_ok / max(far_n, 1), 3)}
        out[t] = {"table": table_tissue, "tissue_specific_table": own, "samples": int(len(y)),
                  "samples_of_excluded_donors_dropped": nd, "strong_genes_tested": len(strong),
                  "sign_agreement": round(agree / max(len(strong), 1), 3),
                  "sign_agreement_gtex_p_lt_0.01": round(agree_sig / max(n_sig, 1), 3), "genes_gtex_p_lt_0.01": n_sig, **res}
        print(t, json.dumps(out[t]), file=sys.stderr, flush=True)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
