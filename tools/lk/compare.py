"""Which of two omics profiles looks older, from published per-feature age directions (a method of this library).

Transcriptomes: genes x tissue age effects from studies that did not use GTEx (data/reference/tx_age_direction_nongtex.csv.gz,
built by tools/reference/build_tx_direction.py); tissues without their own table use the across-tissue table and are
flagged low confidence. The GTEx-trained age-band model (transcriptome.py) is reported alongside as a second,
same-source estimate.

For each protein (Olink NPX) or CpG (methylation beta or M value) that both profiles have, the profile with the higher
value gets a vote towards "older" when the feature rises with age in the reference cohort, towards "younger" when it
falls; each vote is weighted by the strength of that feature's age association (|z|). No reference means are needed,
so values from any study or lab can be compared as long as both profiles were measured the same way.

References (both CC BY, neither is a LongevityBench source):
  proteins  Iona et al., Eur J Epidemiol 2025 (doi 10.1007/s10654-025-01311-z), eTable 5: China Kadoorie Biobank,
            n=2,006, Olink Explore 3072, SD change per year of age (sex, area, fasting time, temperature, plate adjusted)
  CpGs      McCartney et al., Genome Med 2020 (Generation Scotland EPIC age EWAS), Johansson et al., PLoS One 2013 (NSPHS
            450K) and Bernabeu et al., Genome Med 2023 (Generation Scotland EPIC, n=18,413), combined by inverse variance
            on the correlation scale (tools/reference/build_dnam_direction.py --with-gs23); kept: pooled P < 1e-5 and no
            source significant in the other direction. For methylation the vote is also fused with the two samples' age
            posteriors (dnam_age.py) when that was validated to help.

Standard library only.
"""

from __future__ import annotations

import csv
import gzip
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from . import store
from .library import Library, LKError

REFS = {
    "proteomics": {"file": "data/reference/olink_age_effects_merged.csv.gz",
                   "source": "inverse-variance merge of Iona et al., Eur J Epidemiol 2025 (China Kadoorie Biobank, n=2,006) and UK Biobank "
                             "Pharma Proteomics (Sun et al., Nature 2023 ST5; Eldjarn et al., Nature 2023 ST14 where Sun has no row), all CC BY",
                   "check": "constructed pairs on a public non-benchmark Olink cohort: see docs/omics-v1.md; benchmark results are reported only by the separate evaluation repository"},
    "transcriptomics": {"file": "data/reference/tx_age_direction_nongtex.csv.gz",
                        "source": "non-GTEx age effects: Peters 2015 blood meta-analysis, Li 2026 LLFS/ILO blood, An 2025 Korean blood, Glass 2013 "
                                  "TwinsUK skin/adipose/LCL, Xu 2024 AAGMEx adipose/muscle, Su 2015, Zahn 2006, Tumasian 2021 muscle, Rodwell "
                                  "2004 kidney, Reynolds 2015 MESA monocytes/T cells (all CC BY or CC0)",
                        "check": "GTEx v10 donors outside the LongevityBench test set, pairs of different age bands: see docs/omics-v1.md"},
    "methylation": {"file": "data/reference/dnam_age_direction.csv.gz",
                    "source": "three blood age EWAS combined by inverse variance: McCartney et al., Genome Med 2020 (Generation Scotland, "
                              "doi 10.1186/s13073-019-0693-z; data doi 10.7488/ds/2709), Johansson et al., PLoS One 2013 (NSPHS, "
                              "doi 10.1371/journal.pone.0067378), Bernabeu et al., Genome Med 2023 (Generation Scotland, "
                              "doi 10.1186/s13073-023-01161-y; data doi 10.7488/ds/3792); all CC BY",
                    "check": "external GSE246337 (EPIC v2, 500 people; pairs within the series, random CpGs): vote 68% / 65% / 69% "
                             "with 50 / 200 / 1000 CpGs drawn; fused with the age posterior 71% / 76% / 86%"},
}
_CACHE: Dict[Tuple[str, str], Dict[str, Tuple[float, float, float]]] = {}
_PROTEIN_SIG_P = 2.305e-6  # the paper's Bonferroni threshold over principal components
_HAS_AB = re.compile(r"\bA:\s*-?\d[^\n]{0,200}?\bB:\s*-?\d|\bA:\s*-?\.\d", re.S)
_NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def _p_from_z(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2))


