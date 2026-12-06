"""Leave-one-study-out check of the gene age-direction lookup (tools/lk/gene_age.py).

For every non-GTEx study in tx_age_effects_nongtex.csv.gz, the genes it found changing with age (|z| >= 3) are the
targets; the lookup is run on them for that study's tissue with the study itself left out (GTEx plus the remaining
studies), and once more with no tissue (the across-tissue fallback). Agreement = share of targets whose direction the
lookup gave the same. Results by the lookup's basis and |z| bin, per study, and overall.

Cell types. Blood cell types are answered through whole blood (a stand-in, `bulk_tissue_for_cell_type`); its check
is the agreement of that reading with genes found changing with age (|z| >= 3) inside the cell type by independent data:
OneK1K single-cell lineage groups (celltype_age_assoc.csv.gz) and, through the per-study loop, the Reynolds 2015 sorted
CD4+ T cells and monocytes (each left out of the reading). A cell type with no table (`across_tissues_fallback_for_cell_type`)
is checked the same way with the across-tissue merge, on the OneK1K and Fleischer targets. Cultured fibroblasts have two
independent datasets (GTEx, Fleischer 2018); each one's |z| >= 3 genes are checked against the other's sign, and that
agreement is the check of a fibroblast answer (`cell_type_own_data`). A cell-type answer whose check at its |z| is below
0.70, or unmeasured, is labelled a weak hint (gene_age.WEAK_BELOW; the threshold is the one the output's reading guide
already used, set before these checks were run). The whole-blood check is measured on blood cell types only; it is the
only measured case of a bulk tissue standing in for one of its cell types and is used for the others too.

Sources that the engine may hold out in evaluation mode for some benchmark (data/benchmarks.json `held_out_rows`) are
left out here as both targets and predictors, so the numbers describe the lookup as it runs there too.

usage: python3 tools/reference/validate_gene_age.py
"""
import collections
import csv
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.lk import gene_age  # noqa: E402
from tools.lk.library import open_library  # noqa: E402

TARGET_Z = 3.0
CELL_TARGETS = {("onek1k", "cd8_t_cell"): "CD8+ T cells", ("onek1k", "cd4_t_cell"): "CD4+ T cells",
                ("onek1k", "b_cell"): "B cells", ("onek1k", "nk_cell"): "NK cells", ("onek1k", "monocyte"): "monocytes",
                ("fleischer2018", "fibroblast"): "skin fibroblasts"}
NO_TABLE_CELL = "unlisted cells"   # cell-type words that map to no table: the across-tissue merge for a cell type
TISSUE_WORDS = {"blood": "whole blood", "t_cell": "T cells", "monocyte": "monocytes", "muscle": "skeletal muscle",
                "adipose": "adipose", "skin": "skin", "kidney": "kidney", "lcl": "lymphoblastoid cells"}
STUDY_TISSUE = {"peters2015_frontal_cortex": "frontal cortex", "peters2015_cerebellum": "cerebellum"}


def held_everywhere():
    doc = json.loads((ROOT / "data" / "benchmarks.json").read_text())
    out = set()
    for b in doc.get("benchmarks", []):
        for s in ((b.get("held_out_rows") or {}).get(gene_age.STUDY_DATASET) or {}).get("sources") or []:
            out.add(s)
    return sorted(out)


