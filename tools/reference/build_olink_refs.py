"""Plasma protein (Olink Explore) reference files: per-protein age effects merged across CKB and UKB-PPP, and the
published OrganAge coefficients (training side; pandas + openpyxl).

Inputs (all downloaded outside the repository):
  atlas/raw/prot_iona2025_ckb/eTable5_age_rows.csv     Iona et al. 2025, CKB n=2,006: SD per year, SE (CC BY 4.0)
  atlas/raw/prot_sun2023_ukbppp/...MOESM3_ESM.xlsx ST5  Sun et al. 2023, UKB-PPP: age beta (SD per year), SE (CC BY 4.0)
  atlas/raw/prot_sun2023_ukbppp/... ST3                 Olink assay -> gene symbol, UniProt
  atlas/raw/prot_eldjarn2023/ST14_olink_age_sex_corr.csv Eldjarn et al. 2023, UKB-PPP British-Irish: beta per year, p (CC BY 4.0)
  omics/goeminne/*                                       Goeminne et al., Cell Metab 2025 OrganAge (github ludgergoeminne/organAging
                                                         at 5147b03): fold-1 ("instance_0", first row) conventional and organismal
                                                         1st-generation coefficients; Table S3 UKB NPX SDs (standard_deviations.rds)
Outputs:
  data/reference/olink_age_effects_merged.csv.gz  per assay: CKB and UKB SD/year, inverse-variance merge, UKB NPX SD, NPX/year
  data/reference/olink_organage_goeminne2025.json.gz  coefficients, intercepts, NPX SDs

UKB-PPP appears once per protein (Sun ST5 when it lists the protein, else Eldjarn ST14 rescaled by the UKB NPX SD with an
SE recovered from its p value): the two papers analyse the same participants and must not be counted twice.

usage: python3 tools/reference/build_olink_refs.py
"""
import csv
import gzip
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import openpyxl
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[2]
ATLAS = Path(os.path.expanduser("~/longevity-bench-eval/atlas/raw"))
OMICS = Path(os.environ.get("LONGEVITY_OMICS", os.path.expanduser("~/longevity-bench-eval/omics")))
GOE = OMICS / "goeminne"
OUT = ROOT / "data" / "reference"


