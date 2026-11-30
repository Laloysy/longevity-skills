"""Age from one plasma Olink profile with the published OrganAge model, with a gate on the NPX scale.

Method: Goeminne et al., Cell Metab 2025 (doi 10.1016/j.cmet.2024.10.005), conventional 1st-generation model
(elastic net on UK Biobank Olink Explore 3072 NPX, chronological age), fold-1 coefficients as the authors recommend;
predicted age = intercept + sum(coefficient x NPX), absent proteins contribute 0. Licence of the coefficients:
academic / non-commercial (organAging repository); see data/sources.json.

What this library adds (labelled as its own):
  scale gate   UK Biobank NPX sit near 0 for every protein (intercept 57.1 = the cohort's mean age). The gate reads
               the profile's overall offset and splits the variance of its deviations into a part that follows the UKB
               per-protein NPX SDs and a part that is the same for every protein (fit across proteins grouped by SD):
                 npx_centred     offset near 0, variance follows the SDs, about the UKB size -> the model as published
                 standardised    offset near 0, equal variance about 1 (z-scores) -> values x UKB NPX SD, then the model
                 offset_levels   values sit far from 0 (other normalisation, e.g. plate-control NPX levels):
                                 per-protein offsets unknown -> no absolute age; two profiles from one batch -> their difference
                 inconsistent    all values (nearly) equal, a variance far from the UKB size (a multiplied profile), or a
                                 mix of both parts (per-protein offsets) -> no absolute age; the difference of two profiles
                                 from one batch only when the variance itself is plausible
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


SPREAD_RANGE = (0.2, 2.5)   # accepted variance of one person's values in units of the UKB per-protein variance (NPX) or of 1 (z)
NPX_SHARE = 0.72            # NPX: at least 72% of the variance at the median protein follows the UKB SD (else per-protein offsets)
MIN_SHAPE = 200             # proteins needed to split the variance into its two parts
STD_SHARE = 0.10            # standardised: at most 10% does
# Simulated (40 profiles each, full panel / 1,000 proteins): NPX 40/40 and 39/40 read as NPX; z-scores 40/40 and 37/40 as
# standardised; x3, all-equal and per-protein offsets of SD 0.5 or 2 NPX 40/40 refused; offsets of SD 1 NPX 40/40 and 35/40.


def _variance_split(c: List[float], s: List[float]) -> Tuple[float, float]:
    """Fit var(value) = a * sd^2 + b across proteins grouped by their UKB SD (robust: median of squares per group).
    NPX on the UKB scale: a ~ 1, b ~ 0; standardised values: a ~ 0, b ~ 1; NPX with per-protein offsets: b > 0;
    NPX multiplied by k: a ~ k^2."""
    order = sorted(range(len(c)), key=lambda i: s[i])
    groups = max(2, min(8, len(c) // 10))
    xs, ys = [], []
    for gi in range(groups):
        idx = order[gi * len(order) // groups:(gi + 1) * len(order) // groups]
        if not idx:
            continue
        xs.append(_median([s[i] ** 2 for i in idx]))
        ys.append(_median([c[i] ** 2 for i in idx]) / 0.4549)  # median of chi-square(1) = 0.4549
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx > 0 else 0.0
    b = my - a * mx
    if a < 0:
        a, b = 0.0, my
    elif b < 0:
        a, b = sum(x * y for x, y in zip(xs, ys)) / max(sum(x * x for x in xs), 1e-12), 0.0
    return a, b


def gate(lib: Library, values: Dict[str, float]) -> Dict[str, Any]:
    """Scale of one profile: npx_centred | standardised | offset_levels | inconsistent, with the statistics behind it.

    The deviations of the profile from the UKB centre are split into a part that follows the UKB per-protein SD and
    a part that does not. One person on the NPX scale shows the first with about the UKB variance; standardised data
    show the second with variance about 1. Anything else (all values equal, the whole profile multiplied, offsets that
    differ per protein) is not a scale the model can read, and only differences within one batch remain usable."""
    d = _data(lib)
    ks = [k for k in values if k in d["sd"] and values[k] == values[k] and abs(values[k]) != float("inf")]
    if len(ks) < MIN_PROTEINS:
        return {"scale": "unknown", "proteins": len(ks), "relative_ok": False,
                "reason_zh": f"能对上参考的蛋白只有 {len(ks)} 个，判断不了量纲。"}
    v = [values[k] for k in ks]
    med = _median(v)
    pos = sum(1 for x in v if x > 0) / len(v)
    c = [x - med for x in v]
    s = [d["sd"][k] for k in ks]
    a, b = _variance_split(c, s)
    sd2 = _median([x * x for x in d["sd"].values()])
    npx_share = a * sd2 / (a * sd2 + b) if a * sd2 + b > 0 else 0.0
    stats = {"proteins": len(ks), "median": round(med, 3), "share_positive": round(pos, 3),
             "variance_following_ukb_sd": round(a, 3), "variance_same_for_every_protein": round(b, 3),
             "share_following_ukb_sd": round(npx_share, 3), "accepted_variance": list(SPREAD_RANGE)}
    limit = OFFSET_SDS * _median(list(d["sd"].values()))
    stats["offset_limit"] = round(limit, 2)
    lo, hi = SPREAD_RANGE
    if a * sd2 + b < lo * sd2 * 0.25:
        return {"scale": "inconsistent", **stats, "relative_ok": False, "flat": True,
                "reason_zh": "各蛋白数值几乎没有差别（例如全为 0 或同一个数）：不像一个人的实测值，不给年龄。"}
    if abs(med) > limit:
        return {"scale": "offset_levels", **stats, "relative_ok": True,
                "reason_zh": f"各蛋白数值整体偏离 0（中位数 {med:.2f}）：不是英国生物银行的 NPX 量纲（可能是按板对照定标的 NPX 水平或其他单位），"
                             "每个蛋白的偏移未知，不能给绝对年龄。"}
    sds = sorted(s)
    if len(c) < MIN_SHAPE or sds[int(0.9 * (len(sds) - 1))] ** 2 < 2.5 * sds[int(0.1 * (len(sds) - 1))] ** 2:
        # too few proteins, or nearly the same UKB SD for all of them: the two parts cannot be told apart; judge by size
        total = _median([x * x for x in c]) / 0.4549
        sd2p = _median([x * x for x in s])
        fits = {"npx_centred": total / sd2p, "standardised": total}
        name = min(fits, key=lambda k: abs(math.log(max(fits[k], 1e-9))))
        stats["shape_identifiable"] = False
        if lo <= fits[name] <= hi:
            return {"scale": name, **stats, "relative_ok": True,
                    "reason_zh": "在场蛋白的 NPX 标准差相近，分不出离散形状，只按幅度判断：" + ("按 NPX 处理。" if name == "npx_centred" else "按标准化数据处理。")}
        return {"scale": "inconsistent", **stats, "relative_ok": False,
                "reason_zh": f"幅度既不像 NPX（{fits['npx_centred']:.2f} 倍方差）也不像标准化数据（方差 {fits['standardised']:.2f}），不给年龄。"}
    if npx_share >= NPX_SHARE:
        if lo <= a <= hi:
            return {"scale": "npx_centred", **stats, "relative_ok": True,
                    "reason_zh": "数值在 0 附近、离散程度随各蛋白的 NPX 标准差变化、幅度与英国生物银行相当：按 NPX 处理。"}
        return {"scale": "inconsistent", **stats, "relative_ok": False,
                "reason_zh": f"离散形状像 NPX，但幅度是英国生物银行的 {a:.2f} 倍方差（可接受 {lo}–{hi}）：可能整体乘过系数或用了别的单位，不给年龄。"}
    if npx_share <= STD_SHARE:
        if lo <= b <= hi:
            return {"scale": "standardised", **stats, "relative_ok": True,
                    "reason_zh": "数值在 0 附近、各蛋白离散程度相同、方差约为 1：按标准化数据（如 z 分数）处理，先乘回英国生物银行各蛋白的 NPX 标准差。"}
        return {"scale": "inconsistent", **stats, "relative_ok": False,
                "reason_zh": f"各蛋白离散程度相同，但方差是 {b:.2f}（标准化数据约为 1，可接受 {lo}–{hi}）：量纲不明，不给年龄。"}
    return {"scale": "inconsistent", **stats, "relative_ok": True,
            "reason_zh": "偏离里有一部分随各蛋白 NPX 标准差变化、另一部分对每个蛋白都一样：像是每个蛋白各带不同的偏移"
                         "（不同平台或批次），绝对年龄不可靠，不给数；同一批测得的两份数据仍可比较相对差别。"}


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
    head = {"method": "organage-conventional-goeminne2025", "tier": "published", "licence_class": "non_commercial",
            "label_zh": "已发表方法：Goeminne 等 2025 OrganAge 常规（全身）蛋白年龄模型，英国生物银行 Olink 训练；量纲闸门与覆盖校正是本库加的",
            "paper": {"journal": "Cell Metab", "year": 2025, "doi": "10.1016/j.cmet.2024.10.005"},
            "licence": d["doc"].get("licence"), **lib.stamp()}
    g = gate(lib, values)
    if g.get("flat"):
        pass  # no stated scale makes equal values a measurement
    elif scale in ("npx", "npx_centred", "centred", "centered"):
        g = {**g, "scale": "npx_centred", "reason_zh": "宿主指定：NPX（英国生物银行量纲或按蛋白中心化）。"}
    elif scale in ("standardised", "standardized", "z"):
        g = {**g, "scale": "standardised", "reason_zh": "宿主指定：标准化数据。"}
    elif scale in ("offset", "offset_levels", "raw_levels"):
        g = {**g, "scale": "offset_levels", "reason_zh": "宿主指定：数值不在英国生物银行 NPX 量纲上。"}
    head["scale_gate"] = g
    if g["scale"] == "unknown":
        return {**head, "status": "input_problem", "message_zh": g["reason_zh"], "proteins_read": len(values)}
    if g["scale"] in ("offset_levels", "inconsistent"):
        return {**head, "status": "abstain", "proteins_read": len(values),
                "reason_zh": g["reason_zh"] + (" 同一批测得的两份数据可以比较相对差别（compare-age）。" if g.get("relative_ok") else "")}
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
    if ratio < 0.999:  # the reading was rescaled for the proteins that are missing: no longer the method as published
        head["tier"] = "published_with_library_correction"
    return {**head, "status": "ok", "proteins_read": len(values),
            "coverage": {"model_proteins": len(d["coef"]), "present": len(sc["present"]), "weight_share": round(sc["weight_coverage"], 3),
                         "age_sensitivity_share": round(ratio, 3)},
            "outputs": outputs,
            "model_card": {"trained_on": d["doc"].get("trained_on"), "source": d["doc"].get("source"),
                           "published_accuracy": "UKB out-of-fold r 0.94, MAE 2.1 y (paper)",
                           "library_check": "see docs/omics-v1.md (public MGH COVID-19 Olink Explore 1536 cohort, ages in bands)",
                           "tier": "published method; gate and coverage correction are this library's"},
            "caveats_zh": caveats}


def relative_pair(lib: Library, a: Dict[str, float], b: Dict[str, float]) -> Optional[Dict[str, Any]]:
    """Years by which A looks older than B with the OrganAge weights on the difference (batch offsets cancel)."""
    d = _data(lib)
    common = [k for k in a if k in b and k in d["coef"]]
    if len(common) < MIN_PROTEINS:
        return None
    ga, gb = gate(lib, a), gate(lib, b)
    if not (ga.get("relative_ok") and gb.get("relative_ok")):
        return None  # e.g. a multiplied or flat profile: differences in years would be off by the same factor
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
    return {"method": "organage-conventional-goeminne2025 (difference of two profiles)",
            "tier": "published" if ratio >= 0.999 else "published_with_library_correction", "licence_class": "non_commercial",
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