def main():
    lib = open_library(str(ROOT))
    held = held_everywhere()
    by_study = collections.defaultdict(list)
    with gzip.open(ROOT / gene_age.STUDY_FILE, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if gene_age._held(r["source"], held):
                continue
            z = float(r["z"])
            if abs(z) >= TARGET_Z:
                by_study[(r["source"], r["tissue"])].append((r["gene"], 1 if z > 0 else -1))
    tally = collections.defaultdict(lambda: [0, 0])          # (basis, bin) -> [agree, n]
    per_study = {}
    for (src, tis), targets in sorted(by_study.items()):
        words = STUDY_TISSUE.get(src) or TISSUE_WORDS.get(tis)
        if not words or len(targets) < 20:
            continue
        genes = sorted({g for g, _ in targets})
        truth = dict(targets)
        stats = {}
        for mode, tissue in (("tissue", words), ("fallback", None)):
            out = gene_age.lookup(lib, genes, tissue, exclude_sources=held + [src])
            agree = n = 0
            for item in out["genes"]:
                if item["status"] != "ok" or item["z"] == 0:
                    continue
                ok = (item["z"] > 0) == (truth[item["symbol"]] > 0) if item["symbol"] in truth else None
                if ok is None:
                    continue
                n += 1
                agree += ok
                b = next(i for i, (lo, hi) in enumerate(gene_age.Z_BINS) if lo <= abs(item["z"]) < hi)
                t = tally[(item["basis"], b)]
                t[0] += ok
                t[1] += 1
            stats[mode] = {"agreement": round(agree / n, 3) if n else None, "n": n}
        per_study[src] = {"tissue_words": words, "targets": len(genes), **stats}
        print(src, per_study[src], flush=True)
    # cell types: own data left out; the lookup now, the whole-blood stand-in, the across-tissue merge
    cell_targets = collections.defaultdict(list)
    cpath = ROOT / gene_age.CELL_FILE
    with gzip.open(cpath, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = (r["source"], r["cell_type"])
            if key in CELL_TARGETS and abs(float(r["z"])) >= TARGET_Z:
                cell_targets[key].append((r["gene"], 1 if float(r["z"]) > 0 else -1))
    per_cell = {}
    for key, targets in sorted(cell_targets.items()):
        words = CELL_TARGETS[key]
        truth = dict(targets)
        genes = sorted(truth)
        stats = {}
        runs = [("fallback", dict(tissue=NO_TABLE_CELL))]
        if key[0] == "onek1k":   # the lookup as it runs for a blood cell type: the whole-blood stand-in
            runs.insert(0, ("now", dict(tissue=words)))
        for mode, kw in runs:
            agree = n = 0
            for i in range(0, len(genes), 400):
                out = gene_age.lookup(lib, genes[i:i + 400], exclude_sources=held + [key[0]], **kw)
                for item in out["genes"]:
                    if item["status"] != "ok" or item["z"] == 0 or item["symbol"] not in truth:
                        continue
                    ok = (item["z"] > 0) == (truth[item["symbol"]] > 0)
                    n += 1
                    if mode == "now" and item["basis"] == "across_tissues_fallback_for_cell_type":
                        agree += ok
                        continue   # counted once, in the fallback run
                    agree += ok
                    b = next(i for i, (lo, hi) in enumerate(gene_age.Z_BINS) if lo <= abs(item["z"]) < hi)
                    t = tally[(item["basis"], b)]
                    t[0] += ok
                    t[1] += 1
            stats[mode] = {"agreement": round(agree / n, 3) if n else None, "n": n}
        per_cell[f"{key[0]}:{key[1]}"] = {"words": words, "targets": len(genes), **stats}
        print(key, per_cell[f"{key[0]}:{key[1]}"], flush=True)
    # cultured fibroblasts: the two independent datasets against each other (each one's |z| >= 3 genes, the other's sign)
    gh = gene_age._gtex_header(lib)
    gj = gh.index("cells_cultured_fibroblasts")
    gtex_f = {}
    with gzip.open(ROOT / gene_age.GTEX_FILE, "rt", encoding="utf-8") as fh:
        r = csv.reader(fh)
        next(r)
        for row in r:
            v = gene_age._num(row[1 + gj])
            if v is not None:
                gtex_f[row[0]] = v
    fl = {}
    with gzip.open(cpath, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["cell_type"] == "fibroblast":
                fl[r["gene"]] = float(r["z"])
    cross = {"fleischer_targets_gtex_sign": [0, 0], "gtex_targets_fleischer_sign": [0, 0]}
    for name, tgt, pred in (("fleischer_targets_gtex_sign", fl, gtex_f), ("gtex_targets_fleischer_sign", gtex_f, fl)):
        for g, zt in tgt.items():
            zp = pred.get(g)
            if abs(zt) < TARGET_Z or not zp:
                continue
            ok = (zp > 0) == (zt > 0)
            cross[name][0] += ok
            cross[name][1] += 1
            b = next(i for i, (lo, hi) in enumerate(gene_age.Z_BINS) if lo <= abs(zp) < hi)
            t = tally[("cell_type_own_data", b)]   # the fibroblast answer combines both; its check is their agreement
            t[0] += ok
            t[1] += 1
    per_cell["fibroblast_cross_dataset"] = {k: {"agreement": round(a / n, 3) if n else None, "n": n} for k, (a, n) in cross.items()}
    print("fibroblast cross", per_cell["fibroblast_cross_dataset"], flush=True)
    # plasma proteins: the UK Biobank-PPP sign against proteins China Kadoorie Biobank found changing (|z| >= 3), by the UKB
    # |z| (two independent cohorts; the engine reports the merged z, whose agreement is at least this at the same |z|)
    with gzip.open(ROOT / gene_age.PROTEIN_FILE, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                ckb = float(r["ckb_sd_per_year"]) / float(r["ckb_se"])
                ukb = float(r["ukb_sd_per_year"])
                z = ukb / float(r["ukb_se"])   # bin by the independent cohort's own |z| (the merged z holds the CKB part)
            except (TypeError, ValueError, ZeroDivisionError):
                continue
            if abs(ckb) < TARGET_Z or ukb == 0:
                continue
            b = next(i for i, (lo, hi) in enumerate(gene_age.Z_BINS) if lo <= abs(z) < hi)
            t = tally[("plasma_protein", b)]
            t[0] += (ukb > 0) == (ckb > 0)
            t[1] += 1
    table = collections.defaultdict(list)
    for (basis, b), (a, n) in sorted(tally.items()):
        lo, hi = gene_age.Z_BINS[b]
        table[basis].append({"abs_z": [lo, None if hi == float("inf") else hi], "agreement": round(a / n, 3), "n": n})
    tis = [v["tissue"] for v in per_study.values() if v["tissue"]["n"]]
    fb = [v["fallback"] for v in per_study.values() if v["fallback"]["n"]]
    pooled = lambda xs: round(sum(x["agreement"] * x["n"] for x in xs) / sum(x["n"] for x in xs), 3) if xs else None
    doc = {"schema": "longevity-gene-age-validation/1",
           "design": f"leave one study out: targets are genes a human non-GTEx study found changing with age (|z| >= {TARGET_Z:g}); "
                     "the lookup is rebuilt without that study; agreement = same direction",
           "held_out_sources": held,
           "summary": {"matched_tissue_agreement": pooled(tis), "matched_tissue_pairs": sum(x["n"] for x in tis),
                       "across_tissue_fallback_agreement": pooled(fb), "fallback_pairs": sum(x["n"] for x in fb),
                       "what": "direction agreement with a left-out human study's significant genes; 0.5 is chance"},
           "agreement_by_abs_z": table, "per_study": per_study, "per_cell_type": per_cell,
           "weak_hint_rule": f"stand-in answers ({', '.join(sorted(gene_age.STAND_IN_KINDS))}) whose checked agreement at their |z| "
                             f"is below {gene_age.WEAK_BELOW} or unmeasured are labelled weak hints"}
    (ROOT / gene_age.VALIDATION_FILE).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
