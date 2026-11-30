"""Age band from one bulk RNA-seq profile, and which of two profiles looks older (a reference model of this library).

Model: data/reference/gtex_tx_age_models.json.gz, fitted by tools/reference/fit_gtex_age.py on GTEx v10 public gene
TPM with every sample of the LongevityBench GTEx test donors removed. Same source as that benchmark's GTEx items,
different individuals: the model card says so (`same_source_different_individuals`).

Inputs (structure only; nothing is read from the wording around the data):
  values   gene -> expression (TPM, log TPM or any monotone scale; only the order within the sample is used when the
           profile covers most of the tissue's expressed genes)
  bins     genes grouped into expression bins, ordered from highest to lowest
  ranked   an ordered list of the most expressed genes (first = highest)
The tissue is given by the caller; the engine never guesses it. Standard library only.
"""

from __future__ import annotations

import bisect
import gzip
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from . import reference, store
from .library import Library, LKError

MODEL_FILE = "data/reference/gtex_tx_age_models.json.gz"
VALID_FILE = "data/reference/gtex_tx_age_validation.json"
ALIAS_FILE = "data/reference/gene_aliases.json.gz"
GTEX_BANDS = [("20-29", 20, 30), ("30-39", 30, 40), ("40-49", 40, 50), ("50-59", 50, 60), ("60-69", 60, 70), ("70-79", 70, 80)]
_CACHE: Dict[str, Any] = {}
_NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
_SYM = r"[A-Za-z][A-Za-z0-9]*(?:[-.][A-Za-z0-9]+)*"

# Names a caller may use for a tissue -> model key. Broad GTEx tissue types map to the pooled model of their sites.
TISSUE_NAMES = {
    "blood": "whole_blood", "whole blood": "whole_blood", "peripheral blood": "whole_blood",
    "muscle": "muscle_skeletal", "skeletal muscle": "muscle_skeletal", "muscle - skeletal": "muscle_skeletal",
    "adipose tissue": "adipose", "fat": "adipose", "blood vessel": "artery", "arteries": "artery",
    "skin": "skin", "brain": "brain", "colon": "colon", "esophagus": "esophagus", "heart": "heart", "kidney": "kidney",
    "cervix uteri": "cervix", "cervix": "cervix", "salivary gland": "minor_salivary_gland",
    "small intestine": "small_intestine_terminal_ileum", "breast": "breast_mammary_tissue",
    "nerve": "nerve_tibial", "lcl": "cells_ebv-transformed_lymphocytes", "lymphoblastoid cell line": "cells_ebv-transformed_lymphocytes",
    "ebv-transformed lymphocytes": "cells_ebv-transformed_lymphocytes", "fibroblasts": "cells_cultured_fibroblasts",
    "cultured fibroblasts": "cells_cultured_fibroblasts", "adrenal": "adrenal_gland",
}


def _load(lib: Library, rel: str) -> Any:
    key = f"{lib.root}:{rel}"
    if key not in _CACHE:
        path = lib.root / rel
        if not path.is_file():
            raise LKError(f"reference {rel} is missing from this library", "library_broken")
        opener = gzip.open if rel.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8") as fh:
            _CACHE[key] = json.load(fh)
    return _CACHE[key]


def models(lib: Library) -> Dict[str, Any]:
    return _load(lib, MODEL_FILE)


def validation(lib: Library) -> Dict[str, Any]:
    return _load(lib, VALID_FILE)


def _fold(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).casefold()).strip()


def resolve_tissue(lib: Library, tissue: Optional[str]) -> Tuple[Optional[str], List[str]]:
    """model key for a caller's tissue name, and the list of keys this library has."""
    keys = sorted(models(lib)["models"])
    if not tissue:
        return None, keys
    f = _fold(tissue)
    by_fold = {_fold(k): k for k in keys}
    if f in by_fold:
        return by_fold[f], keys
    named = TISSUE_NAMES.get(f) or TISSUE_NAMES.get(f.replace(" tissue", ""))
    if named in keys:
        return named, keys
    for k in keys:  # GTEx site names, e.g. "Skin - Sun Exposed (Lower leg)" -> skin_sun_exposed_lower_leg
        if _fold(k) == f.replace("  ", " "):
            return k, keys
    return None, keys


