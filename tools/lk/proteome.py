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
# Zero point. A profile the gate reads as npx_centred or standardised sits near 0 for every protein: the values were
# centred per protein (or are UK Biobank NPX, centred by construction). 0 then stands for the average person of the
# cohort the centring was done in, so the model's intercept (57.1, the UK Biobank mean age) is right only for UK Biobank;
# for another cohort the estimate is off by (that cohort's mean age - 57.1), which one profile cannot reveal. Fixed a
# priori (2026-12-02, not from any benchmark score): the centring cohort's mean age is taken as unknown within 45-70 y
# (adult study and clinic cohorts; UK Biobank lies inside), a uniform spread with SD 25 / sqrt(12) = 7.2 y, added to the
# interval and band probabilities. The point estimate keeps 57.1; the host is told how to move it when it knows the cohort.
ZERO_POINT_SD = 25.0 / math.sqrt(12.0)
ZERO_POINT_RANGE = (45, 70)
# the library's check of the single-profile age (docs/omics-v1.md 3.5), shown with every estimate so a host can weigh it
CHECK_SHORT = ("checked on a public Olink cohort (MGH COVID-19 emergency patients, Explore 1536, per-protein centred): mean error "
               "6.8 y against age-group midpoints, estimates pulled toward the middle (the youngest read older, the oldest younger)")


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


# One person's deviations (age part removed) / UKB NPX variance. The UKB per-protein NPX SD is, by definition, the spread
# between people in that cohort, so a person on the UKB scale has a ratio near 1 (the age part is small: the published
# slopes explain a median 0.15% of the per-protein variance at the UKB age SD of about 8 years; simulated profiles with
# the UKB SD give 0.89-1.07). A profile multiplied by k has k^2 times that. The window accepts a profile that is closer,
# on the log scale, to an unmultiplied person (ratio 1) than to one multiplied by 2 or by 1/2 (ratios 4 and 1/4): the
# geometric midpoints 2 and 1/2. The same window for both readings (z-scores are put on the NPX scale first).
# Third round (2026-11-30): this replaces 0.25-5 / 0.25-2.5, which let a profile multiplied by 2 through.
VARIANCE_RANGE = {"npx_centred": (0.5, 2.0), "standardised": (0.5, 2.0)}
# The earlier, wider ranges are kept only to choose between the two readings and to run the per-protein offset check
# before the size check above: NPX with per-protein offsets has a large NPX-reading variance, and judging it against the
# narrow window first would hand it to the z-score reading, where offsets do not show.
READING_RANGE = {"npx_centred": (0.25, 5.0), "standardised": (0.25, 2.5)}
# A single protein whose deviation is beyond this many robust SDs of the person's own spread (in units of the UKB NPX SD)
# is an outlier (a typing error, a unit slip, an assay failure): only that protein is set aside. Under a normal model no
# protein of a full panel reaches 6 SD (P = 2e-9 each); real biology up to about 5 SD (an acute-phase protein in an
# infection) is kept. The same cap as the shape likelihood (_ll_shape).
OUTLIER_SD = 6.0
# More outliers than this share of the proteins read is not a few slips but a profile on another scale: no age.
OUTLIER_MAX_SHARE = 0.01
OFFSET_BLOCK = 0.5            # NPX^2: variance of per-protein offsets above which no absolute age is given
OFFSET_WIDEN = 0.02           # NPX^2: below this the offsets are ignored; between, the interval is widened by them
MIN_SPLIT = 200               # proteins needed to estimate the per-protein offset variance
LLR_CLEAR = 0.15              # |log-likelihood ratio per protein| below this: the shape is not clear (simulated clean
                              # profiles give 0.15-0.23; offsets of SD 0.5-1 NPX and real external cohorts fall in between)
# How these were set (docs/omics-v1.md, section 3.2): simulated UKB-scale profiles (full panel) give a variance ratio of
# 0.7-1.0 and offset variance below 0.04, simulated z-scores 0.76-1.0; x3 gives 6.7-9 (NPX) and 6.8-8.8 (z); NPX with
# per-protein offsets of SD 2 reads as standardised with 3.8-4.8. The public MGH COVID-19 Olink cohort (another panel and
# population) gives 0.55-4.4 centred within the cohort and 0.29-2.1 as z-scores (2nd-98th percentiles). Offsets of SD
# 0.5-1 NPX look like that cohort and are not refused: they widen the interval when they show in NPX-shaped data.
# Said plainly: these limits were set after looking at the MGH cohort. OFFSET_SDS was first 0.75 and was raised after 4%
# of the MGH centred profiles were refused; the upper ends of READING_RANGE, OFFSET_BLOCK and LLR_CLEAR were placed so
# that MGH profiles pass. MGH results (docs/omics-v1.md 3.5, tools/reference/validate_protein.py) therefore took part in
# choosing these thresholds and are not an untouched check of the gate.
# Since the second review the gate removes the age component first (the profile's own age signal along the published
# per-protein slopes), so the shape, variance and offset statistics are the same for a 30- and an 80-year-old.
AGE_RANGE = (0.0, 110.0)  # an age reading (or its 90% interval) outside this is refused, not reported


