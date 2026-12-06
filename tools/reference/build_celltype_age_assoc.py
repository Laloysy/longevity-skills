"""Per-gene age association inside sorted blood cell types, from single-cell data (training side; numpy, pandas, scipy,
cellxgene_census).

Why: a question about one cell type (say CD8+ T cells) needs that cell type's own age association. Whole blood changes
with age partly because its cell make-up changes (fewer naive T cells, more myeloid cells), and that can run opposite to
the change inside any one cell type. GTEx has no sorted cells, so the lookup used to read whole blood for them.

Data (public, CC BY 4.0, no access application): OneK1K (Yazar et al. 2022 Science, doi 10.1126/science.abf3041),
peripheral blood mononuclear cells of 981 healthy donors aged 19-97 (10x 3' v2), read through the CELLxGENE Census
(release 2025-11-08, dataset 3faad104-2ab8-4434-816d-474d8d2641db) with the cell-type labels the authors deposited.

Method (fixed before any check against questions): raw UMI counts are summed per donor and cell group (pseudobulk;
groups below, defined by lineage, not by results). A donor-group with fewer than MIN_CELLS cells is dropped. Per group:
log2(counts per million + 1) regressed on age (years) with sex as covariate; genes kept when their mean CPM in the group
is at least 1 and they are counted in at least half the donors. The age t-statistic is written as z (rounded to 0.1,
capped at +-40); n = donors. Groups include the within-lineage shift of subsets with age (for example naive to memory
inside CD8+ T cells), as a sorted-cell experiment would.

Cultured dermal fibroblasts (same fit; FPKM in place of CPM, one row per gene symbol from its best-expressed RefSeq
transcript): Fleischer et al. 2018 Genome Biology (doi 10.1186/s13059-018-1599-6), primary fibroblast lines of 133
healthy donors aged 1-96 (GEO GSE113957, GSE113957_fpkm.txt.gz in <omics>/fleischer2018/); the progeria (HGPS) lines are
dropped. GTEx has its own cultured-fibroblast tissue; the two are independent and are checked against each other.

Stage 1 (--pull) streams the counts and writes the pseudobulk to <omics>/onek1k/ (outside the repository); stage 2
(default) fits and writes data/reference/celltype_age_assoc.csv.gz and .json.

usage: python3 tools/reference/build_celltype_age_assoc.py --pull ; python3 tools/reference/build_celltype_age_assoc.py
"""
import argparse
import gzip
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hgnc_map import HGNC_Map, OMICS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT_CSV = ROOT / "data" / "reference" / "celltype_age_assoc.csv.gz"
OUT_JSON = ROOT / "data" / "reference" / "celltype_age_assoc.json"
CENSUS = "2025-11-08"
DATASET = "3faad104-2ab8-4434-816d-474d8d2641db"
SOURCE = "onek1k"
PB_DIR = Path(OMICS) / "onek1k"
MIN_CELLS = 10

# cell group -> deposited cell-type labels (lineage groups; the broad ones contain the narrow ones)
CD8 = ["naive thymus-derived CD8-positive, alpha-beta T cell", "effector memory CD8-positive, alpha-beta T cell",
       "central memory CD8-positive, alpha-beta T cell"]
CD4 = ["naive thymus-derived CD4-positive, alpha-beta T cell", "central memory CD4-positive, alpha-beta T cell",
       "effector memory CD4-positive, alpha-beta T cell", "regulatory T cell", "CD4-positive, alpha-beta cytotoxic T cell"]
B = ["naive B cell", "memory B cell", "transitional stage B cell", "plasmablast"]
NK = ["natural killer cell", "CD16-negative, CD56-bright natural killer cell, human"]
MONO = ["CD14-positive monocyte", "CD14-low, CD16-positive monocyte"]
DC = ["conventional dendritic cell", "plasmacytoid dendritic cell"]
GROUPS = {
    "cd8_t_cell": CD8,
    "cd8_naive_t_cell": CD8[:1],
    "cd8_memory_t_cell": CD8[1:],
    "cd4_t_cell": CD4,
    "cd4_naive_t_cell": CD4[:1],
    "cd4_memory_t_cell": CD4[1:3],
    "regulatory_t_cell": ["regulatory T cell"],
    "t_cell": CD8 + CD4 + ["gamma-delta T cell", "mucosal invariant T cell"],
    "b_cell": B,
    "nk_cell": NK,
    "monocyte": MONO,
    "cd14_monocyte": MONO[:1],
    "cd16_monocyte": MONO[1:],
    "dendritic_cell": DC,
    "pbmc": None,   # every cell
}