class Genes:
    """Recognise gene symbols: approved symbols the references use, HGNC aliases, MT- spellings."""

    def __init__(self, lib: Library):
        doc = _load(lib, ALIAS_FILE)
        self.symbols = {s.upper(): s for s in doc["symbols"]}
        self.aliases = doc["aliases"]

    def norm(self, token: str) -> Optional[str]:
        u = token.strip().upper()
        if u in self.symbols:
            return self.symbols[u]
        return self.aliases.get(u)


def genes(lib: Library) -> Genes:
    key = f"{lib.root}:genes"
    if key not in _CACHE:
        _CACHE[key] = Genes(lib)
    return _CACHE[key]


# ---------------------------------------------------------------- parsing (structure only)

_BIN_WORDS = [(r"\b(?:highest|very high|top)\b|最高", 3.0), (r"\bhigh(?:ly)?\b|高", 2.0), (r"\b(?:medium|moderate|mid(?:dle)?|intermediate)\b|中", 1.0),
              (r"\b(?:lowest|very low|bottom)\b|最低", -1.0), (r"\blow\b|低", 0.0)]


def _bin_level(label: str) -> Optional[float]:
    m = re.findall(_NUM, label)
    if m:
        nums = [float(x) for x in m[:2]]
        return sum(nums) / len(nums)
    for pat, v in _BIN_WORDS:
        if re.search(pat, label, re.I):
            return v
    return None


def parse_profile(lib: Library, text: str) -> Dict[str, Any]:
    """One profile from text: {'kind': 'values'|'bins'|'ranked'|None, ...}."""
    g = genes(lib)
    # bins: "<label>: GENE, GENE, GENE ..." lines with at least 3 genes and no number after each gene
    bins: List[Tuple[Optional[float], str, List[str]]] = []
    for line in re.split(r"[\n;|]+", text):
        m = re.match(r"^\s*([^:：]{1,60})[:：]\s*(.+)$", line)
        if not m:
            continue
        toks = [t for t in re.split(r"[,，\s]+", m.group(2).strip()) if t]
        names = [g.norm(t.strip("()[]{}.")) for t in toks]
        if len(toks) >= 3 and sum(1 for n in names if n) >= max(3, 0.6 * len(toks)) and not any(re.fullmatch(_NUM, t) for t in toks):
            bins.append((_bin_level(m.group(1)), m.group(1).strip(), [n for n in names if n]))
    if len(bins) >= 2:
        if all(b[0] is not None for b in bins) and len({b[0] for b in bins}) == len(bins):
            ordered = [b[2] for b in sorted(bins, key=lambda b: -b[0])]
            return {"kind": "bins", "bins": ordered, "bin_labels": [b[1] for b in sorted(bins, key=lambda b: -b[0])]}
        return {"kind": "bins_unordered", "bin_labels": [b[1] for b in bins]}
    # values: GENE <sep> number
    vals: Dict[str, float] = {}
    for m in re.finditer(rf"(?<![A-Za-z0-9_\-.])({_SYM})\s*(?:[:=\t,]|\(|\s)\s*({_NUM})(?![\d.])\)?", text):
        n = g.norm(m.group(1))
        if n and n not in vals:
            vals[n] = float(m.group(2))
    if len(vals) >= 50:  # fewer would be a lab panel whose names happen to be gene symbols
        return {"kind": "values", "values": vals}
    # ranked: a run of gene symbols separated by commas, spaces, '>' or new lines
    toks = [t.strip("()[]{}.\"'") for t in re.split(r"[,，;>\s]+", text) if t.strip()]
    best: List[str] = []
    run: List[str] = []
    misses = 0
    for t in toks:
        n = g.norm(t) if re.fullmatch(_SYM, t or "") else None
        if n:
            run.append(n)
            misses = 0
        elif run and misses < 2 and re.fullmatch(_SYM, t or "") and not re.fullmatch(_NUM, t):
            run.append("")  # an unrecognised symbol keeps its place in the order
            misses += 1
        else:
            if sum(1 for x in run if x) > sum(1 for x in best if x):
                best = run
            run, misses = [], 0
    if sum(1 for x in run if x) > sum(1 for x in best if x):
        best = run
    while best and not best[-1]:
        best.pop()
    if sum(1 for x in best if x) >= 20:
        return {"kind": "ranked", "ranked": best}
    return {"kind": None, "values": vals}