def _load(lib: Library, modality: str) -> Dict[str, Any]:
    """proteomics / methylation: feature -> (signed weight z, raw slope, p); transcriptomics: tissue -> gene -> (z, z, p)."""
    key = (str(lib.root), modality)
    if key in _CACHE:
        return _CACHE[key]
    path = lib.root / REFS[modality]["file"]
    if not path.is_file():
        raise LKError(f"reference {REFS[modality]['file']} is missing from this library", "library_broken")
    table: Dict[str, Any] = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if modality == "proteomics":
                z = float(r["z"])
                p = _p_from_z(z)
                if p < 0.05:
                    table[r["assay"]] = (z, float(r["sd_per_year"]), p)
            elif modality == "transcriptomics":
                z = float(r["z"])
                table.setdefault(r["tissue"], {})[r["gene"]] = (z, z, _p_from_z(z))
            else:
                slope = r.get("m_per_year")
                table[r["cpg"]] = (float(r["z"]), float(slope) if slope else 0.0, 0.0)
    _CACHE[key] = table
    return table


TX_TABLE_TISSUE = [("whole_blood", "blood"), ("blood", "blood"), ("skin", "skin"), ("adipose", "adipose"), ("muscle", "muscle"),
                   ("kidney", "kidney"), ("brain", "brain"), ("cells_ebv", "lcl"), ("lcl", "lcl"), ("monocyte", "monocyte"),
                   ("t_cell", "t_cell"), ("t cell", "t_cell")]


def tx_table_for(lib: Library, tissue: Optional[str]) -> Tuple[str, bool]:
    """(table tissue, has its own table) for a caller's tissue; 'any' = across-tissue fallback."""
    from . import transcriptome
    key, _ = transcriptome.resolve_tissue(lib, tissue) if tissue else (None, [])
    name = key or re.sub(r"[^a-z0-9]+", "_", str(tissue or "").casefold())
    for prefix, t in TX_TABLE_TISSUE:
        if name.startswith(prefix.replace(" ", "_")):
            return t, True
    return "any", False


def parse_pairs(text: str) -> Dict[str, Tuple[float, float]]:
    """Feature -> (value A, value B) from text such as 'ELN (A: 0.31, B: -0.12)' or 'cg16867657 (...) ... A: 0.73, B: 0.54',
    or from two blocks 'Participant A: ... GENE (0.3); ...' / 'Participant B: ...'."""
    pairs: Dict[str, Tuple[float, float]] = {}
    if not _HAS_AB.search(text):  # the lazy cg ... A: scan below is quadratic on long text without any "A:"
        return _blocks(text)
    for m in re.finditer(rf"\b(cg\d{{8}})\b.*?\bA:\s*({_NUM}),\s*B:\s*({_NUM})", text, re.S):
        pairs.setdefault(m.group(1), (float(m.group(2)), float(m.group(3))))
    for m in re.finditer(rf"\b([A-Za-z][A-Za-z0-9_.\-]*)\s*\(\s*A:\s*({_NUM}),\s*B:\s*({_NUM})", text):
        if not m.group(1).startswith("cg"):
            pairs.setdefault(m.group(1).upper(), (float(m.group(2)), float(m.group(3))))
    if pairs:
        return pairs
    return _blocks(text)


def _blocks(text: str) -> Dict[str, Tuple[float, float]]:
    blocks = re.split(r"(?im)^\s*(?:participant|individual|person|sample|subject)\s+B\s*[:：]", text)
    if len(blocks) == 2:
        a, b = (_single(x) for x in blocks)
        return {k: (a[k], b[k]) for k in a if k in b}
    return {}


def _single(text: str) -> Dict[str, float]:
    out = {m.group(1).upper(): float(m.group(2)) for m in re.finditer(rf"\b([A-Za-z][A-Za-z0-9_.\-]*)\s*\(\s*({_NUM})\s*\)", text)}
    for m in re.finditer(rf"\b(cg\d{{8}})\b[^;\n]*?(?:beta|β|value)?\s*[:=]?\s*({_NUM})\s*(?:[;\n]|$)", text, re.I):
        out.setdefault(m.group(1), float(m.group(2)))
    return out


