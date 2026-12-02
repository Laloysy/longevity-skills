"""Leave-one-study-out check of the gene age-direction lookup (tools/lk/gene_age.py).

For every non-GTEx study in tx_age_effects_nongtex.csv.gz, the genes it found changing with age (|z| >= 3) are the
targets; the lookup is run on them for that study's tissue with the study itself left out (GTEx plus the remaining
studies), and once more with no tissue (the across-tissue fallback). Agreement = share of targets whose direction the
lookup gave the same. Results by the lookup's basis and |z| bin, per study, and overall.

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
           "agreement_by_abs_z": table, "per_study": per_study}
    (ROOT / gene_age.VALIDATION_FILE).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
