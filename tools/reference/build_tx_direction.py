"""Per-gene, per-tissue age effects in human tissues from studies that did not use GTEx (training side; pandas).

Reads the supplementary tables already downloaded to ~/longevity-bench-eval/atlas/raw/ (see the atlas manifest; every
source here is CC BY or CC0 and none is GTEx-derived), harmonises gene names to HGNC approved symbols, converts every
statistic to a signed z (sign = direction with age) and writes:

  data/reference/tx_age_effects_nongtex.csv.gz   one row per gene x tissue x source: effect, unit, SE, p, z, n
  data/reference/tx_age_direction_nongtex.csv.gz one row per gene x tissue: Stouffer z (weights sqrt n), sources;
                                                 tissue "any" = across all tissues (fallback, low confidence)
  data/reference/gene_aliases.json.gz            alias / previous symbol / MT spelling -> approved symbol

GTEx-derived tables in the atlas (Yang 2015, Chatsirisupachai 2019, Jia 2018, Ren 2020, Yamamoto 2022, the GTEx
columns of Su 2015) are not read. maglab AgeingSignatures2020 has no licence and is mostly rodent: not used.

usage: python3 tools/reference/build_tx_direction.py
"""
import gzip
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hgnc_map import HGNC_Map  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = Path(os.path.expanduser("~/longevity-bench-eval/atlas/raw"))
OUT = ROOT / "data" / "reference"
H = HGNC_Map()
ROWS = []
DROPPED = defaultdict(int)


def z_from_p(p, sign):
    try:
        p = float(str(p).replace(",", "."))
    except ValueError:
        return None
    if not p == p or sign == 0:
        return None
    p = min(max(p, 1e-300), 1.0)
    return math.copysign(float(norm.isf(p / 2)), sign)


def add(source, tissue, gene=None, ensembl=None, effect=None, unit="", se=None, p=None, z=None, n=None):
    sym = H.symbol(gene, ensembl)
    if sym is None:
        DROPPED[source] += 1
        return
    if z is None:
        if se not in (None, 0) and effect is not None and se == se and se > 0:
            z = effect / se
        elif p is not None and effect is not None:
            z = z_from_p(p, (effect > 0) - (effect < 0))
    if z is None or not z == z:
        DROPPED[source] += 1
        return
    ROWS.append({"gene": sym, "tissue": tissue, "source": source, "effect": effect, "effect_unit": unit,
                 "se": se, "p": p, "z": max(-40.0, min(40.0, z)), "n": n})


