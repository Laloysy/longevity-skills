"""Does a gene's expression rise or fall with age in a human tissue? A lookup over public age-association tables
(a method of this library, not a published one).

Evidence per gene and tissue:
  gtex     GTEx v10: log1p(TPM), centred on each sample's median expressed gene, regressed on age with sex and the
           Hardy death-circumstance scale as covariates; z of the age slope per tissue
           (data/reference/gtex_tx_age_assoc.csv.gz, tools/reference/build_gtex_age_assoc.py; the benchmark donors
           held out of the age models are held out here too).
  studies  per-study age effects from human expression studies that did not use GTEx
           (data/reference/tx_age_effects_nongtex.csv.gz), merged per tissue by Stouffer's method with weights sqrt(n).
  protein  for serum or plasma protein questions: per-protein age effects of UK Biobank-PPP and China Kadoorie Biobank
           Olink data (data/reference/olink_age_effects_merged.csv.gz).

Combination, fixed before any check: z = (z_gtex + z_studies) / sqrt(2) when both exist, otherwise the one that does;
with neither for the tissue asked, the median GTEx z over all tissues where the gene is expressed and the studies'
across-tissue merge stand in (flagged as a fallback). The sign of z is the direction. How often that direction agreed
with an independent study is measured by leaving each study out in turn (tools/reference/validate_gene_age.py ->
data/reference/gene_age_validation.json) and is reported next to every answer, by |z|.

Standard library only.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import re
import statistics
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .library import Library, LKError

GTEX_FILE = "data/reference/gtex_tx_age_assoc.csv.gz"
STUDY_FILE = "data/reference/tx_age_effects_nongtex.csv.gz"
PROTEIN_FILE = "data/reference/olink_age_effects_merged.csv.gz"
VALIDATION_FILE = "data/reference/gene_age_validation.json"
STUDY_DATASET = "tx-age-effects-nongtex"
MIN_CHECK_PAIRS = 30   # a |z| bin checked on fewer pairs is not reported (too few to say anything)
Z_BINS = [(0.0, 1.0), (1.0, 2.0), (2.0, 4.0), (4.0, 8.0), (8.0, float("inf"))]   # |z| bins of the reported checks (fixed beforehand)

# Tissue words -> (GTEx tissues, study tissues). The first entry whose pattern matches the folded tissue text wins, so
# specific names come before general ones. GTEx has no sorted cell types: blood cell types read whole blood, and the
# studies' own cell-type tables come first in the study list.
_BRAIN = ["brain_frontal_cortex_ba9", "brain_cortex", "brain_anterior_cingulate_cortex_ba24", "brain_hippocampus",
          "brain_amygdala", "brain_hypothalamus", "brain_caudate_basal_ganglia", "brain_putamen_basal_ganglia",
          "brain_nucleus_accumbens_basal_ganglia", "brain_substantia_nigra", "brain_cerebellum", "brain_cerebellar_hemisphere",
          "brain_spinal_cord_cervical_c-1"]
TISSUE_MAP: List[Tuple[str, List[str], List[str]]] = [
    (r"lymphoblast|\blcl\b|ebv", ["cells_ebv-transformed_lymphocytes"], ["lcl"]),
    (r"\bt[ -]?cell|cd[48]\+?|\bt lymph|thymocyte", ["whole_blood"], ["t_cell", "blood"]),
    (r"monocyte|macrophage", ["whole_blood"], ["monocyte", "blood"]),
    (r"blood|pbmc|mononuclear|leukocyte|lymphocyte|b[ -]?cell|\bnk\b|neutrophil|granulocyte", ["whole_blood"], ["blood"]),
    (r"fibroblast", ["cells_cultured_fibroblasts"], []),
    (r"skin|derm|epiderm|keratinocyte", ["skin_sun_exposed_lower_leg", "skin_not_sun_exposed_suprapubic"], ["skin"]),
    (r"skeletal muscle|muscle|quadricep|vastus|myocyte|myofib", ["muscle_skeletal"], ["muscle"]),
    (r"hippocamp|dentate", ["brain_hippocampus"], ["brain"]),
    (r"cingulate", ["brain_anterior_cingulate_cortex_ba24"], ["brain"]),
    (r"frontal|ba ?9\b|prefrontal", ["brain_frontal_cortex_ba9"], ["brain"]),
    (r"cerebell", ["brain_cerebellum", "brain_cerebellar_hemisphere"], ["brain"]),
    (r"hypothalam", ["brain_hypothalamus"], ["brain"]),
    (r"amygdal", ["brain_amygdala"], ["brain"]),
    (r"substantia nigra|midbrain", ["brain_substantia_nigra"], ["brain"]),
    (r"caudate|putamen|striat|accumbens|basal ganglia", ["brain_caudate_basal_ganglia", "brain_putamen_basal_ganglia",
                                                          "brain_nucleus_accumbens_basal_ganglia"], ["brain"]),
    (r"spinal", ["brain_spinal_cord_cervical_c-1"], ["brain"]),
    (r"cortex|cortical|gyrus|temporal|parietal|occipital|entorhinal|neocortex", ["brain_cortex"], ["brain"]),
    (r"brain|neuron|glia|astrocyte|microglia|cerebr", _BRAIN, ["brain"]),
    (r"adipo|\bfat\b|preadipocyte", ["adipose_subcutaneous", "adipose_visceral_omentum"], ["adipose"]),
    (r"kidney|renal|glomerul|nephr", ["kidney_cortex"], ["kidney"]),
    (r"liver|hepat", ["liver"], []),
    (r"heart|cardi|myocard|ventric|atri", ["heart_left_ventricle", "heart_atrial_appendage"], []),
    (r"aort|arter|vessel|vascul|endotheli", ["artery_aorta", "artery_coronary", "artery_tibial"], []),
    (r"lung|pulmon|alveol|bronch", ["lung"], []),
    (r"colon|rect|intestin|gut|ileum", ["colon_transverse", "colon_sigmoid", "small_intestine_terminal_ileum"], []),
    (r"stomach|gastric", ["stomach"], []),
    (r"esophag|oesophag", ["esophagus_mucosa", "esophagus_muscularis"], []),
    (r"pancrea|islet", ["pancreas"], []),
    (r"thyroid", ["thyroid"], []),
    (r"adrenal", ["adrenal_gland"], []),
    (r"pituitar", ["pituitary"], []),
    (r"spleen|splen", ["spleen"], []),
    (r"ovar|oocyte|granulosa", ["ovary"], []),
    (r"testi|sperm|leydig|sertoli", ["testis"], []),
    (r"prostat", ["prostate"], []),
    (r"uter|endometri", ["uterus"], []),
    (r"vagin", ["vagina"], []),
    (r"breast|mammar", ["breast_mammary_tissue"], []),
    (r"nerve", ["nerve_tibial"], []),
    (r"saliva", ["minor_salivary_gland"], []),
]
PROTEIN_TISSUES = r"serum|plasma|circulat"

_CACHE: Dict[str, Any] = {}


def _fold(text: Any) -> str:
    return re.sub(r"[\s_]+", " ", str(text or "").strip().lower())


def map_tissue(tissue: Optional[str], gtex_tissues: Iterable[str]) -> Tuple[List[str], List[str], Optional[str]]:
    """(GTEx tissues, study tissues, the pattern that matched) for a tissue named in words or as a GTEx key."""
    keys = list(gtex_tissues)
    f = _fold(tissue)
    if not f:
        return [], [], None
    direct = [k for k in keys if _fold(k) == f or _fold(k).replace("-", " ") == f.replace("-", " ")]
    if direct:
        k = direct[0]
        for pat, gt, st in TISSUE_MAP:   # the entry whose words match the key itself (whole_blood -> blood, not T cells)
            if k in gt and re.search(pat, _fold(k)):
                return [k], st, pat
        for pat, gt, st in TISSUE_MAP:
            if k in gt:
                return [k], st, pat
        return [k], [], None
    for pat, gt, st in TISSUE_MAP:
        if re.search(pat, f):
            return [k for k in gt if k in keys], st, pat
    return [], [], None


def _gtex_header(lib: Library) -> List[str]:
    key = f"{lib.root}:gtex_header"
    if key not in _CACHE:
        path = lib.root / GTEX_FILE
        if not path.is_file():
            raise LKError(f"reference {GTEX_FILE} is missing from this library", "library_broken")
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            _CACHE[key] = next(csv.reader(fh))[1:]
    return _CACHE[key]


def _rows_for(lib: Library, rel: str, genes: Iterable[str], col: int = 0) -> Dict[str, List[List[str]]]:
    """Rows of a gzipped CSV whose column `col` is one of `genes` (header excluded), by gene."""
    want = set(genes)
    out: Dict[str, List[List[str]]] = {g: [] for g in want}
    path = lib.root / rel
    if not path.is_file():
        raise LKError(f"reference {rel} is missing from this library", "library_broken")
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        r = csv.reader(fh)
        next(r)
        for row in r:
            if row and row[col] in want:
                out[row[col]].append(row)
    return out


def _num(x: Any) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _held(source: str, held: List[str]) -> bool:
    return any(source == h or (h.endswith("*") and source.startswith(h[:-1])) for h in held)


def _stouffer(rows: List[Tuple[float, float]]) -> Optional[float]:
    if not rows:
        return None
    w = [math.sqrt(max(n, 1.0)) for _, n in rows]
    return sum(wi * z for wi, (z, _) in zip(w, rows)) / math.sqrt(sum(wi * wi for wi in w))


def _validation(lib: Library) -> Dict[str, Any]:
    key = f"{lib.root}:{VALIDATION_FILE}"
    if key not in _CACHE:
        path = lib.root / VALIDATION_FILE
        _CACHE[key] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return _CACHE[key]


def _check_for(lib: Library, kind: str, z: float) -> Optional[Dict[str, Any]]:
    """The leave-one-study-out agreement for this kind of answer at this |z| (None when not measured)."""
    tab = (_validation(lib).get("agreement_by_abs_z") or {}).get(kind) or []
    for row in tab:
        lo, hi = row["abs_z"]
        if lo <= abs(z) < (hi if hi is not None else float("inf")):
            return row if row["n"] >= MIN_CHECK_PAIRS else None
    return None


def lookup(lib: Library, genes: List[str], tissue: Optional[str] = None, measure: Optional[str] = None,
           exclude_sources: Optional[List[str]] = None) -> Dict[str, Any]:
    """Direction of change with age for each gene in the tissue named (words or a GTEx key)."""
    from .transcriptome import Genes
    if not genes:
        raise LKError("give at least one gene symbol", "bad_input", 3)
    norm = Genes(lib)
    resolved = {g: (norm.norm(g) or g.strip().upper()) for g in genes}
    header = _gtex_header(lib)
    protein = (measure or "").lower().startswith("prot") or (not measure and bool(re.search(PROTEIN_TISSUES, _fold(tissue))))
    gt, st, pat = map_tissue(tissue, header) if tissue else ([], [], None)
    proxy = gt == ["whole_blood"] and bool(st) and st[0] != "blood"
    held = list(lib.held_out_rows(STUDY_DATASET)) + list(exclude_sources or [])
    syms = sorted(set(resolved.values()))
    g_rows = _rows_for(lib, GTEX_FILE, syms)
    s_rows = _rows_for(lib, STUDY_FILE, syms)
    p_rows = _rows_for(lib, PROTEIN_FILE, syms, col=1) if protein else {}
    results = []
    for given, sym in resolved.items():
        row = g_rows.get(sym) or []
        gz = {t: _num(v) for t, v in zip(header, row[0][1:])} if row else {}
        gz = {t: v for t, v in gz.items() if v is not None}
        studies = [r for r in s_rows.get(sym) or [] if not _held(r[2], held)]
        ev: List[Dict[str, Any]] = []
        kind, z = None, None
        if protein:
            pr = (p_rows.get(sym) or [None])[0]
            pz = _num(pr[10]) if pr else None
            if pz is not None:
                kind, z = "plasma_protein", pz
                ev.append({"source": "UK Biobank-PPP and China Kadoorie Biobank Olink (merged)", "tissue": "plasma", "z": round(pz, 1)})
        if z is None:
            zg_list = [gz[t] for t in gt if t in gz]
            zg = statistics.mean(zg_list) if zg_list else None
            if zg is not None:
                ev.append({"source": "GTEx v10", "tissue": ", ".join(t for t in gt if t in gz), "z": round(zg, 1)})
            srows = [r for r in studies if r[1] in st]
            zs = _stouffer([(_num(r[7]) or 0.0, _num(r[8]) or 1.0) for r in srows])
            for r in srows:
                ev.append({"source": r[2], "tissue": r[1], "z": round(_num(r[7]) or 0.0, 1), "n": _num(r[8])})
            parts = [v for v in (zg, zs) if v is not None]
            if parts:
                kind = "tissue_gtex_and_studies" if len(parts) == 2 else ("tissue_gtex_only" if zg is not None else "tissue_studies_only")
                if proxy:  # a blood cell type read through whole blood: checked separately (cell-type studies left out)
                    kind += "_blood_cell_type"
                z = sum(parts) / math.sqrt(len(parts))
        if z is None:  # fallback: across tissues
            zg_all = statistics.median(gz.values()) if gz else None
            zs_all = _stouffer([(_num(r[7]) or 0.0, _num(r[8]) or 1.0) for r in studies])
            parts = [v for v in (zg_all, zs_all) if v is not None]
            if zg_all is not None:
                ev.append({"source": "GTEx v10", "tissue": f"median over {len(gz)} tissues", "z": round(zg_all, 1)})
            if zs_all is not None:
                ev.append({"source": "non-GTEx studies", "tissue": "all tissues (Stouffer)", "z": round(zs_all, 1)})
            if parts:
                kind, z = "across_tissues_fallback", sum(parts) / math.sqrt(len(parts))
        item: Dict[str, Any] = {"gene": given, "symbol": sym}
        if z is None:
            item.update({"status": "not_found", "message_zh": f"{sym} 不在这些表里（GTEx 各组织未表达或未测，研究表也没有）。"})
        else:
            chk = _check_for(lib, kind, z)
            item.update({"status": "ok", "direction": "up" if z > 0 else ("down" if z < 0 else "none"), "z": round(z, 2),
                         "basis": kind, "evidence": ev[:12]})
            if chk:
                item["check"] = {"agreed_with_left_out_study": chk["agreement"], "pairs": chk["n"], "abs_z": chk["abs_z"],
                                 "what": "share of genes a left-out human study found changing with age (|z| >= 3) whose direction this "
                                         "lookup, rebuilt without that study, gave the same; same basis and |z| range"}
        results.append(item)
    doc = _validation(lib)
    return {"schema": "longevity-gene-age/1", "status": "ok" if any(r["status"] == "ok" for r in results) else "not_found",
            "tier": "library_reference",
            "tissue_asked": tissue, "measure": "protein" if protein else "mRNA",
            "tissue_used": {"protein": "plasma"} if protein else ({"gtex": gt, "studies": st} if (gt or st) else None),
            "tissue_note_zh": (None if (protein or gt or st or not tissue) else f"“{tissue}”没有对应的组织表，用跨组织的合并结果（把握较低）。")
                              or (f"“{tissue}”是一种细胞，GTEx 没有分选细胞，用全血代替；全血的变化部分来自细胞组成随年龄的改变，"
                                  "与单一细胞类型里的方向可能不同。" if not protein and proxy else None),
            "genes": results,
            "overall_check": doc.get("summary"),
            "how_to_read_zh": "check 是同类结果在同一 |z| 范围内与留出的独立人类研究方向一致的比例（0.5 为瞎猜）；"
                              "比例在 0.7 以下时这个方向只比瞎猜略好，应与你对这个基因的了解一起权衡，不必照搬；比例在 0.9 以上时以它为准。"
                              "这些比例是对大样本研究测得的，单个小样本研究与它不一致的机会更大。",
            "caveats_zh": ["方向来自成人横断面数据（GTEx 约 20–79 岁，各研究的年龄范围不同）；单个小样本研究的结果可能与之相反。",
                           "GTEx 年龄只有 10 岁一档的分组，z 表示方向和把握，不是变化幅度。",
                           "只有人类数据；其他物种的方向可能不同。"],
            "sources": {"gtex": "GTEx v10 public TPM (open access)", "studies": "Peters 2015, Li 2026, An 2025, Glass 2013, Xu 2024, Su 2015, "
                        "Zahn 2006, Tumasian 2021, Rodwell 2004, Reynolds 2015 (CC BY / CC0)",
                        "protein": "Sun 2023 / Eldjarn 2023 (UKB-PPP), Iona 2025 (CKB), CC BY"}}


def from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    genes = payload.get("genes") or payload.get("gene")
    if isinstance(genes, str):
        genes = [g for g in re.split(r"[\s,;]+", genes) if g]
    if not genes:
        raise LKError("give genes: one or more gene symbols", "bad_input", 3)
    return lookup(lib, list(genes), payload.get("tissue"), payload.get("measure"))