def compare_age(lib: Library, pairs: Dict[str, Tuple[float, float]], modality: Optional[str] = None,
                tissue: Optional[str] = None) -> Dict[str, Any]:
    if not pairs:
        return {"status": "input_problem", "message_zh": "没有读到两份可以逐项比较的数值（例如 ELN (A: 0.3, B: -0.1) 或两段 Participant A/B）。"}
    if modality is None:
        modality = "methylation" if sum(k.startswith("cg") for k in pairs) > len(pairs) / 2 else "proteomics"
    if modality not in REFS:
        raise LKError("modality must be proteomics, methylation or transcriptomics", "bad_input", 3)
    table_tissue, own_table = None, True
    if modality == "transcriptomics":
        table_tissue, own_table = tx_table_for(lib, tissue)
        ref = _load(lib, modality).get(table_tissue, {})
    else:
        ref = _load(lib, modality)
    present = [(k, a, b) for k, (a, b) in pairs.items() if k in ref and a == a and b == b]
    strict = {"proteomics": _PROTEIN_SIG_P, "transcriptomics": 2.7e-3}.get(modality, 1.0)  # transcripts: |z| >= 3
    used = [x for x in present if ref[x[0]][2] < strict]
    low_confidence = False
    if len(used) < 5 and len(present) >= 5:  # too few strongly age-related features: fall back to nominal ones, say so
        used, low_confidence = present, True
    if modality == "transcriptomics" and not own_table:
        low_confidence = True
    head = {"method": f"age-direction vote ({modality})",
            "label_zh": "本库的方法：按已发表队列里每项随年龄升降的方向投票（不是已发表时钟，只比较谁更“老”，不估年龄）",
            "reference": REFS[modality]["source"], "independent_check": REFS[modality]["check"], **lib.stamp()}
    if modality == "transcriptomics":
        head.update({"tissue": tissue, "reference_table": table_tissue, "tissue_specific_table": own_table,
                     "provenance": "different_cohorts (no GTEx)"})
    if len(used) < 5:
        return {**head, "status": "input_problem",
                "message_zh": f"两份数据里能在参考表中找到的只有 {len(used)} 项，至少要 5 项。", "features_given": len(pairs)}
    older_a = sum(abs(ref[k][0]) for k, a, b in used if (a > b) == (ref[k][0] > 0) and a != b)
    older_b = sum(abs(ref[k][0]) for k, a, b in used if (a < b) == (ref[k][0] > 0) and a != b)
    total = older_a + older_b
    share_a = older_a / total if total else 0.5
    top = sorted(used, key=lambda x: -abs(ref[x[0]][0]))[:8]
    looks = "A" if share_a > 0.5 else "B" if share_a < 0.5 else "tie"
    age_post = _age_posterior(lib, pairs, share_a) if modality == "methylation" else None
    if age_post and age_post.get("p_A_older_fused") is not None:
        p = age_post["p_A_older_fused"]
        looks = "A" if p > 0.5 else "B" if p < 0.5 else "tie"
    return {**head, "status": "ok",
            "outputs": {"looks_older": looks,
                        "weighted_share_for_A_older": round(share_a, 3),
                        **({"p_A_older": age_post.get("p_A_older_fused", age_post.get("p_A_older_posterior"))}
                           if age_post and age_post.get("status") == "ok" else {}),
                        "features_used": len(used), "features_given": len(pairs), "low_confidence": low_confidence},
            **({"age_posterior": age_post} if age_post else {}),
            "strongest_features": [{"feature": k, "A": a, "B": b, "rises_with_age": ref[k][0] > 0,
                                    "points_to": ("A" if (a > b) == (ref[k][0] > 0) else "B") if a != b else "tie"}
                                   for k, a, b in top],
            "caveats_zh": (["这个组织没有专属的年龄方向表，改用跨组织合并表投票，把握较低。"] if modality == "transcriptomics" and not own_table else []) +
                          (["强年龄相关的项目不到 5 个，改用名义显著（P<0.05）的项目投票，把握较低。"] if low_confidence and own_table else []) + ["两份数据必须用同一平台、同样的标准化方法测得，否则差别可能来自批次而不是年龄。",
                           "只判断谁“看起来”更老；得分接近 0.5 时说明区分不开。不给具体年龄，也不是生物年龄。",
                           f"独立核对（参考队列与题源不重叠）：{REFS[modality]['check']}。"]}


def _tx_levels(profile: Dict[str, Any]) -> Tuple[Dict[str, float], bool]:
    """gene -> comparable level from one parsed expression profile; True when an absent gene means 'lower than listed'."""
    kind = profile.get("kind")
    if kind == "values":
        return dict(profile["values"]), False
    if kind == "bins":
        bins = profile["bins"]
        return {g: float(len(bins) - i) for i, b in enumerate(bins) for g in b}, False
    if kind == "ranked":
        r = profile["ranked"]
        return {g: float(len(r) - i) for i, g in enumerate(r) if g}, True
    return {}, False


