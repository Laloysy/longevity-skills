"""Age from one plasma Olink profile with the published OrganAge model, with a gate on the NPX scale.

Method: Goeminne et al., Cell Metab 2025 (doi 10.1016/j.cmet.2024.10.005), conventional 1st-generation model
(elastic net on UK Biobank Olink Explore 3072 NPX, chronological age), fold-1 coefficients as the authors recommend;
predicted age = intercept + sum(coefficient x NPX), absent proteins contribute 0. Licence of the coefficients:
academic / non-commercial (organAging repository); see data/sources.json.

What this library adds (labelled as its own):
  scale gate   UK Biobank NPX sit near 0 for every protein (intercept 57.1 = the cohort's mean age). The gate reads
               the profile's overall offset and whether its spread follows the UKB per-protein NPX SDs (NPX scale) or
               is the same for every protein (standardised, e.g. z-scores):
                 npx_centred     offset near 0, spread like NPX  -> the model as published
                 standardised    offset near 0, equal spread     -> values x UKB NPX SD (the authors' rescaling), then the model
                 offset_levels   values sit far from 0 (other normalisation, e.g. plate-control NPX levels):
                                 per-protein offsets unknown -> no absolute age; two profiles from one batch -> their difference
  coverage     missing proteins enter at the UKB mean, which pulls the estimate toward 57. From published per-protein
               age slopes (CKB + UKB-PPP, NPX per year) the expected slope of the prediction on age over the proteins
               present (kappa) is known; the corrected estimate rescales the deviation to the full model's slope, and
               the interval widens with the missing share.
Standard library only.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from . import reference, store
from .library import Library, LKError

ORGANAGE = "data/reference/olink_organage_goeminne2025.json.gz"
EFFECTS = "data/reference/olink_age_effects_merged.csv.gz"
_CACHE: Dict[str, Any] = {}
_NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
SIGMA_EXTERNAL = 4.2  # years: residual SD of a UKB-trained proteomic clock in an external cohort (ProtAge in CKB, R2 0.82, age SD ~10)
OFFSET_SDS = 3.0      # |median NPX| beyond 3 x the median UKB per-protein NPX SD (about 1.6) is not on the UK Biobank scale
MIN_PROTEINS = 20


def _data(lib: Library) -> Dict[str, Any]:
    key = str(lib.root)
    if key in _CACHE:
        return _CACHE[key]
    p = lib.root / ORGANAGE
    e = lib.root / EFFECTS
    if not p.is_file() or not e.is_file():
        raise LKError("protein reference files are missing from this library", "library_broken")
    doc = json.load(gzip.open(p, "rt", encoding="utf-8"))
    eff, alias = {}, {}
    with gzip.open(e, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            eff[r["assay"]] = r
            if r["gene"] and r["gene"].upper() != r["assay"]:
                alias[r["gene"].upper()] = r["assay"]
    conv = {k.upper(): v for k, v in doc["models"]["conventional"]["coefficients"].items()}
    sd = {k.upper(): v for k, v in doc["ukb_npx_sd"].items()}
    slope = {k: float(r["npx_per_year"]) for k, r in eff.items() if r.get("npx_per_year")}
    kfull = sum(w * slope.get(k, 0.0) for k, w in conv.items())
    org = {k.upper(): v for k, v in doc["models"]["organismal"]["coefficients"].items()}
    out = {"doc": doc, "coef": conv, "intercept": doc["models"]["conventional"]["intercept"], "sd": sd, "slope": slope,
           "kappa_full": kfull, "effects": eff, "alias": alias,
           "organismal": {"coef": org, "intercept": doc["models"]["organismal"]["intercept"],
                          "kappa_full": sum(w * slope.get(k, 0.0) for k, w in org.items())}}
    _CACHE[key] = out
    return out


def norm_name(lib: Library, name: str) -> Optional[str]:
    d = _data(lib)
    u = re.sub(r"\s+", "", str(name)).upper().replace("_", "-")
    if u in d["sd"] or u in d["effects"]:
        return u
    if u in d["alias"]:
        return d["alias"][u]
    u2 = u.replace("-", "")
    for cand in (u2, u.replace(".", "-")):
        if cand in d["sd"] or cand in d["effects"]:
            return cand
    return None


def parse_npx(lib: Library, text: str) -> Dict[str, float]:
    """Protein -> NPX from 'NAME (0.31)', 'NAME: 0.31', 'NAME = 0.31', 'NAME<TAB>0.31' (names the references know)."""
    out: Dict[str, float] = {}
    for m in re.finditer(rf"(?<![A-Za-z0-9_\-.])([A-Za-z][A-Za-z0-9_\-.]*)\s*(?:\(\s*|[:=\t,]\s*|\s+)({_NUM})(?![\d.])", text):
        n = norm_name(lib, m.group(1))
        if n and n not in out:
            out[n] = float(m.group(2))
    return out


def _median(xs: List[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def gate(lib: Library, values: Dict[str, float]) -> Dict[str, Any]:
    """Scale of one profile: npx_centred | standardised | offset_levels, with the statistics behind it."""
    d = _data(lib)
    ks = [k for k in values if k in d["sd"]]
    if len(ks) < MIN_PROTEINS:
        return {"scale": "unknown", "proteins": len(ks), "reason_zh": f"能对上参考的蛋白只有 {len(ks)} 个，判断不了量纲。"}
    v = [values[k] for k in ks]
    med = _median(v)
    pos = sum(1 for x in v if x > 0) / len(v)
    # does the spread follow the UKB NPX SDs (NPX scale) or not (standardised)? Gaussian log-likelihood per protein,
    # each shape with its own best overall scale; values beyond 4 robust SDs are capped.
    c = [x - med for x in v]
    s = [d["sd"][k] for k in ks]

    def ll(shape: List[float]) -> float:
        u = [ci / si for ci, si in zip(c, shape)]
        mad = _median([abs(x) for x in u]) / 0.6745 or 1e-6
        uu = [max(-6 * mad, min(6 * mad, x)) for x in u]
        scale = math.sqrt(sum(x * x for x in uu) / len(uu)) or 1e-6
        return -sum(math.log(scale * si) for si in shape) - 0.5 * sum(min((x / scale) ** 2, 16.0) for x in u)

    llr = (ll(s) - ll([1.0] * len(s))) / len(s)
    stats = {"proteins": len(ks), "median": round(med, 3), "share_positive": round(pos, 3), "llr_npx_vs_standardised": round(llr, 4)}
    limit = OFFSET_SDS * _median(list(d["sd"].values()))
    stats["offset_limit"] = round(limit, 2)
    if abs(med) > limit:
        return {"scale": "offset_levels", **stats,
                "reason_zh": f"各蛋白数值整体偏离 0（中位数 {med:.2f}）：不是英国生物银行的 NPX 量纲（可能是按板对照定标的 NPX 水平或其他单位），"
                             "每个蛋白的偏移未知，不能给绝对年龄。"}
    if llr >= 0:
        return {"scale": "npx_centred", **stats,
                "reason_zh": "数值在 0 附近、离散程度随各蛋白的 NPX 标准差变化：按 NPX（英国生物银行量纲或按蛋白中心化）处理。"}
    return {"scale": "standardised", **stats,
            "reason_zh": "数值在 0 附近、各蛋白离散程度相同：按标准化数据（如 z 分数）处理，先乘回英国生物银行各蛋白的 NPX 标准差。"}


def _score(lib: Library, values: Dict[str, float], scale: str) -> Dict[str, Any]:
    d = _data(lib)
    present = [k for k in values if k in d["coef"]]
    x = {k: values[k] * (d["sd"].get(k, 1.0) if scale == "standardised" else 1.0) for k in present}
    pred = d["intercept"] + sum(d["coef"][k] * x[k] for k in present)
    kcov = sum(d["coef"][k] * d["slope"].get(k, 0.0) for k in present)
    w_all = sum(abs(w) * d["sd"].get(k, 0.5) for k, w in d["coef"].items())
    w_cov = sum(abs(d["coef"][k]) * d["sd"].get(k, 0.5) for k in present)
    miss_var = sum((w * d["sd"].get(k, 0.5)) ** 2 for k, w in d["coef"].items() if k not in values)
    return {"present": present, "pred": pred, "kappa_cov": kcov, "weight_coverage": w_cov / w_all if w_all else 0.0, "miss_var": miss_var}


def protein_age(lib: Library, values: Dict[str, float], scale: Optional[str] = None, bands: Any = None) -> Dict[str, Any]:
    d = _data(lib)
    head = {"method": "organage-conventional-goeminne2025", "tier": "published",
            "label_zh": "已发表方法：Goeminne 等 2025 OrganAge 常规（全身）蛋白年龄模型，英国生物银行 Olink 训练；量纲闸门与覆盖校正是本库加的",
            "paper": {"journal": "Cell Metab", "year": 2025, "doi": "10.1016/j.cmet.2024.10.005"},
            "licence": d["doc"].get("licence"), **lib.stamp()}
    g = gate(lib, values)
    if scale in ("npx", "npx_centred", "centred", "centered"):
        g = {**g, "scale": "npx_centred", "reason_zh": "宿主指定：NPX（英国生物银行量纲或按蛋白中心化）。"}
    elif scale in ("standardised", "standardized", "z"):
        g = {**g, "scale": "standardised", "reason_zh": "宿主指定：标准化数据。"}
    elif scale in ("offset", "offset_levels", "raw_levels"):
        g = {**g, "scale": "offset_levels", "reason_zh": "宿主指定：数值不在英国生物银行 NPX 量纲上。"}
    head["scale_gate"] = g
    if g["scale"] == "unknown":
        return {**head, "status": "input_problem", "message_zh": g["reason_zh"], "proteins_read": len(values)}
    if g["scale"] == "offset_levels":
        return {**head, "status": "abstain", "reason_zh": g["reason_zh"] + " 同一批测得的两份数据可以比较相对差别（compare-age）。",
                "proteins_read": len(values)}
    sc = _score(lib, values, g["scale"])
    ratio = sc["kappa_cov"] / d["kappa_full"] if d["kappa_full"] else 0.0
    if ratio < 0.2 or len(sc["present"]) < MIN_PROTEINS:
        return {**head, "status": "abstain", "proteins_read": len(values), "model_proteins_present": len(sc["present"]),
                "reason_zh": f"模型的 {len(d['coef'])} 个蛋白里只有 {len(sc['present'])} 个在输入中，按已发表的逐蛋白年龄斜率只能解释模型对年龄敏感度的 "
                             f"{ratio:.0%}，填补后的结果几乎全是英国生物银行的平均年龄，不给数。"}
    corrected = d["intercept"] + (sc["pred"] - d["intercept"]) / ratio
    sigma = math.sqrt(SIGMA_EXTERNAL ** 2 + sc["miss_var"] / ratio ** 2)
    lo, hi = corrected - 1.645 * sigma, corrected + 1.645 * sigma
    custom = reference.parse_bands(bands or "<30,30-39,40-49,50-59,60-69,70+")
    from .transcriptome import _phi, continuous_bands
    probs = {lab: round(_phi((up - corrected) / sigma) - _phi((low - corrected) / sigma), 3) for lab, low, up in continuous_bands(custom)}
    outputs = {"published_prediction": round(sc["pred"], 1), "age_estimate": round(corrected, 1), "interval_90": [round(lo, 1), round(hi, 1)],
               "band_probability": probs, "most_likely_band": max(probs, key=probs.get),
               "years_vs_ukb_mean_age": round(corrected - d["intercept"], 1)}
    o = d["organismal"]
    xs = {k: values[k] * (d["sd"].get(k, 1.0) if g["scale"] == "standardised" else 1.0) for k in values if k in o["coef"]}
    o_pred = o["intercept"] + sum(o["coef"][k] * v for k, v in xs.items())
    o_ratio = sum(o["coef"][k] * d["slope"].get(k, 0.0) for k in xs) / o["kappa_full"] if o["kappa_full"] else 0.0
    if o_ratio >= 0.2:
        outputs["organismal_model"] = {"published_prediction": round(o_pred, 1),
                                       "age_estimate": round(o["intercept"] + (o_pred - o["intercept"]) / o_ratio, 1),
                                       "proteins_present": f"{len(xs)}/{len(o['coef'])}", "age_sensitivity_share": round(o_ratio, 3),
                                       "note_zh": "OrganAge 全身（organismal）模型：只用非器官特异的蛋白，供对照。"}
    caveats = ["published_prediction 是原模型（缺失蛋白按 0 即英国生物银行均值）；age_estimate 按覆盖到的蛋白的年龄敏感度把偏离放大回完整模型的斜率（本库的校正）。",
               "英国生物银行之外的队列里同类模型的误差约 4 岁（ProtAge 在中国慢性病前瞻性研究 R² 0.82）；区间已按缺失蛋白加宽，蛋白之间的相关按独立近似，可能偏窄。",
               "如果这批数据是按蛋白中心化或标准化过的，绝对数以英国生物银行平均年龄 57.1 岁为锚，只有 years_vs_ukb_mean_age（相对同批中心的偏离）有意义。"]
    if ratio < 0.7:
        caveats.append(f"只覆盖了模型年龄敏感度的 {ratio:.0%}：缺失蛋白按均值填补会把原模型结果拉向 57 岁，校正后区间较宽。")
    return {**head, "status": "ok", "proteins_read": len(values),
            "coverage": {"model_proteins": len(d["coef"]), "present": len(sc["present"]), "weight_share": round(sc["weight_coverage"], 3),
                         "age_sensitivity_share": round(ratio, 3)},
            "outputs": outputs,
            "model_card": {"trained_on": d["doc"].get("trained_on"), "source": d["doc"].get("source"),
                           "published_accuracy": "UKB out-of-fold r 0.94, MAE 2.1 y (paper)",
                           "library_check": "see docs/omics-v1.md (public MGH COVID-19 Olink Explore 1536 cohort, ages in bands; not a LongevityBench cohort)",
                           "tier": "published method; gate and coverage correction are this library's"},
            "caveats_zh": caveats}


def relative_pair(lib: Library, a: Dict[str, float], b: Dict[str, float]) -> Optional[Dict[str, Any]]:
    """Years by which A looks older than B with the OrganAge weights on the difference (batch offsets cancel)."""
    d = _data(lib)
    common = [k for k in a if k in b and k in d["coef"]]
    if len(common) < MIN_PROTEINS:
        return None
    ga, gb = gate(lib, a), gate(lib, b)
    std = ga["scale"] == "standardised" and gb["scale"] == "standardised"
    diff = sum(d["coef"][k] * (a[k] - b[k]) * (d["sd"].get(k, 1.0) if std else 1.0) for k in common)
    kcov = sum(d["coef"][k] * d["slope"].get(k, 0.0) for k in common)
    ratio = kcov / d["kappa_full"] if d["kappa_full"] else 0.0
    if ratio < 0.2:
        return None
    miss = sum((w * d["sd"].get(k, 0.5)) ** 2 for k, w in d["coef"].items() if k not in common)
    sigma = math.sqrt(2) * math.sqrt(SIGMA_EXTERNAL ** 2 + miss / ratio ** 2)
    est = diff / ratio
    from .transcriptome import _phi
    return {"method": "organage-conventional-goeminne2025 (difference of two profiles)", "tier": "published",
            "years_a_minus_b": round(est, 1), "p_a_older": round(_phi(est / sigma), 3),
            "proteins_in_both": len(common), "age_sensitivity_share": round(ratio, 3),
            "scale": {"A": ga.get("scale"), "B": gb.get("scale")},
            "note_zh": "两份数据的差乘以模型系数；同一批测得时每个蛋白的偏移相互抵消，所以不需要绝对量纲。"}


def from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("proteins") is not None:
        vals = {}
        for k, v in (payload["proteins"] or {}).items():
            n = norm_name(lib, k)
            if n:
                vals[n] = float(v)
        return protein_age(lib, vals, payload.get("scale"), payload.get("bands"))
    text = store.resolve(payload)
    if not isinstance(text, str):
        raise LKError("give proteins {name: NPX}, panel_text or panel_ref", "bad_input", 3)
    return protein_age(lib, parse_npx(lib, text), payload.get("scale"), payload.get("bands"))


def looks_like_proteins(lib: Library, text: str) -> bool:
    return len(parse_npx(lib, text[:400000])) >= MIN_PROTEINS