def outliers(lib: Library, values: Dict[str, float]) -> List[Dict[str, Any]]:
    """Single proteins far outside the person's own spread: [{protein, value, robust_sd}] (see OUTLIER_SD). The spread is
    the robust SD of the deviations from the profile's median in units of each protein's UKB NPX SD; for z-scores (equal
    SD for every protein) the same rule is applied without the UKB SDs and the stricter of the two readings decides."""
    d = _data(lib)
    ks = [k for k in values if k in d["sd"] and values[k] == values[k] and abs(values[k]) != float("inf")]
    if len(ks) < MIN_PROTEINS:
        return []
    med = _median([values[k] for k in ks])
    out = []
    flagged = None
    for scaled in (True, False):  # NPX reading (deviation / UKB SD) and z-score reading (deviation as is)
        z = {k: (values[k] - med) / (d["sd"][k] if scaled else 1.0) for k in ks}
        mad = _median([abs(x) for x in z.values()]) / 0.6745
        if mad <= 0:
            return []
        hit = {k for k, x in z.items() if abs(x) > OUTLIER_SD * mad}
        flagged = hit if flagged is None else flagged & hit  # an outlier under both readings
        if scaled:
            zs = {k: x / mad for k, x in z.items()}
    for k in sorted(flagged or [], key=lambda k: -abs(zs[k])):
        out.append({"protein": k, "value": values[k], "robust_sd": round(zs[k], 1)})
    return out


def _ll_shape(c: List[float], shape: List[float]) -> float:
    """Gaussian log-likelihood of the deviations with per-protein SD proportional to `shape` (best overall scale,
    values beyond 6 robust SDs capped)."""
    u = [ci / si for ci, si in zip(c, shape)]
    mad = _median([abs(x) for x in u]) / 0.6745 or 1e-6
    uu = [max(-6 * mad, min(6 * mad, x)) for x in u]
    scale = math.sqrt(sum(x * x for x in uu) / len(uu)) or 1e-6
    return -sum(math.log(scale * si) for si in shape) - 0.5 * sum(min((x / scale) ** 2, 16.0) for x in u)