_PEOPLE = re.compile(r"(?im)^\s*(?:participant|individual|person|sample|subject|donor|profile|样本|受试者|参与者)\s*([AB12甲乙])\s*[:：]")


def split_two(text: str) -> Optional[Tuple[str, str]]:
    marks = list(_PEOPLE.finditer(text))
    if len(marks) != 2:
        return None
    return text[marks[0].end():marks[1].start()], text[marks[1].end():]


def profile_from_payload(lib: Library, p: Any) -> Dict[str, Any]:
    """Structured profile from a caller: {gene: value} | {"values": {...}} | {"ranked": [...]} | {"bins": [[...], ...]}."""
    g = genes(lib)
    if isinstance(p, dict) and ("ranked" in p or "bins" in p or "values" in p):
        if "ranked" in p:
            return {"kind": "ranked", "ranked": [g.norm(str(x)) or "" for x in p["ranked"]]}
        if "bins" in p:
            return {"kind": "bins", "bins": [[n for n in (g.norm(str(x)) for x in b) if n] for b in p["bins"]]}
        p = p["values"]
    if isinstance(p, dict):
        vals = {}
        for k, v in p.items():
            n = g.norm(str(k))
            try:
                if n:
                    vals[n] = float(v)
            except (TypeError, ValueError):
                continue
        return {"kind": "values", "values": vals}
    if isinstance(p, list):
        return {"kind": "ranked", "ranked": [g.norm(str(x)) or "" for x in p]}
    raise LKError("expression profile must be {gene: value}, {'ranked': [...]} or {'bins': [[...], ...]}", "bad_input", 3)


# ---------------------------------------------------------------- inference