def pull(part=0, parts=1):
    import cellxgene_census as cc
    import scipy.sparse as sp
    import tiledbsoma as soma
    PB_DIR.mkdir(parents=True, exist_ok=True)
    c = cc.open_soma(census_version=CENSUS)
    exp = c["census_data"]["homo_sapiens"]
    allobs = exp.obs.read(value_filter=f"dataset_id == '{DATASET}'",
                          column_names=["soma_joinid", "donor_id", "development_stage", "sex", "cell_type"]).concat().to_pandas()
    allobs = allobs.sort_values("soma_joinid").reset_index(drop=True)
    donors = sorted(allobs.donor_id.astype(str).unique())
    lo, hi = len(allobs) * part // parts, len(allobs) * (part + 1) // parts
    coords = allobs.soma_joinid.to_numpy()[lo:hi]
    with exp.axis_query("RNA", obs_query=soma.AxisQuery(coords=(coords,))) as q:
        obs = allobs.iloc[lo:hi].reset_index(drop=True)
        var = q.var(column_names=["soma_joinid", "feature_id", "feature_name"]).concat().to_pandas()
        d_idx = {d: i for i, d in enumerate(donors)}
        names = list(GROUPS)
        # cell -> rows (donor x group) it adds to; a cell may count in several nested groups
        cell_rows = {}
        ct = obs.cell_type.astype(str).values
        dn = obs.donor_id.astype(str).map(d_idx).values
        for gi, g in enumerate(names):
            labels = GROUPS[g]
            mask = np.ones(len(obs), bool) if labels is None else np.isin(ct, labels)
            cell_rows[gi] = mask
        jid = obs.soma_joinid.to_numpy()
        order = np.argsort(jid)
        jid_sorted = jid[order]
        vj = var.soma_joinid.to_numpy()
        vorder = np.argsort(vj)
        vj_sorted = vj[vorder]
        nd = len(donors)
        n_rows = len(names) * nd
        # cell -> every (group, donor) row it adds to
        memb_rows, memb_cells = [], []
        for gi in range(len(names)):
            m = np.where(cell_rows[gi])[0]
            memb_rows.append(gi * nd + dn[m])
            memb_cells.append(m)
        G = sp.csr_matrix((np.ones(sum(len(m) for m in memb_cells)),
                           (np.concatenate(memb_rows), np.concatenate(memb_cells))), shape=(n_rows, len(obs)))
        ncell = np.asarray(G.sum(axis=1)).ravel().astype(np.int64)
        G = G.tocsc()
        acc = np.zeros((n_rows, len(var)), dtype=np.float32)
        t0, seen = time.time(), 0
        for tbl in q.X("raw").tables():
            ci = order[np.searchsorted(jid_sorted, tbl["soma_dim_0"].to_numpy())]
            gj = vorder[np.searchsorted(vj_sorted, tbl["soma_dim_1"].to_numpy())]
            v = tbl["soma_data"].to_numpy().astype(np.float64)
            cells, local = np.unique(ci, return_inverse=True)
            M = sp.csr_matrix((v, (local, gj)), shape=(len(cells), len(var)))
            R = (G[:, cells] @ M).tocoo()
            acc[R.row, R.col] += R.data
            seen += len(v)
            print(f"part {part}: {seen / 1e6:.0f}M values, {time.time() - t0:.0f}s", flush=True)
    np.savez_compressed(PB_DIR / f"part{part}of{parts}.npz", counts=acc, ncell=ncell)
    if part:
        return
    var.to_csv(PB_DIR / "genes.csv", index=False)
    don = allobs.groupby(allobs.donor_id.astype(str)).agg(stage=("development_stage", "first"), sex=("sex", "first"))
    don = don.loc[donors]
    don["age"] = don.stage.astype(str).str.extract(r"(\d+)-year")[0].astype(float).values
    don.to_csv(PB_DIR / "donors.csv")
    json.dump({"groups": names, "donors": donors, "parts": parts, "census": CENSUS, "dataset": DATASET},
              open(PB_DIR / "layout.json", "w"))


