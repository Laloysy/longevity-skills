"""Does a gene's expression rise or fall with age in a human tissue? A lookup over public age-association tables
(a method of this library, not a published one).

Evidence per gene and tissue:
  gtex     GTEx v10: log1p(TPM), centred on each sample's median expressed gene, regressed on age with sex and the
           Hardy death-circumstance scale as covariates; z of the age slope per tissue
           (data/reference/gtex_tx_age_assoc.csv.gz, tools/reference/build_gtex_age_assoc.py; the benchmark donors
           held out of the age models are held out here too).
  studies  per-study age effects from human expression studies that did not use GTEx
           (data/reference/tx_age_effects_nongtex.csv.gz), merged per tissue by Stouffer's method with weights sqrt(n).
  cells    for a cell type with data of its own (data/reference/celltype_age_assoc.csv.gz,
           tools/reference/build_celltype_age_assoc.py): blood cell types from OneK1K single-cell PBMC of 981 donors
           (pseudobulk per donor and lineage group, log2 CPM on age with sex), cultured dermal fibroblasts from Fleischer
           2018 (141 donors) read together with GTEx cultured fibroblasts. These replace the whole-blood stand-in that
           GTEx (no sorted cells) used to force: whole blood changes with age partly through its cell make-up.
  protein  for serum or plasma protein questions: per-protein age effects of UK Biobank-PPP and China Kadoorie Biobank
           Olink data (data/reference/olink_age_effects_merged.csv.gz).

Combination, fixed before any check: z = (z_gtex + z_studies) / sqrt(2) when both exist, otherwise the one that does;
with neither for the tissue asked, the median GTEx z over all tissues where the gene is expressed and the studies'
across-tissue merge stand in (flagged as a fallback). A cell type with no data of its own read through its bulk tissue
or the across-tissue merge is a stand-in: its check is measured against cell-type data (the stand-in's agreement on genes
that sorted or single-cell data found changing), and below WEAK_BELOW (or unmeasured) the answer is labelled a weak hint
that should not outweigh the reader's knowledge of the gene. The sign of z is the direction. How often that direction agreed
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
CELL_FILE = "data/reference/celltype_age_assoc.csv.gz"
WEAK_BELOW = 0.70      # a checked agreement below this (or no check) makes the answer a weak hint (fixed beforehand)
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

# Cell types with an age association of their own (data/reference/celltype_age_assoc.csv.gz: OneK1K blood single-cell
# pseudobulk; Fleischer 2018 cultured dermal fibroblasts). First match wins (narrow before broad); words only, defined by
# lineage before any check. Cell types not listed here (neutrophils, macrophages, Schwann cells, ...) have no table of
# their own and fall to the tissue map below. GTEx cultured fibroblasts are the same cells and are read with them.
# Only the groups in READ_OWN_DATA answer questions. The blood groups are kept for validation: on independent sorted cells
# (Reynolds 2015 MESA CD4+ T cells and monocytes, |z| >= 3) OneK1K alone agreed less often than the whole-blood reading
# (0.74 vs 0.93; 0.55 vs 0.66) and adding it to that reading changed neither (0.92; 0.67), so blood cell types keep the
# whole-blood reading, labelled a stand-in, with its agreement measured against the OneK1K and Reynolds cell types.
READ_OWN_DATA = {"fibroblast"}
CELL_MAP: List[Tuple[str, str, List[str]]] = [   # (pattern, cell group, study tissues of the same cell type)
    (r"lymphoblast|\blcl\b|ebv", "", []),                                   # transformed lines: tissue map
    (r"fibroblast", "fibroblast", []),
    (r"naive.{0,20}cd8|cd8.{0,20}naive", "cd8_naive_t_cell", ["t_cell"]),
    (r"memory.{0,20}cd8|cd8.{0,20}memory|cd8.{0,20}(tem|tcm|effector)", "cd8_memory_t_cell", ["t_cell"]),
    (r"\bcd8|cytotoxic t", "cd8_t_cell", ["t_cell"]),
    (r"\btreg|regulatory t", "regulatory_t_cell", ["t_cell"]),
    (r"naive.{0,20}cd4|cd4.{0,20}naive", "cd4_naive_t_cell", ["t_cell"]),
    (r"memory.{0,20}cd4|cd4.{0,20}memory|cd4.{0,20}(tem|tcm|effector)", "cd4_memory_t_cell", ["t_cell"]),
    (r"\bcd4|helper t", "cd4_t_cell", ["t_cell"]),
    (r"\bt[ -]?cell|\bt lymph|thymocyte", "t_cell", ["t_cell"]),
    (r"\bb[ -]?cell|\bb lymph", "b_cell", []),
    (r"\bnk\b|natural killer", "nk_cell", []),
    (r"non[ -]?classical monocyte|cd16\+? monocyte", "cd16_monocyte", ["monocyte"]),
    (r"classical monocyte|cd14\+? monocyte", "cd14_monocyte", ["monocyte"]),
    (r"monocyte", "monocyte", ["monocyte"]),
    (r"dendritic", "dendritic_cell", []),
    (r"pbmc|mononuclear", "pbmc", ["blood"]),
]


def map_cell(tissue: Optional[str]) -> Tuple[Optional[str], List[str]]:
    """(single-cell group, study tissues) for a blood cell type named in words; (None, []) otherwise."""
    f = _fold(tissue)
    if not f:
        return None, []
    for pat, group, st in CELL_MAP:
        if re.search(pat, f):
            return (group or None), (st if group else [])
    return None, []

_CACHE: Dict[str, Any] = {}

# Answers that read a cell type through something else; their check is measured against cell-type data (validate script).
CELL_SOURCE_NAMES = {"onek1k": "OneK1K blood single-cell (pseudobulk per donor)",
                     "fleischer2018": "Fleischer 2018 cultured dermal fibroblasts (RNA-seq)"}
STAND_IN_KINDS = {"bulk_tissue_for_cell_type", "across_tissues_fallback_for_cell_type"}
STAND_IN_ZH = {"bulk_tissue_for_cell_type": "所在的整块组织", "across_tissues_fallback_for_cell_type": "跨组织的合并结果"}
CHECK_WHAT = {
    "_": "share of genes a left-out human study found changing with age (|z| >= 3) whose direction this lookup, rebuilt without "
         "that study, gave the same; same basis and |z| range",
    "bulk_tissue_for_cell_type": "share of genes changing with age inside a sorted or single-cell blood cell type (|z| >= 3) whose "
                                 "direction the bulk tissue (whole blood) gave the same; same |z| range",
    "cell_type_own_data": "share of genes one cultured-fibroblast dataset found changing with age (|z| >= 3) whose direction the "
                          "other, independent dataset gave the same; same |z| range",
    "across_tissues_fallback_for_cell_type": "share of genes changing with age inside a sorted or single-cell blood cell type (|z| >= 3) "
                                             "whose direction the across-tissue merge gave the same; same |z| range",
}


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


def is_cell_type(tissue: Optional[str]) -> bool:
    """True when the words name a cell type rather than a tissue (cells, -cytes, -phages, -phils, -blasts, neurons, glia)."""
    f = _fold(tissue)
    if re.search(r"leukocyte|white blood|^blood cells?$|whole blood", f):   # the whole white-cell mix, read as blood
        return False
    return bool(re.search(r"cells?\b|cyte|phages?\b|phils?\b|blasts?\b|neurons?\b|\bglia|\bpbmc|mononuclear", f))


def _cell_rows(lib: Library, genes: Iterable[str]) -> Dict[str, List[List[str]]]:
    if not (lib.root / CELL_FILE).is_file():
        return {g: [] for g in genes}
    return _rows_for(lib, CELL_FILE, genes)


def lookup(lib: Library, genes: List[str], tissue: Optional[str] = None, measure: Optional[str] = None,
           exclude_sources: Optional[List[str]] = None, cell_tables: Any = True) -> Dict[str, Any]:
    """Direction of change with age for each gene in the tissue or cell type named (words or a GTEx key).

    `exclude_sources` drops study or cell-type sources (validation); `cell_tables` names the cell groups read from their
    own data (True: READ_OWN_DATA; a set of groups: those, for validation; False: none)."""
    from .transcriptome import Genes
    if not genes:
        raise LKError("give at least one gene symbol", "bad_input", 3)
    norm = Genes(lib)
    resolved = {g: (norm.norm(g) or g.strip().upper()) for g in genes}
    header = _gtex_header(lib)
    protein = (measure or "").lower().startswith("prot") or (not measure and bool(re.search(PROTEIN_TISSUES, _fold(tissue))))
    gt, st, pat = map_tissue(tissue, header) if tissue else ([], [], None)
    cell, cst = map_cell(tissue) if (tissue and not protein) else (None, [])
    if cell not in (READ_OWN_DATA if cell_tables is True else set(cell_tables or ())):
        cell, cst = None, []
    if cell:   # the cell type's own table replaces the whole-blood stand-in (GTEx cultured cells, if any, are the same cells)
        gt, st = [k for k in gt if k.startswith("cells_")], cst
    asked_cell = bool(tissue) and not protein and is_cell_type(tissue)
    same_cells = any(k.startswith("cells_") for k in gt)   # GTEx cultured fibroblasts / EBV lymphocytes are those cells
    stand_in = asked_cell and not cell and not same_cells  # a cell type read through a bulk tissue or across tissues
    held = list(lib.held_out_rows(STUDY_DATASET)) + list(exclude_sources or [])
    syms = sorted(set(resolved.values()))
    g_rows = _rows_for(lib, GTEX_FILE, syms)
    s_rows = _rows_for(lib, STUDY_FILE, syms)
    c_rows = _cell_rows(lib, syms) if cell else {}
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
            zc = None
            if cell:
                cr = [r for r in c_rows.get(sym) or [] if r[1] == cell and not _held(r[2], held)]
                if cr:
                    zc = _num(cr[0][5])
                    ev.append({"source": CELL_SOURCE_NAMES.get(cr[0][2], cr[0][2]), "tissue": cell, "z": zc, "n": _num(cr[0][6])})
            zg_list = [gz[t] for t in gt if t in gz]
            zg = statistics.mean(zg_list) if zg_list else None
            if zg is not None:
                ev.append({"source": "GTEx v10", "tissue": ", ".join(t for t in gt if t in gz), "z": round(zg, 1)})
            srows = [r for r in studies if r[1] in st]
            zs = _stouffer([(_num(r[7]) or 0.0, _num(r[8]) or 1.0) for r in srows])
            for r in srows:
                ev.append({"source": r[2], "tissue": r[1], "z": round(_num(r[7]) or 0.0, 1), "n": _num(r[8])})
            parts = [v for v in (zc, zg, zs) if v is not None]
            if parts:
                if zc is not None:
                    kind = "cell_type_own_data" + ("_and_studies" if zs is not None else "")
                elif cell:   # cell type with a table, gene not in it: GTEx cultured cells of that type, or its studies
                    kind = "cell_type_gtex_cultured" if zg is not None else "cell_type_studies_only"
                else:
                    kind = "tissue_gtex_and_studies" if (zg is not None and zs is not None) else ("tissue_gtex_only" if zg is not None else "tissue_studies_only")
                    if stand_in:
                        kind = "bulk_tissue_for_cell_type"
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
                kind = "across_tissues_fallback_for_cell_type" if asked_cell else "across_tissues_fallback"
                z = sum(parts) / math.sqrt(len(parts))
        item: Dict[str, Any] = {"gene": given, "symbol": sym}
        if z is None:
            item.update({"status": "not_found", "message_zh": f"{sym} 不在这些表里（GTEx 各组织未表达或未测，研究表也没有）。"})
        else:
            chk = _check_for(lib, kind, z)
            item.update({"status": "ok", "direction": "up" if z > 0 else ("down" if z < 0 else "none"), "z": round(z, 2),
                         "basis": kind, "evidence": ev[:12]})
            if chk:
                item["check"] = {"agreed_with_left_out_study": chk["agreement"], "pairs": chk["n"], "abs_z": chk["abs_z"],
                                 "what": CHECK_WHAT.get(kind, CHECK_WHAT["_"])}
            if asked_cell:   # a cell-type answer: its check is measured on cell-type data; low or missing -> weak hint
                weak = not chk or chk["agreement"] < WEAK_BELOW
                item["stand_in"] = kind in STAND_IN_KINDS
                item["strength"] = "weak_hint" if weak else ("stand_in" if item["stand_in"] else "cell_type_data")
                if weak:
                    agree = (f"在同一 |z| 下方向一致率只有 {chk['agreement']:.0%}（0.5 为瞎猜）" if chk else "方向一致率没有足够数据核对")
                    if item["stand_in"]:
                        why = f"问的是一种细胞，这里没有这种细胞自己的数据，用{STAND_IN_ZH[kind]}代替；在已知细胞类型的独立数据上，这种代用{agree}"
                    else:
                        why = f"这种细胞的两套独立数据彼此核对，{agree}"
                    item["message_zh"] = why + "。这只是弱提示，不应压过你对该基因生物学的判断。"
        results.append(item)
    doc = _validation(lib)
    if protein:
        used = {"protein": "plasma"}
    elif cell:
        used = {"single_cell": cell, "studies": st}
    else:
        used = {"gtex": gt, "studies": st} if (gt or st) else None
    if protein or not tissue:
        note = None
    elif cell:
        note = (f"“{tissue}”按这种细胞自己的数据读：培养皮肤成纤维细胞 141 人（Fleischer 2018）与 GTEx 培养成纤维细胞；"
                "两套数据在多数基因的方向上并不一致，结果把握低。")
    elif stand_in and (gt or st):
        note = (f"“{tissue}”是一种细胞，没有这种细胞自己的表，用所在的整块组织（{', '.join(gt) or ', '.join(st)}）代替；整块组织的变化部分来自"
                "细胞构成随年龄的改变，与单一细胞类型里的方向可能相反。")
    elif not (gt or st):
        note = f"“{tissue}”没有对应的组织或细胞表，用跨组织的合并结果（把握较低）。"
    else:
        note = None
    return {"schema": "longevity-gene-age/1", "status": "ok" if any(r["status"] == "ok" for r in results) else "not_found",
            "tier": "library_reference",
            "tissue_asked": tissue, "measure": "protein" if protein else "mRNA",
            "tissue_used": used,
            "tissue_note_zh": note,
            "genes": results,
            "overall_check": doc.get("summary"),
            "how_to_read_zh": "check 是同类结果在同一 |z| 范围内与留出的独立人类数据方向一致的比例（0.5 为瞎猜）；"
                              "比例在 0.7 以下时这个方向只比瞎猜略好，应与你对这个基因的了解一起权衡，不必照搬；比例在 0.9 以上时以它为准。"
                              "问的是某种细胞时，check 是在细胞类型数据上核对的（用整块组织或跨组织合并代替这种细胞时标 stand_in）；"
                              "其一致率低于 0.7 或无法核对时 strength 为 weak_hint：只作弱提示，不应压过你对该基因生物学的判断。这些比例是对大样本数据测得的，单个小样本研究与它不一致的机会更大。",
            "caveats_zh": ["方向来自成人横断面数据（GTEx 约 20–79 岁，OneK1K 19–97 岁，各研究的年龄范围不同）；单个小样本研究的结果可能与之相反。",
                           "GTEx 年龄只有 10 岁一档的分组，z 表示方向和把握，不是变化幅度。",
                           "只有人类数据；其他物种的方向可能不同。"],
            "sources": {"gtex": "GTEx v10 public TPM (open access)", "studies": "Peters 2015, Li 2026, An 2025, Glass 2013, Xu 2024, Su 2015, "
                        "Zahn 2006, Tumasian 2021, Rodwell 2004, Reynolds 2015 (CC BY / CC0)",
                        "cell_types": "OneK1K, Yazar 2022 Science (CELLxGENE Census, CC BY 4.0)",
                        "protein": "Sun 2023 / Eldjarn 2023 (UKB-PPP), Iona 2025 (CKB), CC BY"}}


def from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    genes = payload.get("genes") or payload.get("gene")
    if isinstance(genes, str):
        genes = [g for g in re.split(r"[\s,;]+", genes) if g]
    if not genes:
        raise LKError("give genes: one or more gene symbols", "bad_input", 3)
    return lookup(lib, list(genes), payload.get("tissue"), payload.get("measure"))