def _phi(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def _apply(sub: Dict[str, Any], feats: Dict[str, float]) -> Tuple[float, int]:
    total, present = sub["c0"], 0
    for gname, mu, w in zip(sub["genes"], sub["mean"], sub["w"]):
        v = feats.get(gname)
        if v is not None:
            total += w * (v - mu)
            present += 1
    return total, present


def _percentiles(vals: Dict[str, float], universe: List[str], ref_cdf: List[float], scale: Optional[str]) -> Tuple[Dict[str, float], str]:
    uni = set(universe)
    inu = {k: v for k, v in vals.items() if k in uni}
    coverage = len(inu) / max(1, len(universe))
    if coverage >= 0.5 or scale not in ("tpm", "log1p_tpm", "log2_tpm1"):
        order = sorted(inu, key=lambda k: inu[k])
        n = len(order)
        out: Dict[str, float] = {}
        i = 0
        while i < n:  # average rank for ties
            j = i
            while j + 1 < n and inu[order[j + 1]] == inu[order[i]]:
                j += 1
            r = (i + j) / 2 + 0.5
            for k in order[i:j + 1]:
                out[k] = r / n
            i = j + 1
        return out, "rank among the given genes of the tissue's expressed-gene set"
    conv = {"tpm": math.log1p, "log1p_tpm": lambda x: x, "log2_tpm1": lambda x: x * math.log(2)}[scale]
    out = {}
    for k, v in inu.items():
        x = conv(max(v, 0.0)) if scale == "tpm" else conv(v)
        pos = bisect.bisect_left(ref_cdf, x)
        out[k] = min(0.9999, max(0.0001, pos / (len(ref_cdf) - 1)))
    return out, "value placed on the tissue's typical within-sample distribution of log1p TPM (partial gene set)"


def continuous_bands(bands: Optional[List[Tuple[str, int, int]]]) -> List[Tuple[str, float, float]]:
    """[(label, from, to)) on continuous age. Custom bands include their upper year; a year shared by two bands
    (45 in 30-45 and 45-60) goes to the higher band, as in the rest of the library."""
    if not bands:
        return [(lab, float(lo), float(hi)) for lab, lo, hi in GTEX_BANDS]
    srt = sorted(bands, key=lambda b: b[1])
    out = []
    for i, (lab, lo, hi) in enumerate(srt):
        up = hi + 1.0
        if i + 1 < len(srt) and srt[i + 1][1] <= hi + 1:
            up = float(srt[i + 1][1])
        out.append((lab, float(lo), up))
    order = {b[0]: i for i, b in enumerate(bands)}
    return sorted(out, key=lambda b: order[b[0]])


def _band_probs(cal: Dict[str, float], yhat: float, bands: Optional[List[Tuple[str, int, int]]]) -> Tuple[Dict[str, float], float, float]:
    m = min(95.0, max(5.0, cal["a"] + cal["b"] * yhat))  # far outside the training range: hold at the edge
    s = cal["s"]
    # latent age truncated to the GTEx range 20-79.99
    lo_t, hi_t = _phi((20 - m) / s), _phi((80 - m) / s)
    z = max(hi_t - lo_t, 1e-9)

    def mass(lo: float, hi: float) -> float:
        lo, hi = max(lo, 20), min(hi, 80)
        return 0.0 if hi <= lo else (_phi((hi - m) / s) - _phi((lo - m) / s)) / z

    probs = {}
    for lab, lo, hi in continuous_bands(bands):
        probs[lab] = round(mass(lo, hi), 3)
    # mean of the truncated normal
    a, b = (20 - m) / s, (80 - m) / s
    pdf = lambda x: math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)  # noqa: E731
    mean = m + s * (pdf(a) - pdf(b)) / z
    return probs, mean, s


def _quantile(cal: Dict[str, float], yhat: float, q: float) -> float:
    m, s = min(95.0, max(5.0, cal["a"] + cal["b"] * yhat)), cal["s"]
    lo, hi = 20.0, 80.0
    flo, fhi = _phi((lo - m) / s), _phi((hi - m) / s)
    target = flo + q * (fhi - flo)
    for _ in range(60):
        mid = (lo + hi) / 2
        if _phi((mid - m) / s) < target:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 1)


