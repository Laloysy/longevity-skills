"""HGNC symbol normalisation shared by the transcriptome builders (training side; pandas-free).

Input: hgnc_complete_set.txt (HGNC, CC0), downloaded to <omics>/hgnc/. Maps Ensembl gene IDs, approved symbols,
previous symbols and alias symbols to the current approved symbol. A previous or alias symbol is used only when it
points to one approved symbol and is not itself an approved symbol of another gene.
"""
import csv
import os
import re
from collections import defaultdict

OMICS = os.environ.get("LONGEVITY_OMICS", os.path.expanduser("~/longevity-bench-eval/omics"))
HGNC = os.path.join(OMICS, "hgnc", "hgnc_complete_set.txt")


class HGNC_Map:
    def __init__(self, path=HGNC):
        self.approved, self.ens, prev, alias = set(), {}, defaultdict(set), defaultdict(set)
        with open(path, encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r["status"] != "Approved":
                    continue
                s = r["symbol"].upper()
                self.approved.add(s)
                if r["ensembl_gene_id"]:
                    self.ens[r["ensembl_gene_id"]] = r["symbol"]
                for p in (r["prev_symbol"] or "").strip('"').split("|"):
                    if p:
                        prev[p.upper()].add(r["symbol"])
                for a in (r["alias_symbol"] or "").strip('"').split("|"):
                    if a:
                        alias[a.upper()].add(r["symbol"])
        self.case = {}
        with open(path, encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r["status"] == "Approved":
                    self.case[r["symbol"].upper()] = r["symbol"]
        self.other = {}
        for table in (alias, prev):  # previous symbols win over aliases
            for k, v in table.items():
                if len(v) == 1 and k not in self.approved:
                    self.other[k] = next(iter(v))
        self.mt = {s[3:]: self.case[s] for s in self.approved if s.startswith("MT-")}

    def symbol(self, name=None, ensembl=None):
        """Approved HGNC symbol, or None."""
        if ensembl:
            e = str(ensembl).split(".")[0]
            if e in self.ens:
                return self.ens[e]
        if name is None:
            return None
        n = str(name).strip()
        m = re.match(r"^(ENSG\d{11})(?:\.\d+)?(?:_(.+))?$", n)
        if m:
            got = self.ens.get(m.group(1))
            if got or not m.group(2):
                return got
            n = m.group(2)
        u = n.upper()
        if u in self.approved:
            return self.case[u]
        mm = re.match(r"^MT[-_.]?(.+)$", u)
        if mm and mm.group(1) in self.mt:
            return self.mt[mm.group(1)]
        return self.other.get(u)

    def aliases_for(self, symbols):
        """{alias or previous symbol: approved} for the given approved symbols, plus MT spellings without the dash."""
        want = {s.upper() for s in symbols}
        out = {k: v for k, v in self.other.items() if v.upper() in want}
        for short, full in self.mt.items():
            if full.upper() in want:
                for spell in ("MT" + short, "MT_" + short, "MT." + short):
                    out.setdefault(spell, full)
        return out