def compare_transcriptomes(lib: Library, pa: Dict[str, Any], pb: Dict[str, Any], tissue: Optional[str], bands: Any = None) -> Dict[str, Any]:
    from . import transcriptome
    la, ca = _tx_levels(pa)
    lb, cb = _tx_levels(pb)
    keys = set(la) | set(lb) if (ca and cb) else set(la) & set(lb)
    pairs = {k: (la.get(k, 0.0), lb.get(k, 0.0)) for k in keys}
    out = compare_age(lib, pairs, "transcriptomics", tissue)
    out["input"] = {"A": pa.get("kind"), "B": pb.get("kind"), "genes_compared": len(pairs)}
    if tissue:
        model = transcriptome.compare_two(lib, pa, pb, tissue, bands)
        out["gtex_model"] = {k: model.get(k) for k in ("status", "p_a_older", "looks_older", "pairwise_check", "provenance")}
        if model.get("status") == "ok":
            out["gtex_model"]["A"] = {k: model["A"].get(k) for k in ("outputs", "model_used", "input")}
            out["gtex_model"]["B"] = {k: model["B"].get(k) for k in ("outputs", "model_used", "input")}
    else:
        out["gtex_model"] = {"status": "tissue_needed", "message_zh": "给出组织后还会附上 GTEx 训练的年龄段模型（同源不同人）。"}
    return out


def _age_posterior(lib: Library, pairs: Dict[str, Tuple[float, float]], share_a: float) -> Optional[Dict[str, Any]]:
    """Both samples' age posteriors (dnam_age) and P(A older), fused with the vote when that was validated to help."""
    from . import dnam_age
    try:
        a = {k: v[0] for k, v in pairs.items() if k.startswith("cg")}
        b = {k: v[1] for k, v in pairs.items() if k.startswith("cg")}
        got = dnam_age.compare_pair(lib, a, b, share_a)
    except LKError as exc:
        return {"status": "not_computed", "message_zh": str(exc)}
    if got and got.get("status") == "ok":
        got["label_zh"] = ("两份样本各自的年龄后验（本库参考模型）及 A 更老的概率；"
                           + ("与方向投票按外部标定的权重融合后决定 looks_older。" if got.get("p_A_older_fused") is not None
                              else "融合在标定中没有比投票更好，looks_older 仍按投票。"))
    return got


def compare_from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    from . import proteome, transcriptome
    modality = payload.get("modality")
    tissue = payload.get("tissue")
    if modality == "transcriptomics" or (tissue and modality is None):
        if payload.get("profile_a") is not None and payload.get("profile_b") is not None:
            pa = transcriptome.profile_from_payload(lib, payload["profile_a"])
            pb = transcriptome.profile_from_payload(lib, payload["profile_b"])
        else:
            text = store.resolve(payload)
            two = transcriptome.split_two(text) if isinstance(text, str) else None
            if not two:
                return {"status": "input_problem", "message_zh": "没有读到两份表达谱（两段 Sample A / Sample B，或 profile_a / profile_b）。"}
            pa, pb = transcriptome.parse_profile(lib, two[0]), transcriptome.parse_profile(lib, two[1])
        return compare_transcriptomes(lib, pa, pb, tissue, payload.get("bands"))
    if payload.get("profile_a") and payload.get("profile_b"):
        a, b = payload["profile_a"], payload["profile_b"]
        if not isinstance(a, dict) or not isinstance(b, dict):
            raise LKError("profile_a and profile_b must be objects {feature: value}", "bad_input", 3)
        norm = lambda k: k if str(k).startswith("cg") else str(k).upper()  # noqa: E731
        a = {norm(k): float(v) for k, v in a.items()}
        b = {norm(k): float(v) for k, v in b.items()}
        pairs = {k: (a[k], b[k]) for k in a if k in b}
    elif isinstance(store.resolve(payload), str):
        pairs = parse_pairs(store.resolve(payload))
    else:
        raise LKError("give panel_ref, panel_text, or profile_a and profile_b", "bad_input", 3)
    if modality is None:
        modality = "methylation" if pairs and sum(k.startswith("cg") for k in pairs) > len(pairs) / 2 else "proteomics"
    if modality == "proteomics":
        named = {}
        for k, v in pairs.items():
            n = proteome.norm_name(lib, k) or k
            named.setdefault(n, v)
        pairs = named
    out = compare_age(lib, pairs, modality)
    if modality == "proteomics" and out.get("status") == "ok":
        a = {k: v[0] for k, v in pairs.items()}
        b = {k: v[1] for k, v in pairs.items()}
        rel = proteome.relative_pair(lib, a, b)
        if rel:
            out["organage_difference"] = rel
    return out


def looks_pairwise_omics(text: str) -> bool:
    if not _HAS_AB.search(text):
        return False
    return len(re.findall(rf"\(\s*A:\s*{_NUM},\s*B:\s*{_NUM}", text)) >= 10 or \
        len(re.findall(rf"\bcg\d{{8}}\b.*?\bA:\s*{_NUM},\s*B:\s*{_NUM}", text[:200000], re.S)) >= 10