def estimate(lib: Library, profile: Dict[str, Any], tissue: Optional[str], bands: Any = None,
             value_scale: Optional[str] = None) -> Dict[str, Any]:
    meta = models(lib)
    key, keys = resolve_tissue(lib, tissue)
    head = {"method": "gtex-tx-age-reference", "tier": "library_reference",
            "label_zh": "本库的参考模型：GTEx v10 公开表达数据按组织训练的年龄段模型（不是已发表方法）",
            "provenance": meta.get("provenance"), **lib.stamp()}
    if not tissue:
        return {**head, "status": "tissue_needed", "message_zh": "需要宿主给出组织（例如 whole_blood、skin、muscle_skeletal）；引擎不从文字里猜组织。",
                "tissues": keys}
    if key is None:
        return {**head, "status": "abstain", "reason_zh": f"没有组织「{tissue}」的模型。", "tissues": keys}
    m = meta["models"][key]
    v = (validation(lib).get("tissues") or {}).get(key, {})
    kind = profile.get("kind")
    used: Dict[str, Any]
    if kind == "bins_unordered":
        return {**head, "status": "input_problem", "tissue": key,
                "message_zh": "读到了分档的基因列表，但看不出哪一档表达最高；请按从高到低的顺序传 bins。", "bin_labels": profile.get("bin_labels")}
    if kind == "values":
        vals = profile["values"]
        uni_n = len(m["universe"])
        feats, how = _percentiles(vals, m["universe"], m["ref_cdf_log1p_tpm"], value_scale)
        sub_name, sub = "full", m["full"]
        if len(feats) < 50:
            return {**head, "status": "input_problem", "tissue": key,
                    "message_zh": f"表达谱里能对上这个组织表达基因的只有 {len(feats)} 个，至少要 50 个。", "genes_given": len(vals)}
        used = {"kind": "values", "genes_given": len(vals), "genes_in_tissue_set": len(feats), "tissue_expressed_genes": uni_n,
                "feature": how, "value_scale": value_scale or "not given (only the order within the sample is used)"}
        val_key = "full" if len(feats) >= 0.5 * uni_n else "full_half_of_genes_missing"
    elif kind == "bins":
        bins = [b for b in profile["bins"] if b]
        uni = set(m["universe"])
        total = sum(len([x for x in b if x in uni]) for b in bins)
        feats, below = {}, 0
        for b in reversed(bins):  # lowest bin first
            inb = [x for x in b if x in uni]
            for x in inb:
                feats[x] = (below + len(inb) / 2) / max(total, 1)
            below += len(inb)
        nb = min((int(k) for k in m["bins"]), key=lambda k: abs(math.log(k) - math.log(max(len(bins), 2))))
        if len(bins) > 30:
            sub_name, sub = "full", m["full"]
        else:
            sub_name, sub = f"bins{nb}", m["bins"][str(nb)]
        used = {"kind": "bins", "bins_given": len(bins), "genes_in_tissue_set": len(feats), "model_bins": nb}
        val_key = sub_name
        if len(feats) < 50:
            return {**head, "status": "input_problem", "tissue": key, "message_zh": f"分档列表里能对上的基因只有 {len(feats)} 个，至少要 50 个。"}
    elif kind == "ranked":
        ranked = profile["ranked"]
        n = len(ranked)
        uni = set(m["universe"])
        if n >= 0.5 * len(m["universe"]):  # a (nearly) complete ordering: use it as ranks
            known = [x for x in ranked if x in uni]
            feats = {x: 1 - (i + 0.5) / len(known) for i, x in enumerate(known)}
            sub_name, sub, val_key = "full", m["full"], "full"
            used = {"kind": "ranked", "list_length": n, "recognised": len(known), "treated_as": "complete ordering"}
        else:
            nn = min((int(k) for k in m["topn"]), key=lambda k: abs(math.log(k) - math.log(max(n, 2))))
            feats = {x: 1 - i / n for i, x in enumerate(ranked) if x}
            sub_name, sub, val_key = f"top{nn}", m["topn"][str(nn)], f"top{nn}"
            used = {"kind": "ranked", "list_length": n, "recognised": sum(1 for x in ranked if x), "model_list_length": nn,
                    "feature": "1 - (position-1)/N for listed genes, 0 for the rest"}
            if sum(1 for x in ranked if x) < 20:
                return {**head, "status": "input_problem", "tissue": key, "message_zh": "有序基因名单里能识别的基因少于 20 个。"}
            feats = {**{gname: 0.0 for gname in sub["genes"]}, **feats}
    else:
        return {**head, "status": "input_problem", "tissue": key,
                "message_zh": "没有读到表达谱：需要 基因→数值、按表达量分档的基因列表，或按表达量排好序的基因名单（基因+数值至少 50 个，名单至少 20 个基因）。"}
    yhat, present = _apply(sub, feats)
    custom = reference.parse_bands(bands)
    probs, mean, s = _band_probs(sub["calibration"], yhat, custom)
    cv = v.get(val_key) or {}
    out = {**head, "status": "ok", "tissue": key, "input": {**used, "model_genes_present": f"{present}/{len(sub['genes'])}"},
           "model_used": sub_name,
           "outputs": {"band_probability": probs, "most_likely_band": max(probs, key=probs.get),
                       "age_estimate": round(mean, 1),
                       "interval_90": [_quantile(sub["calibration"], yhat, 0.05), _quantile(sub["calibration"], yhat, 0.95)]},
           "latent": {"mean": round(min(95.0, max(5.0, sub["calibration"]["a"] + sub["calibration"]["b"] * yhat)), 2), "sd": round(s, 2)},
           "model_card": {"trained_on": meta.get("trained_on"), "gtex_files": m.get("gtex_files"),
                          "training_samples": v.get("samples_used"), "training_donors": v.get("donors_used"),
                          "excluded": meta.get("excluded"), "samples_of_excluded_donors_dropped": v.get("samples_of_excluded_donors_dropped"),
                          "validation": "5-fold cross-validation grouped by donor (GTEx, test donors excluded)",
                          "cv_" + val_key: {k: cv.get(k) for k in ("band_accuracy", "within_one_band", "mae_years_vs_band_midpoint",
                                                                   "spearman", "pairwise_accuracy", "majority_band_rate") if k in cv},
                          "tier": "library_reference", "provenance": meta.get("provenance")},
           "caveats_zh": ["GTEx 是死后捐献者的组织，年龄只有 10 岁一档；20 岁以下、80 岁以上不在训练范围内。",
                          "同源不同人：模型与某基准的 GTEx 部分来自同一数据库，但该基准所有测试供体的全部样本在训练前已剔除。",
                          "输出是“这份表达谱像哪个年龄段的人”，不是生物年龄。"]}
    lat = sub["calibration"]["a"] + sub["calibration"]["b"] * yhat
    if not 5.0 <= lat <= 95.0:
        out["caveats_zh"].append(f"模型读数（{lat:.0f}）远在训练范围之外：这份输入不像 GTEx 的同组织样本（组织、平台或格式可能不对），结果按边界处理，不可信。")
        out["input"]["far_outside_training_range"] = True
    if present < 0.5 * len(sub["genes"]):
        out["caveats_zh"].append(f"模型用到的 {len(sub['genes'])} 个基因里只有 {present} 个在输入中，其余按训练均值填补，结果会偏向中间年龄段。")
    return out


