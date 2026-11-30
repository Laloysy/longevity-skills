"""Alias table for the genes the transcriptome references use (training side).

Collects every gene symbol in data/reference/gtex_tx_age_models.json.gz (tissue universes and model genes) and
data/reference/tx_age_direction_nongtex.csv.gz, and writes data/reference/gene_aliases.json.gz:
  {"symbols": [approved symbols], "aliases": {ALIAS_UPPER: approved}}
Aliases are HGNC previous and alias symbols that point to exactly one approved symbol and are not approved symbols
themselves, plus mitochondrial spellings without the dash (MTCO1, MT_CO1, MT.CO1 -> MT-CO1).

usage: python3 tools/reference/build_gene_aliases.py
"""
import csv
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hgnc_map import HGNC_Map  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "data" / "reference"


def main():
    genes = set()
    models = json.loads(gzip.open(REF / "gtex_tx_age_models.json.gz", "rt").read())["models"]
    for m in models.values():
        genes.update(m["universe"])
        for part in ("topn", "bins"):
            for sub in m.get(part, {}).values():
                genes.update(sub["genes"])
    with gzip.open(REF / "tx_age_direction_nongtex.csv.gz", "rt") as fh:
        genes.update(r["gene"] for r in csv.DictReader(fh))
    h = HGNC_Map()
    aliases = h.aliases_for(genes)
    doc = {"schema": "longevity-gene-aliases/1", "source": "HGNC complete set (CC0), downloaded 2026-11-30",
           "symbols": sorted(genes), "aliases": dict(sorted(aliases.items()))}
    with gzip.open(REF / "gene_aliases.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    print(f"{len(genes)} symbols, {len(aliases)} aliases", file=sys.stderr)


if __name__ == "__main__":
    main()