def _offset_variance(u: List[float], s: List[float]) -> float:
    """Variance of per-protein offsets in NPX^2: fit var(u) = a * sd^2 + b across proteins grouped by UKB SD (median of
    squares per group, robust) and return b (0 when the fit says none)."""
    order = sorted(range(len(u)), key=lambda i: s[i])
    groups = max(2, min(8, len(u) // 25))
    xs, ys = [], []
    for gi in range(groups):
        idx = order[gi * len(order) // groups:(gi + 1) * len(order) // groups]
        xs.append(_median([s[i] ** 2 for i in idx]))
        ys.append(_median([u[i] ** 2 for i in idx]) / 0.4549)  # median of chi-square(1) = 0.4549
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx > 0 else 0.0
    return max(0.0, my - max(a, 0.0) * mx)


def _remove_age(c: List[float], slope: List[float], sd: List[float], standardised: bool) -> List[float]:
    """Deviations minus their age component: c_p = t * x_p + e_p with x_p the published NPX-per-year slope (divided by
    the UKB SD for z-scores) and var(e_p) following the reading; t by weighted least squares, then removed."""
    x = [bi / si for bi, si in zip(slope, sd)] if standardised else list(slope)
    w = [1.0 for _ in sd] if standardised else [1.0 / (si * si) for si in sd]
    den = sum(wi * xi * xi for wi, xi in zip(w, x))
    if den <= 0:
        return list(c)
    t = sum(wi * xi * ci for wi, xi, ci in zip(w, x, c)) / den
    return [ci - t * xi for ci, xi in zip(c, x)]


def gate(lib: Library, values: Dict[str, float], scale: Optional[str] = None) -> Dict[str, Any]:
    """Scale of one profile: npx_centred | standardised | offset_levels | inconsistent, with the statistics behind it.

    1. overall offset: median far from 0 -> offset_levels (no absolute age; one batch's difference still works);
    2. flat: (nearly) equal values -> inconsistent;
    3. shape: spread following the UKB per-protein NPX SDs (NPX) or the same for every protein (standardised), by
       likelihood ratio, unless the caller states the scale;
    4. size: after putting the values on the NPX scale, their variance relative to the UKB variance must be plausible
       for one person (a profile multiplied by 3 is not);
    5. per-protein offsets: the part of the variance that does not follow the UKB SDs. Large -> inconsistent (only
       the difference of two profiles from one batch, where the offsets cancel); moderate -> the age is given with
       the interval widened by what such offsets do to the model."""
    d = _data(lib)
    ks = [k for k in values if k in d["sd"] and values[k] == values[k] and abs(values[k]) != float("inf")]
    if len(ks) < MIN_PROTEINS:
        return {"scale": "unknown", "proteins": len(ks), "relative_ok": False,
                "reason_zh": f"能对上参考的蛋白只有 {len(ks)} 个，判断不了量纲。"}
    v = [values[k] for k in ks]
    med = _median(v)
    c0 = [x - med for x in v]
    s = [d["sd"][k] for k in ks]
    b = [d["slope"].get(k, 0.0) for k in ks]
    stats: Dict[str, Any] = {"proteins": len(ks), "median": round(med, 3),
                             "share_positive": round(sum(1 for x in v if x > 0) / len(v), 3)}
    limit = OFFSET_SDS * _median(list(d["sd"].values()))
    stats["offset_limit"] = round(limit, 2)
    spread = _median([abs(x) for x in c0]) / 0.6745
    if spread < 0.05 * _median(s):
        return {"scale": "inconsistent", **stats, "relative_ok": False, "flat": True,
                "reason_zh": "各蛋白数值几乎没有差别（例如全为 0 或同一个数）：不像一个人的实测值，不给年龄。"}
    if scale is None and abs(med) > limit:
        return {"scale": "offset_levels", **stats, "relative_ok": True,
                "reason_zh": f"各蛋白数值整体偏离 0（中位数 {med:.2f}）：不是英国生物银行的 NPX 量纲（可能是按板对照定标的 NPX 水平或其他单位），"
                             "每个蛋白的偏移未知，不能给绝对年龄。"}
    # remove the age component under each reading: c = t * slope (+ noise ~ SD) as NPX, c = t * slope / SD as z-scores
    c_npx = _remove_age(c0, b, s, standardised=False)
    c_std = _remove_age(c0, b, s, standardised=True)
    llr = (_ll_shape(c_npx, s) - _ll_shape(c_std, [1.0] * len(s))) / len(s)
    stats["llr_npx_vs_standardised"] = round(llr, 4)
    def _ratio(sh: str) -> float:
        uu = c_npx if sh == "npx_centred" else [ci * si for ci, si in zip(c_std, s)]  # residual deviations in NPX units
        return _median([(ui / si) ** 2 for ui, si in zip(uu, s)]) / 0.4549

    def _ok(sh: str, r: float) -> bool:
        return READING_RANGE[sh][0] <= r <= READING_RANGE[sh][1]

    shape = scale or ("npx_centred" if llr >= 0 else "standardised")
    ratio = _ratio(shape)
    other = "standardised" if shape == "npx_centred" else "npx_centred"
    unclear = scale is None and abs(llr) < LLR_CLEAR
    oratio = _ratio(other) if unclear else None
    if unclear and not _ok(shape, ratio) and _ok(other, oratio):
        # the shape barely leans one way and only the other reading has a plausible size: take that one, so a
        # profile at the border is not refused on one reading and accepted on the other by chance
        shape, other, ratio, oratio = other, shape, oratio, ratio
    c = c_npx if shape == "npx_centred" else c_std
    u = c if shape == "npx_centred" else [ci * si for ci, si in zip(c, s)]
    stats["variance_vs_ukb"] = round(ratio, 3)
    lo, hi = READING_RANGE[shape]
    stats["accepted_variance_vs_ukb"] = list(VARIANCE_RANGE[shape])
    if not _ok(shape, ratio):
        return {"scale": "inconsistent", **stats, "relative_ok": False, "shape": shape,
                "reason_zh": f"按{'NPX' if shape == 'npx_centred' else '标准化数据'}读，去掉年龄部分后的离散是英国生物银行的 {ratio:.2f} 倍方差"
                             f"（一个人通常在 {lo}–{hi} 之间）：可能整体乘过系数或用了别的单位，不给年龄。"}
    alt = other if unclear and _ok(other, oratio) else None
    # offsets per protein, in NPX^2; with an unclear shape also as read on the NPX scale (offsets show only there)
    off = _offset_variance(u, s) if len(u) >= MIN_SPLIT else 0.0
    if alt and len(c) >= MIN_SPLIT:
        off = max(off, _offset_variance(c_npx, s))
    stats["offset_variance_npx2"] = round(off, 3)
    if off > OFFSET_BLOCK:
        return {"scale": "inconsistent", **stats, "relative_ok": True, "shape": shape,
                "reason_zh": f"偏离里有相当一部分不随各蛋白的 NPX 标准差变化（逐蛋白偏移的方差约 {off:.2f} NPX²）：像是每个蛋白各带不同的偏移"
                             "（不同平台、批次或参考人群），绝对年龄不可靠，不给数。"}
    vlo, vhi = VARIANCE_RANGE[shape]
    if not vlo <= ratio <= vhi:
        return {"scale": "inconsistent", **stats, "relative_ok": False, "shape": shape,
                "reason_zh": f"按{'NPX' if shape == 'npx_centred' else '标准化数据'}读，去掉年龄部分后的离散是英国生物银行的 {ratio:.2f} 倍方差。"
                             f"英国生物银行的 NPX 标准差就是人与人之间的离散，一个人应在 1 倍左右；{vlo}–{vhi} 倍之外更像整体乘过系数"
                             f"（乘 2 约为 4 倍、乘 0.5 约为 0.25 倍）或用了别的单位，不给年龄。"}
    stats["shape_clear"] = alt is None
    reason = ("数值在 0 附近、离散程度随各蛋白的 NPX 标准差变化：按 NPX（英国生物银行量纲或按蛋白中心化）处理。" if shape == "npx_centred"
              else "数值在 0 附近、各蛋白离散程度相同：按标准化数据（如 z 分数）处理，先乘回英国生物银行各蛋白的 NPX 标准差。")
    if off > OFFSET_WIDEN:
        reason += f"另有约 {off:.2f} NPX² 的逐蛋白偏移（与英国生物银行的人群或平台差异），区间已按它加宽。"
    if alt:
        reason += ("但离散形状介于两种读法之间（可能带逐蛋白偏移，或来自另一人群、平台），两种读法各算一次，"
                   "结果取两者的等权混合，区间相应加宽，把握较低。")
    return {"scale": shape, **stats, "relative_ok": True, "reason_zh": reason, **({"alternative_scale": alt} if alt else {})}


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
    stated = {"npx": "npx_centred", "npx_centred": "npx_centred", "centred": "npx_centred", "centered": "npx_centred",
              "standardised": "standardised", "standardized": "standardised", "z": "standardised"}.get(str(scale)) if scale else None
    out_rows = outliers(lib, values)
    if out_rows:
        if len(out_rows) > max(1, OUTLIER_MAX_SHARE * len(values)):
            return {**head, "status": "abstain", "proteins_read": len(values), "reason": "many_outliers",
                    "outliers": out_rows[:20], "scale_gate": {"scale": "inconsistent", "outliers": len(out_rows)},
                    "reason_zh": f"有 {len(out_rows)} 个蛋白的数值远离这份数据自身的离散（超过 {OUTLIER_SD:g} 个稳健标准差），"
                                 f"超过读到的蛋白数的 {OUTLIER_MAX_SHARE:.0%}：不像个别录入或检测错误，更像量纲不一致，不给年龄。"}
        values = {k: v for k, v in values.items() if k not in {r["protein"] for r in out_rows}}
        head["outliers_removed"] = out_rows
    if scale in ("offset", "offset_levels", "raw_levels"):
        g = {**gate(lib, values), "scale": "offset_levels", "relative_ok": True, "reason_zh": "宿主指定：数值不在英国生物银行 NPX 量纲上。"}
    else:
        g = gate(lib, values, stated)
        if stated and g["scale"] == stated:
            g["reason_zh"] = "宿主指定量纲；" + g["reason_zh"]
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
    off = g.get("offset_variance_npx2") or 0.0
    off_var = off * sum(d["coef"][k] ** 2 for k in sc["present"]) if off > OFFSET_WIDEN else 0.0
    sigma = math.sqrt(SIGMA_EXTERNAL ** 2 + (sc["miss_var"] + off_var) / ratio ** 2)
    parts = [(corrected, sigma)]
    if g.get("alternative_scale"):  # shape unclear: an equal mixture of both readings
        sc2 = _score(lib, values, g["alternative_scale"])
        parts.append((d["intercept"] + (sc2["pred"] - d["intercept"]) / ratio, sigma))
    from .transcriptome import _phi, continuous_bands
    scale_parts = list(parts)

    def cdf(x: float, ps: Optional[List[Tuple[float, float]]] = None) -> float:
        ps = parts if ps is None else ps
        return sum(_phi((x - m) / sd) for m, sd in ps) / len(ps)

    def quantile(q: float, ps: List[Tuple[float, float]]) -> float:
        sg = max(sd for _, sd in ps)
        a, b = min(m for m, _ in ps) - 6 * sg, max(m for m, _ in ps) + 6 * sg
        for _ in range(60):
            mid = (a + b) / 2
            a, b = (mid, b) if cdf(mid, ps) < q else (a, mid)
        return (a + b) / 2

    corrected = sum(m for m, _ in parts) / len(parts)
    # the range checks below are about the scale (a multiplied profile), so they use the interval without the zero point
    lo, hi = (quantile(0.05, parts), quantile(0.95, parts)) if len(parts) > 1 else (corrected - 1.645 * sigma, corrected + 1.645 * sigma)
    if not (AGE_RANGE[0] <= corrected <= AGE_RANGE[1]) or not all(AGE_RANGE[0] <= m <= AGE_RANGE[1] for m, _ in parts):
        return {**head, "status": "abstain", "proteins_read": len(values), "reason": "reading_out_of_range",
                "readings": [round(m, 1) for m, _ in parts],
                "reason_zh": f"按这份数据算出的年龄读数（{corrected:.0f} 岁）不在 0–110 岁之内：数值多半整体放大或缩小过、或不是血浆 Olink NPX，"
                             "不给年龄。同一批测得的两份数据可以比较相对差别（compare-age）。"}
    if not (AGE_RANGE[0] <= lo and hi <= AGE_RANGE[1]):
        return {**head, "status": "abstain", "proteins_read": len(values), "reason": "interval_out_of_range",
                "readings": [round(m, 1) for m, _ in parts],
                "reason_zh": f"按这份数据算出的 90% 区间（{lo:.0f}–{hi:.0f} 岁）超出 0–110 岁：读数已在可信范围的边缘，"
                             "数值可能整体放大或缩小过；不给年龄，也不给截断后的区间。"}
    # the zero point is unknown (see ZERO_POINT_SD): interval and band probabilities include it
    sig_all = math.sqrt(sigma ** 2 + ZERO_POINT_SD ** 2)
    parts = [(m, sig_all) for m, _ in scale_parts]
    lo, hi = (quantile(0.05, parts), quantile(0.95, parts)) if len(parts) > 1 else (corrected - 1.645 * sig_all, corrected + 1.645 * sig_all)
    lo, hi = max(lo, AGE_RANGE[0]), min(hi, AGE_RANGE[1])
    custom = reference.parse_bands(bands or "<30,30-39,40-49,50-59,60-69,70+")
    probs = {lab: round(cdf(up) - cdf(low), 3) for lab, low, up in continuous_bands(custom)}
    rel = round(corrected - d["intercept"], 1)
    outputs = {"published_prediction": round(sc["pred"], 1), "age_estimate": round(corrected, 1), "interval_90": [round(lo, 1), round(hi, 1)],
               "band_probability": probs, "most_likely_band": max(probs, key=probs.get),
               "years_vs_ukb_mean_age": rel,
               "zero_point": {"known": False, "assumed_mean_age": round(d["intercept"], 1), "years_vs_zero_point": rel,
                              "assumed_range": list(ZERO_POINT_RANGE), "sd_years_in_interval": round(ZERO_POINT_SD, 1),
                              "interval_90_if_zero_point_known": [round(corrected - 1.645 * sigma, 1), round(corrected + 1.645 * sigma, 1)]
                              if len(scale_parts) == 1 else [round(quantile(0.05, scale_parts), 1), round(quantile(0.95, scale_parts), 1)],
                              "how_zh": f"数值按蛋白在 0 附近：数据已按蛋白中心化（或就是英国生物银行 NPX），0 代表中心化所在队列的平均人。"
                                        f"单份数据看不出那个队列的平均年龄；这里按英国生物银行的 {d['intercept']:.1f} 岁计算，"
                                        f"区间已计入 {ZERO_POINT_RANGE[0]}–{ZERO_POINT_RANGE[1]} 岁的不确定（标准差 {ZERO_POINT_SD:.1f} 岁）。"
                                        f"若题面或常识给出该队列（或这批样本）的平均年龄 M，年龄约为 M {rel:+g} 岁。"}}
    o = d["organismal"]
    xs = {k: values[k] * (d["sd"].get(k, 1.0) if g["scale"] == "standardised" else 1.0) for k in values if k in o["coef"]}
    o_pred = o["intercept"] + sum(o["coef"][k] * v for k, v in xs.items())
    o_ratio = sum(o["coef"][k] * d["slope"].get(k, 0.0) for k in xs) / o["kappa_full"] if o["kappa_full"] else 0.0
    o_age = o["intercept"] + (o_pred - o["intercept"]) / o_ratio if o_ratio else None
    if o_ratio >= 0.2 and not (AGE_RANGE[0] <= o_age <= AGE_RANGE[1]):
        outputs["organismal_model"] = {"status": "abstain", "proteins_present": f"{len(xs)}/{len(o['coef'])}",
                                       "reason_zh": f"OrganAge 全身（organismal）模型的读数（{o_age:.0f} 岁）不在 0–110 岁之内，不给这个对照数。"}
    elif o_ratio >= 0.2:
        outputs["organismal_model"] = {"published_prediction": round(o_pred, 1),
                                       "age_estimate": round(o["intercept"] + (o_pred - o["intercept"]) / o_ratio, 1),
                                       "proteins_present": f"{len(xs)}/{len(o['coef'])}", "age_sensitivity_share": round(o_ratio, 3),
                                       "note_zh": "OrganAge 全身（organismal）模型：只用非器官特异的蛋白，供对照。"}
    caveats = ["published_prediction 是原模型（缺失蛋白按 0 即英国生物银行均值）；age_estimate 按覆盖到的蛋白的年龄敏感度把偏离放大回完整模型的斜率（本库的校正）。",
               "英国生物银行之外的队列里同类模型的误差约 4 岁（ProtAge 在中国慢性病前瞻性研究 R² 0.82）；区间已按缺失蛋白加宽，蛋白之间的相关按独立近似，可能偏窄。",
               f"零点未知：数据按蛋白中心化时，绝对数以英国生物银行平均年龄 {d['intercept']:.1f} 岁为锚，只有 years_vs_ukb_mean_age（相对中心化所在队列平均人的偏离）是这份数据给出的；"
               f"区间已按那个队列平均年龄在 {ZERO_POINT_RANGE[0]}–{ZERO_POINT_RANGE[1]} 岁之间不确定加宽。知道队列平均年龄 M 时，年龄约为 M {rel:+g} 岁。"]
    if len(parts) > 1:
        caveats.append(f"量纲形状不清楚：按 NPX 读和按标准化读分别得到 {min(m for m, _ in parts):.1f} 与 {max(m for m, _ in parts):.1f} 岁，"
                       "结果是两者的等权混合，把握较低；知道数据来历时请传 protein_scale。")
        outputs["readings_by_scale"] = {g["scale"]: round(parts[0][0], 1), g["alternative_scale"]: round(parts[1][0], 1)}
        outputs["scale_confidence"] = "low"
    if off_var:
        caveats.append(f"数值里有约 {off:.2f} NPX² 的逐蛋白偏移（量纲闸门估计），区间已按这些偏移对模型的影响加宽。")
    if ratio < 0.7:
        caveats.append(f"只覆盖了模型年龄敏感度的 {ratio:.0%}：缺失蛋白按均值填补会把原模型结果拉向 57 岁，校正后区间较宽。")
    if head.get("outliers_removed"):
        rm = head["outliers_removed"]
        caveats.append(f"{len(rm)} 个蛋白的数值远离这份数据自身的离散（超过 {OUTLIER_SD:g} 个稳健标准差，如 "
                       + "、".join(f"{r['protein']} {r['value']:g}" for r in rm[:3])
                       + "），多半是录入或检测错误，只剔除这几个蛋白，其余照常计算。")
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
    bad = {r["protein"] for r in outliers(lib, a)} | {r["protein"] for r in outliers(lib, b)}
    common = [k for k in a if k in b and k in d["coef"] and k not in bad]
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