def f(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def read_sds():
    """Table S3 full-model UKB NPX SDs via R (the .rds is the authors' file)."""
    out = subprocess.run(["Rscript", "-e", f's<-readRDS("{GOE}/standard_deviations.rds"); write.csv(data.frame(p=names(s),sd=as.numeric(s)), stdout(), row.names=FALSE)'],
                         check=True, capture_output=True, text=True).stdout
    return {r["p"]: float(r["sd"]) for r in csv.DictReader(out.splitlines())}


def coefs(path):
    rows = list(csv.reader(open(path)))
    head, first = rows[0], rows[1]  # first row = fold 1, the authors' recommended model
    c = {h: float(v) for h, v in zip(head, first) if v not in ("", "NA")}
    return c.pop("Intercept"), {k: v for k, v in c.items() if v != 0.0}


def main():
    wb = openpyxl.load_workbook(ATLAS / "prot_sun2023_ukbppp/41586_2023_6592_MOESM3_ESM.xlsx", read_only=True)
    assay_gene, assay_uniprot = {}, {}
    for r in wb["ST3"].iter_rows(min_row=4, values_only=True):
        if r[0]:
            assay_gene[str(r[2]).upper()] = str(r[4])
            assay_uniprot[str(r[2]).upper()] = str(r[5])
    sun = {}
    for r in wb["ST5"].iter_rows(min_row=6, values_only=True):
        if r[0] and f(r[2]) is not None and f(r[3]):
            sun[str(r[0]).split(":")[0].upper()] = (f(r[2]), f(r[3]))
    eld = {}
    with open(ATLAS / "prot_eldjarn2023/ST14_olink_age_sex_corr.csv") as fh:
        next(fh), next(fh)
        for r in csv.DictReader(fh):
            b, p = f(r["beta_age_bi"]), f(r["pval_age_bi"])
            g = r["gene_name"] if r["gene_name"] not in ("", "NA") else None
            if b is None or p is None:
                continue
            key = None
            for a, u in assay_uniprot.items():  # join on UniProt (gene_name is NA for some assays)
                if u == r["uniprot"]:
                    key = a
                    break
            key = key or (g.upper() if g else None)
            if key:
                eld[key] = (b, p)
    ckb = {}
    with open(ATLAS / "prot_iona2025_ckb/eTable5_age_rows.csv") as fh:
        for r in csv.DictReader(fh):
            if r["sex"] == "All" and r["adjustment"] == "Main" and r["exposure"] == "Age":
                ckb[r["gene"].upper()] = (f(r["estimate"]), f(r["se"]), f(r["p"]))
    sds = read_sds()
    sds_u = {k.upper(): v for k, v in sds.items()}
    keys = sorted(set(ckb) | set(sun) | set(eld))
    rows = []
    for k in keys:
        c = ckb.get(k)
        npx_sd = sds_u.get(k)
        if k in sun:
            ub, use, usrc = sun[k][0], sun[k][1], "sun2023_st5"
        elif k in eld and npx_sd:
            b, p = eld[k]
            z = norm.isf(max(p, 1e-300) / 2)
            ub = b / npx_sd
            use = abs(ub) / z if z > 0 else None
            usrc = "eldjarn2023_st14_rescaled"
        else:
            ub = use = usrc = None
        parts = [(c[0], c[1]) for c in [c] if c and c[0] is not None and c[1]] + ([(ub, use)] if ub is not None and use else [])
        if not parts:
            continue
        w = [1 / s ** 2 for _, s in parts]
        b = sum(wi * bi for wi, (bi, _) in zip(w, parts)) / sum(w)
        se = 1 / math.sqrt(sum(w))
        rows.append({"assay": k, "gene": assay_gene.get(k, k), "uniprot": assay_uniprot.get(k, ""),
                     "ckb_sd_per_year": c[0] if c else None, "ckb_se": c[1] if c else None,
                     "ukb_sd_per_year": ub, "ukb_se": use, "ukb_source": usrc or "",
                     "sd_per_year": b, "se": se, "z": b / se, "ukb_npx_sd": npx_sd,
                     "npx_per_year": b * npx_sd if npx_sd else None})
    OUT.mkdir(parents=True, exist_ok=True)
    cols = list(rows[0])
    with gzip.open(OUT / "olink_age_effects_merged.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow([("" if r[c] is None else (f"{r[c]:.5g}" if isinstance(r[c], float) else r[c])) for c in cols])
    models = {}
    for name, fn in (("conventional", "Conventional_coefs_GTEx_4x_FC.csv"), ("organismal", "Organismal_coefs_GTEx_4x_FC.csv")):
        icpt, cf = coefs(GOE / fn)
        models[name] = {"intercept": icpt, "coefficients": {k: float(f"{v:.6g}") for k, v in sorted(cf.items())}}
    doc = {"schema": "longevity-olink-organage/1",
           "source": "Goeminne LJE et al., Cell Metab 2025;37:205-222, doi 10.1016/j.cmet.2024.10.005; coefficients = Table S1A, "
                     "fold 1 (github.com/ludgergoeminne/organAging commit 5147b0301ec7f4abdb10ef650d04f47454ddc8fd, "
                     "data/output_Python/instance_0/chronological_models/*_coefs_GTEx_4x_FC.csv, first row); NPX SDs = Table S3 (data/rds/standard_deviations.rds)",
           "licence": "Academic / non-commercial licence of the organAging repository (commercial use needs a licence from the authors)",
           "trained_on": "UK Biobank Olink Explore 3072 NPX, n=44,952 (elastic net, chronological age)",
           "how_to_apply": "predicted age = intercept + sum(coefficient x NPX); absent proteins contribute 0 (authors' Example_Script.R)",
           "models": models, "ukb_npx_sd": {k: round(v, 5) for k, v in sorted(sds.items())}}
    with gzip.open(OUT / "olink_organage_goeminne2025.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    n_both = sum(1 for r in rows if r["ckb_sd_per_year"] is not None and r["ukb_sd_per_year"] is not None)
    print(json.dumps({"assays": len(rows), "with_ckb_and_ukb": n_both, "ukb_from_sun": sum(r["ukb_source"] == "sun2023_st5" for r in rows),
                      "ukb_from_eldjarn": sum(r["ukb_source"].startswith("eldjarn") for r in rows),
                      "models": {k: len(v["coefficients"]) for k, v in models.items()}, "sds": len(sds)}), file=sys.stderr)


if __name__ == "__main__":
    main()