def compare_two(lib: Library, a: Dict[str, Any], b: Dict[str, Any], tissue: Optional[str], bands: Any = None,
                value_scale: Optional[str] = None) -> Dict[str, Any]:
    ea, eb = estimate(lib, a, tissue, bands, value_scale), estimate(lib, b, tissue, bands, value_scale)
    out: Dict[str, Any] = {"method": "gtex-tx-age-reference (two profiles)", "tier": "library_reference",
                           "provenance": models(lib).get("provenance"), "A": ea, "B": eb}
    if ea.get("status") == "ok" and eb.get("status") == "ok":
        la, lb = ea["latent"], eb["latent"]
        p = _phi((la["mean"] - lb["mean"]) / math.sqrt(la["sd"] ** 2 + lb["sd"] ** 2))
        out["status"] = "ok"
        out["p_a_older"] = round(p, 3)
        out["looks_older"] = "A" if p > 0.5 else "B" if p < 0.5 else "tie"
        out["pairwise_check"] = (ea["model_card"].get("cv_" + ea["model_used"]) or {}).get("pairwise_accuracy")
    else:
        out["status"] = ea.get("status") if ea.get("status") != "ok" else eb.get("status")
    return out


def from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    tissue, bands, scale = payload.get("tissue"), payload.get("bands"), payload.get("value_scale")
    if payload.get("profile_a") is not None and payload.get("profile_b") is not None:
        return compare_two(lib, profile_from_payload(lib, payload["profile_a"]), profile_from_payload(lib, payload["profile_b"]), tissue, bands, scale)
    if payload.get("expression") is not None:
        return estimate(lib, profile_from_payload(lib, payload["expression"]), tissue, bands, scale)
    text = store.resolve(payload)
    if not isinstance(text, str):
        raise LKError("give expression, profile_a and profile_b, panel_text or panel_ref", "bad_input", 3)
    two = split_two(text)
    if two:
        return compare_two(lib, parse_profile(lib, two[0]), parse_profile(lib, two[1]), tissue, bands, scale)
    return estimate(lib, parse_profile(lib, text), tissue, bands, scale)


def looks_like_expression(lib: Library, text: str) -> bool:
    try:
        return parse_profile(lib, text[:3000000]).get("kind") in ("values", "bins", "ranked", "bins_unordered")
    except LKError:
        return False