def num(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def peters():
    d = pd.read_excel(RAW / "tx_peters2015_blood/ncomms9570_MOESM436_ESM.xlsx", "Data.1", header=None, skiprows=3)
    src = "peters2015"
    for _, r in d.iterrows():
        g = r[5]
        zm, zd = num(r[17]), num(r[8])
        if zm is not None:  # discovery + replication meta-analysis (genes tested in replication)
            add(src, "blood", g, effect=zm, unit="meta Z (sample-size weighted)", p=r[19], z=zm, n=15266)
        elif zd is not None:  # discovery only
            add(src, "blood", g, effect=zd, unit="discovery Z (sample-size weighted)", p=r[10], z=zd, n=7257)
        for tissue, ce, cs, cp, n in (("brain", 22, 23, 24, 394), ("brain", 27, 28, 29, 394), ("lcl", 45, 46, 47, 869)):
            e, s = num(r[ce]), num(r[cs])
            if e is not None and s:
                sub = {22: "peters2015_cerebellum", 27: "peters2015_frontal_cortex", 45: "peters2015_lcl"}[ce]
                add(sub, tissue, g, effect=e, unit="per year, normalised expression", se=s, p=r[cp], n=n)


def glass():
    base = RAW / "tx_glass2013_twinsuk/extracted"
    for f, tissue, n in (("gb-2013-14-7-r75-S2.TXT", "skin", 705), ("gb-2013-14-7-r75-S3.TXT", "adipose", 825),
                         ("gb-2013-14-7-r75-S5.TXT", "lcl", 825)):
        d = pd.read_csv(base / f, sep="\t")
        best = {}
        for _, r in d.iterrows():  # several probes per gene: keep the most significant
            g = r["HGNC_symbol"] if isinstance(r["HGNC_symbol"], str) else r["Symbol"]
            p = num(r["Pr"])
            if p is None or not isinstance(g, str):
                continue
            if g not in best or p < best[g][1]:
                best[g] = (num(r["Beta"]), p)
        for g, (b, p) in best.items():
            add(f"glass2013_{tissue}", tissue, g, effect=b, unit="per year, log2 microarray", p=p, n=n)


def li2026():
    d = pd.read_csv(RAW / "tx_li2026_llfs_blood/li2026_MOESM3_ESM.csv")
    for _, r in d.iterrows():
        for cohort, n, zc in (("llfs", 2167, "age_z_llfs"), ("ilo", 419, "age_t_ilo")):
            e, s = num(r[f"age_est_{cohort}"]), num(r[f"age_se_{cohort}"])
            if e is None or not s:
                continue
            g = r[f"symbol_{cohort}"]
            add(f"li2026_{cohort}", "blood", g if isinstance(g, str) else None, ensembl=r["RNA"], effect=e,
                unit="per year, log2 DESeq2 counts", se=s, p=r[f"age_pval_{cohort}"], n=n)


def xu2024():
    f = RAW / "tx_xu2024_aagmex/extracted/ACEL-23-e14199-s001.xlsx"
    for sheet, tissue in (("Table S2", "adipose"), ("Table S9", "muscle")):
        d = pd.read_excel(f, sheet, header=1)
        for _, r in d.iterrows():
            rho = num(r["Rho"])
            if rho is None:
                continue
            z = math.atanh(max(-0.999, min(0.999, rho))) * math.sqrt(222 - 3)
            add(f"xu2024_{tissue}", tissue, r["Symbol"], effect=rho, unit="Spearman rho (BMI, sex residualised)", p=r["p"], z=z, n=222)


def su2015():
    d = pd.read_excel(RAW / "tx_su2015_muscle/su2015_MOESM2_ESM.xlsx", header=0)
    cols = list(d.columns)
    for _, r in d.iterrows():
        b, p = num(r[cols[7]]), num(r[cols[6]])
        if b is None or p is None:
            continue
        add("su2015", "muscle", r[cols[1]], ensembl=r[cols[0]], effect=b, unit="per year, log2 microarray", p=p, n=361)


def zahn2006():
    d = pd.read_excel(RAW / "tx_zahn2006_muscle/extracted/pgen.0020115.st002.xls", header=None)
    for _, r in d.iterrows():
        b, p = num(r[3]), num(r[4])
        if b is None or p is None or not isinstance(r[1], str):
            continue
        for g in r[1].split("///"):
            add("zahn2006", "muscle", g.strip(), effect=b, unit="per year, log2 microarray", p=p, n=81)


def rodwell2004():
    d = pd.read_excel(RAW / "tx_rodwell2004_kidney/pbio.0020427.st003.xls", header=None, skiprows=5)
    best = {}
    for _, r in d.iterrows():
        b, p = num(r[2]), num(r[1])
        if b is None or p is None or not isinstance(r[3], str):
            continue
        g = r[3].split("///")[0].strip()
        if g not in best or p < best[g][1]:
            best[g] = (b, p)
    for g, (b, p) in best.items():
        add("rodwell2004", "kidney", g, effect=b, unit="per year, log2 microarray", p=max(p, 1e-12), n=134)


def reynolds2015():
    f = RAW / "tx_reynolds2015_mesa_immune/reynolds2015_MOESM2_ESM.xlsx"
    d = pd.read_excel(f, "Table S2", header=None, skiprows=3)
    for _, r in d.iterrows():
        b, s = num(r[5]), num(r[6])
        if b is not None and s:
            add("reynolds2015_monocyte", "monocyte", r[0], effect=b, unit="per year, log2 microarray", se=s, p=r[7], n=1264)
    d = pd.read_excel(f, "Table S12", header=None, skiprows=3)
    for _, r in d.iterrows():
        b, s = num(r[4]), num(r[5])
        if b is not None and s:
            add("reynolds2015_tcell", "t_cell", r[0], effect=b, unit="per year, log2 microarray", se=s, p=r[6], n=423)


def an2025():
    d = pd.read_excel(RAW / "tx_an2025_korean_blood/extracted/aging-17-206270-s002.xlsx", header=1)
    for _, r in d.iterrows():
        rr = num(r["Pearsons'r"])
        if rr is None:
            continue
        z = math.atanh(max(-0.999, min(0.999, rr))) * math.sqrt(350 - 3)
        add("an2025", "blood", r["GeneSymbol"], effect=rr, unit="Pearson r", p=r["FDR"], z=z, n=350)


def tumasian2021():
    d = pd.read_excel(RAW / "tx_tumasian2021_gestalt_muscle/41467_2021_22168_MOESM4_ESM.xlsx", "Figure 1c", header=None, skiprows=6)
    seen = {}
    for col, sign in ((3, 1), (4, -1)):  # "both models" UP / DOWN lists (p < 0.01 in linear and negative-binomial)
        for e in d[col].dropna():
            if str(e).startswith("ENSG"):
                seen[str(e)] = sign
    for e, sign in seen.items():
        add("tumasian2021", "muscle", ensembl=e, effect=sign, unit="direction only (p<0.01, both models); z set to 2.58",
            p=0.01, z=2.58 * sign, n=53)


def main():
    for f in (peters, glass, li2026, xu2024, su2015, zahn2006, rodwell2004, reynolds2015, an2025, tumasian2021):
        before = len(ROWS)
        f()
        print(f"{f.__name__}: {len(ROWS) - before} rows", file=sys.stderr)
    long = pd.DataFrame(ROWS)
    # one row per gene x tissue x source (several probes or symbol merges: keep the largest |z|)
    long = long.loc[long.groupby(["gene", "tissue", "source"])["z"].apply(lambda s: s.abs().idxmax())]
    long = long.sort_values(["tissue", "gene", "source"])
    combined = []
    for (gene, tissue), g in long.groupby(["gene", "tissue"]):
        w = g["n"].astype(float).pow(0.5)
        z = float((w * g["z"]).sum() / math.sqrt((w ** 2).sum()))
        agree = int((g["z"] > 0).sum()), int((g["z"] < 0).sum())
        combined.append({"gene": gene, "tissue": tissue, "z": z, "n_sources": len(g), "sources": ";".join(g["source"]),
                         "n_up": agree[0], "n_down": agree[1]})
    comb = pd.DataFrame(combined)
    # across tissues: Stouffer over the tissue-level z (each tissue weight 1), only genes seen in >= 2 tissues or |z| >= 4
    anyrows = []
    for gene, g in comb.groupby("gene"):
        z = float(g["z"].sum() / math.sqrt(len(g)))
        if len(g) >= 2 or abs(z) >= 4:
            anyrows.append({"gene": gene, "tissue": "any", "z": z, "n_sources": int(g["n_sources"].sum()),
                            "sources": ";".join(sorted(set(";".join(g["sources"]).split(";")))),
                            "n_up": int((g["z"] > 0).sum()), "n_down": int((g["z"] < 0).sum())})
    comb = pd.concat([comb, pd.DataFrame(anyrows)], ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)

    def g5(x):
        return "" if x is None or (isinstance(x, float) and not x == x) else (f"{x:.5g}" if isinstance(x, float) else str(x))

    with gzip.open(OUT / "tx_age_effects_nongtex.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        fh.write("gene,tissue,source,effect,effect_unit,se,p,z,n\n")
        for r in long.itertuples():
            fh.write(",".join([r.gene, r.tissue, r.source, g5(r.effect), f'"{r.effect_unit}"', g5(r.se), g5(num(r.p)), f"{r.z:.4g}", g5(r.n)]) + "\n")
    with gzip.open(OUT / "tx_age_direction_nongtex.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        fh.write("gene,tissue,z,n_sources,n_up,n_down,sources\n")
        for r in comb.sort_values(["tissue", "gene"]).itertuples():
            fh.write(f"{r.gene},{r.tissue},{r.z:.4g},{r.n_sources},{r.n_up},{r.n_down},{r.sources}\n")
    print(json.dumps({"rows_long": len(long), "rows_combined": len(comb),
                      "per_tissue": comb.groupby("tissue").size().to_dict(),
                      "dropped_unmapped": dict(DROPPED)}, indent=1), file=sys.stderr)


if __name__ == "__main__":
    main()