def _ols_z(Y, age, sexm):
    D = np.column_stack([np.ones(len(age)), age, sexm])
    beta, *_ = np.linalg.lstsq(D, Y, rcond=None)
    resid = Y - D @ beta
    s2 = (resid ** 2).sum(axis=0) / (len(age) - D.shape[1])
    se = np.sqrt(s2 * np.linalg.inv(D.T @ D)[1, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        return beta[1], np.clip(beta[1] / se, -40, 40)


def _age_from_label(lab):
    import re
    m = re.match(r"\d+_(\d+)\s*(?:yr|ys|y)?s?\s*(?:(\d+)\s*mos)?", lab, re.I)
    return float(m.group(1)) + (float(m.group(2)) / 12 if m.group(2) else 0.0)


def fit_fibroblasts(hg):
    path = Path(OMICS) / "fleischer2018" / "GSE113957_fpkm.txt.gz"
    df = pd.read_csv(path, sep="\t", compression="gzip")
    samples = [c for c in df.columns[8:] if "hgps" not in c.lower()]
    age = np.array([_age_from_label(c) for c in samples])
    sexw = [c.split("_")[2].lower() for c in samples]
    sexm = np.array([1.0 if w.startswith("m") else 0.0 for w in sexw])
    sym = df["Annotation/Divergence"].astype(str).str.split("|").str[0].map(lambda x: hg.symbol(name=x))
    X = df[samples].to_numpy(dtype=float)
    mean = X.mean(axis=1)
    best = pd.DataFrame({"sym": sym, "mean": mean, "i": np.arange(len(df))}).dropna(subset=["sym"])
    best = best.sort_values("mean", ascending=False).drop_duplicates("sym")
    best = best[(best["mean"] >= 1) & ((X[best.i.to_numpy()] > 0).mean(axis=1) >= 0.5)]
    Y = np.log2(X[best.i.to_numpy()].T + 1)
    b, z = _ols_z(Y, age, sexm)
    rows = [(s, "fibroblast", "fleischer2018", f"{bb:.5g}", "log2FPKM_per_year", f"{round(float(zz), 1):.1f}", len(samples))
            for s, bb, zz in zip(best.sym, b, z) if np.isfinite(zz)]
    meta = {"source": "Fleischer 2018 Genome Biol (doi 10.1186/s13059-018-1599-6), GEO GSE113957", "donors": len(samples),
            "genes": len(rows), "age_range": [float(age.min()), float(age.max())], "excluded": "HGPS lines"}
    print("fibroblast", meta["donors"], meta["genes"], flush=True)
    return rows, meta


def fit():
    lay = json.load(open(PB_DIR / "layout.json"))
    names, donors = lay["groups"], lay["donors"]
    counts, ncell = None, None   # every saved part (parts of different splits may be mixed if they tile the cells)
    for f in sorted(PB_DIR.glob("part*.npz")):
        z = np.load(f)
        c, n = z["counts"].astype(np.float64), z["ncell"]
        counts = c if counts is None else counts + c
        ncell = n if ncell is None else ncell + n
    ncell = ncell.reshape(len(names), len(donors))
    genes = pd.read_csv(PB_DIR / "genes.csv")
    don = pd.read_csv(PB_DIR / "donors.csv", index_col=0).loc[donors]
    hg = HGNC_Map()
    sym = [hg.symbol(name=n, ensembl=e) for e, n in zip(genes.feature_id, genes.feature_name)]
    rows, meta = [], {}
    for gi, g in enumerate(names):
        ok = (ncell[gi] >= MIN_CELLS) & don.age.notna().values & don.sex.isin(["female", "male"]).values
        X = np.asarray(counts[gi * len(donors):(gi + 1) * len(donors)][ok], dtype=np.float64)
        lib = X.sum(axis=1, keepdims=True)
        cpm = X / np.maximum(lib, 1) * 1e6
        expressed = (cpm.mean(axis=0) >= 1) & ((X > 0).mean(axis=0) >= 0.5)
        Y = np.log2(cpm[:, expressed] + 1)
        age = don.age.values[ok]
        sexm = (don.sex.values[ok] == "male").astype(float)
        b1, z = _ols_z(Y, age, sexm)
        idx = np.where(expressed)[0]
        best = {}
        for j, k in enumerate(idx):
            s = sym[k]
            if not s or not np.isfinite(z[j]):
                continue
            mean_cpm = float(cpm[:, k].mean())
            if s not in best or mean_cpm > best[s][2]:   # one row per symbol: the better-expressed feature
                best[s] = (round(float(z[j]), 1), float(b1[j]), mean_cpm)
        for s, (zz, b, m) in best.items():
            rows.append((s, g, SOURCE, f"{b:.5g}", "log2CPM_per_year", f"{zz:.1f}", int(ok.sum())))
        meta[g] = {"labels": GROUPS[g] or "all cells", "donors": int(ok.sum()), "genes": len(best),
                   "age_range": [float(age.min()), float(age.max())], "median_cells_per_donor": float(np.median(ncell[gi][ok]))}
        print(g, meta[g]["donors"], meta[g]["genes"], flush=True)
    frows, fmeta = fit_fibroblasts(hg)
    rows += frows
    meta["fibroblast"] = fmeta
    rows.sort()
    with gzip.open(OUT_CSV, "wt", encoding="utf-8", newline="") as fh:
        fh.write("gene,cell_type,source,effect,effect_unit,z,n\n")
        for r in rows:
            fh.write(",".join(str(x) for x in r) + "\n")
    json.dump({"schema": "longevity-celltype-age-assoc/1", "source": "OneK1K (Yazar 2022 Science, doi 10.1126/science.abf3041), "
               f"CELLxGENE Census {CENSUS} dataset {DATASET}", "licence": "CC BY 4.0",
               "method": __doc__.split("Method (fixed before any check against questions): ")[1].split("\n\nStage 1")[0].replace("\n", " "),
               "min_cells": MIN_CELLS, "covariates": ["sex"], "groups": meta},
              open(OUT_JSON, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true")
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=1)
    a = ap.parse_args()
    pull(a.part, a.parts) if a.pull else fit()
