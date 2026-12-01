"""Age posterior from any set of blood CpG values (a reference model of this library; not a published clock).

For every kept CpG the parameter file stores how the blood M value (log2 beta/(1-beta)) moves with age: a mean curve
(a linear spline in Horvath's transformed age, so childhood change is on a log scale and adult change is linear), the
residual SD, and the CpG's loadings on 12 shared factors of the residuals (cell mixture, batch and other deviations
that move many CpGs together), all fitted on public whole-blood GEO series (model card in the JSON beside the
parameters). Given any subset of a person's CpGs, each age on a 0-110 grid is scored by the Gaussian factor-model
likelihood of the residuals (Woodbury identity: a shared deviation is counted once, not once per CpG), then divided by
a temperature chosen on whole training series held out in turn (never on test individuals). The posterior gives a
point estimate (posterior median), a 90% interval, the probability of any age band, and, for two samples, P(A is older
than B). An optional prior interval (`prior_age`) may come only from facts about the population the sample was taken
from (for example an adult cohort); never from ranges listed in a question. The main result never includes the prior;
the result with it is an extra field (`with_prior`), a prior that equals or lies inside one of the asked age bands is
not used, and a conflict is judged by how much of the data-only posterior lies outside the prior.

Values may be beta (0-1), percent (0-100) or M values; the scale is judged from the bulk of the numbers (2nd-98th
percentiles, so a stray value does not decide it; more than max(1, 2%) values outside the chosen scale is refused) and,
when the numbers alone cannot tell, from which reading fits the
blood reference; when neither settles it the method abstains. Values outside the chosen scale, NaN and inf drop only
their own CpG. Degenerate input (all values equal or nearly so) and input that fits no age of the blood reference
(median |z| above MISFIT_ABSTAIN at its best age) are refused with the reason.

Standard library only.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import operator
import re
from typing import Any, Dict, List, Optional, Tuple

from . import store
from .library import Library, LKError

META_FILE = "data/reference/dnam_partial_age_blood.json"
GRID = list(range(0, 111))
DEFAULT_BANDS = [(f"{a}-{a + 9}", a, a + 9) for a in range(0, 90, 10)] + [("90+", 90, 110)]
MAX_CPGS = 5000  # above this, the most age-informative CpGs (by the stored score) are used, not the values
# Refuse when the values fit no age of the reference: median |z| at the best age above this. Chosen on the training
# series (random draws of 5-3000 CpGs per person from GSE87571, GSE36054, GSE62924, GSE83334: largest value 2.98);
# the external series was not used to choose it (docs/dnam-partial-age.md).
MISFIT_ABSTAIN = 3.0
MIN_SPREAD_M = 0.05  # M units: values whose robust spread is below this are degenerate (all equal or nearly so)
WIDE_INTERVAL = 50   # years: a 90% interval this wide without a prior says little about age
SCALE_RANGE = {"beta": (0.0, 1.0), "percent": (0.0, 100.0), "m_value": (-15.0, 15.0)}
_CACHE: Dict[str, Any] = {}
_CG = re.compile(r"\bcg\d{8}(?:_[A-Z]{2}\d+)?\b", re.I)  # Illumina ids, matched whatever the case
_NUM = re.compile(r"(?<![A-Za-z0-9_.:\-])[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?%?(?![A-Za-z0-9_:])")
_NOISE = re.compile(r"\bchr(?:[0-9]{1,2}|[XYM])\b[:\s]*\d*|\b(?:chr|position|pos)\s*[:=]?\s*\d+|\b[A-Za-z]+\d+[A-Za-z0-9]*\b"
                    r"|\b[pP]\s*[=<]\s*[\d.eE-]+|\(\s*[pP][^)]*\)")


# ---------------------------------------------------------------- model ---------------------------------------------

def transformed_age(age: float, adult: float = 20.0) -> float:
    """Horvath 2013: log scale below 20, linear above."""
    return math.log(age + 1) - math.log(adult + 1) if age <= adult else (age - adult) / (adult + 1)


def basis(age: float, knots: List[float]) -> List[float]:
    f = transformed_age(age)
    return [1.0, f] + [max(0.0, f - transformed_age(k)) for k in knots]


def load_meta(lib: Library) -> Dict[str, Any]:
    key = f"meta:{lib.root}"
    if key not in _CACHE:
        path = lib.root / META_FILE
        if not path.is_file():
            raise LKError(f"reference {META_FILE} is missing from this library", "library_broken")
        meta = json.loads(path.read_text(encoding="utf-8"))
        meta["_mean_basis"] = [basis(a, meta["knots"]) for a in GRID]
        meta["_extreme_basis"] = [basis(a, meta["knots"]) for a in [0, *meta["knots"], 110]]  # the spline's extremes
        _CACHE[key] = meta
    return _CACHE[key]


def load_params(lib: Library, wanted) -> Dict[str, Tuple[List[float], float, float, List[float], float]]:
    """cpg -> (mean coefficients, residual SD, unique variance, factor loadings, information score), wanted CpGs only."""
    meta = load_meta(lib)
    path = lib.root / meta["parameters"]["file"]
    if not path.is_file():
        raise LKError(f"reference {meta['parameters']['file']} is missing from this library", "library_broken")
    k = len(meta["knots"]) + 2
    f = meta["factors"]
    out = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        next(fh)
        for line in fh:
            cpg, _, rest = line.partition(",")
            if cpg in wanted:
                v = [float(x) for x in rest.split(",")]
                out[cpg] = (v[:k], v[k], v[k + 1], v[k + 2:k + 2 + f], v[k + 2 + f])
    return out


# ---------------------------------------------------------------- input ---------------------------------------------

def _num(tok: str) -> float:
    return float(tok.rstrip("%"))


def parse_values(text: str) -> Dict[str, float]:
    """cg id -> number from free text in any arrangement: 'cg00000029 0.45', 'cg..: 45%', tables with other columns,
    a JSON object, value before the id, or a wide table (a row of ids over a row of values). Structural only."""
    t = text.strip()
    if t.startswith("{"):
        try:
            obj = json.loads(t)
            got = {_base(k): float(v) for k, v in obj.items() if _CG.fullmatch(str(k)) and isinstance(v, (int, float))}
            if got:
                return got
        except (ValueError, AttributeError):
            pass
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):  # wide: ids on one line, the same number of values on the next
        ids = _CG.findall(line)
        if len(ids) >= 3 and len(_NUM.findall(_NOISE.sub(" ", _CG.sub(" ", line)))) == 0:
            vals = _NUM.findall(lines[i + 1])
            if len(vals) >= len(ids):
                vals = vals[len(vals) - len(ids):]
                return {_base(c): _num(v) for c, v in zip(ids, vals)}
    # records: one CpG id each; a piece without an id (an annotation split by ';' between the id and its value, as in
    # "cg.. (chr1:..). In GENE1 ...; GENE2 ... Beta: 0.41.") belongs to the record before it
    records: List[str] = []
    for piece in re.split(r"[\n;|]", text):
        if _CG.search(piece):
            records.append(piece)
        elif records and piece.strip():
            records[-1] += " ; " + piece
    if records and sum(len(_CG.findall(r)) == 1 for r in records) >= 0.8 * len(records):
        out: Dict[str, float] = {}
        for r in records:
            ids = _CG.findall(r)
            if len(ids) != 1:
                continue
            m = _CG.search(r)
            got = _pick(r[m.end():])
            if got is None:
                got = _pick(r[:m.start()], last=True)
            if got is not None:
                out.setdefault(_base(ids[0]), got)
        return out
    marks = list(_CG.finditer(text))
    out = {}
    for j, m in enumerate(marks):
        end = marks[j + 1].start() if j + 1 < len(marks) else len(text)
        got = _pick(text[m.end():end])
        if got is not None:
            out.setdefault(_base(m.group(0)), got)
    return out


_LABELLED = re.compile(r"(?i)\b(?:beta(?:[ _-]?values?)?|m[ _-]?values?|methylation(?:[ _-]?(?:level|value|beta))?|value)\s*[:=：]\s*"
                       r"([-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?%?)(?![A-Za-z0-9_])")


def _pick(seg: str, last: bool = False) -> Optional[float]:
    """The measurement in a piece of text next to a CpG id: a number with a decimal point (or %, or exponent) is
    preferred over bare integers such as chromosome numbers or positions."""
    lab = _LABELLED.findall(seg)  # a value named as one with ':' or '=' ("Beta: 0.41", "M value = -1.2") wins
    if lab:
        return _num(lab[-1] if last else lab[0])
    nums = _NUM.findall(_NOISE.sub(" ", seg))
    if not nums:
        return None
    decimal = [x for x in nums if re.search(r"[.eE%]", x)]
    pool = decimal or [x for x in nums if abs(float(x.rstrip("%"))) <= 100] or nums
    return _num(pool[-1] if last else pool[0])


def _base(cpg: str) -> str:
    return "cg" + str(cpg).split("_")[0][2:]  # EPIC v2 ids carry a suffix (cg00000029_TC21); 'CG' read as 'cg'


def looks_like_methylation(text: str) -> bool:
    return len(_CG.findall(text[:400000])) >= 5


# ---------------------------------------------------------------- scale gate ----------------------------------------

def _to_m(beta: float) -> float:
    b = min(max(beta, 0.001), 0.999)
    return math.log2(b / (1 - b))


def _quantile_of(vals: List[float], q: float) -> float:
    v = sorted(vals)
    return v[min(len(v) - 1, max(0, int(round(q * (len(v) - 1)))))]


def _bulk_range(vals: List[float]) -> Tuple[float, float]:
    """The range of the bulk of the values: 2nd-98th percentile with 10 or more values, else min-max."""
    if len(vals) >= 10:
        return _quantile_of(vals, 0.02), _quantile_of(vals, 0.98)
    return min(vals), max(vals)


def _convert(values: Dict[str, float], scale: str) -> Dict[str, float]:
    """M values for a scale; values outside the scale's range are left out (their CpG only)."""
    lo, hi = SCALE_RANGE[scale]
    keep = {k: v for k, v in values.items() if lo <= v <= hi}
    if scale == "beta":
        return {k: _to_m(v) for k, v in keep.items()}
    if scale == "percent":
        return {k: _to_m(v / 100) for k, v in keep.items()}
    return {k: max(-10.0, min(10.0, v)) for k, v in keep.items()}


def _readings(values: Dict[str, float]) -> Dict[str, Dict[str, float]]:
    """The readings the bulk of the numbers allow. All in 0-1: beta or M (decided by the fit to the reference);
    negatives: M; above 15: percent; between 1 and 15 with no negatives: percent or M."""
    lo, hi = _bulk_range(list(values.values()))
    if lo < 0:
        return {"m_value": _convert(values, "m_value")} if lo >= -15 and hi <= 15 else {}
    if hi <= 1:
        return {"beta": _convert(values, "beta"), "m_value": _convert(values, "m_value")}
    if hi <= 15:
        return {"percent": _convert(values, "percent"), "m_value": _convert(values, "m_value")}
    return {"percent": _convert(values, "percent")} if hi <= 100 else {}


def judge_scale(values: Dict[str, float], params, stated: Optional[str] = None) -> Tuple[Optional[str], Dict[str, float], str]:
    """(scale, M values, reason). A scale written with the data (a % sign) or stated by the caller is used as given;
    otherwise rules on the bulk of the numbers first, the blood reference breaks ties, abstain when it cannot."""
    vals = list(values.values())
    lo, hi = _bulk_range(vals)
    if stated in SCALE_RANGE:
        why = {"percent": "数值带百分号（或宿主指定为百分比），按百分比读", "beta": "宿主指定按 beta 值读",
               "m_value": "宿主指定按 M 值读"}[stated]
        return stated, _convert(values, stated), why
    readings = _readings(values)
    if not readings:
        return None, {}, f"大部分数值的范围 {lo:g} 到 {hi:g} 既不是 beta（0–1）、百分比（0–100），也不是 M 值（约 −15 到 15）"
    if len(readings) == 1:
        name = next(iter(readings))
        why = {"percent": "大部分数值大于 15 且在 0–100 之间，按百分比读", "m_value": "有负值，按 M 值（log2 比值）读"}[name]
        return name, readings[name], why
    # ambiguous by range (0-1: beta or M; 1-15: percent or M): which reading sits closer to the blood reference
    fit = {name: _misfit(m, params) for name, m in readings.items()}
    ranked = sorted(fit.items(), key=lambda kv: kv[1])
    best, second = ranked[0], ranked[1]
    if best[1] < 0.6 * second[1]:
        return best[0], readings[best[0]], (f"数值范围本身判断不了是 {'/'.join(readings)}；按哪种读法更贴合血液参考判断为 {best[0]}"
                                            f"（中位偏离 {best[1]:.2f} 对 {second[1]:.2f}）")
    return None, {}, f"数值范围判断不了是 {'、'.join(readings)}，与参考的贴合程度也相近（{best[1]:.2f} 对 {second[1]:.2f}），不作估计；请注明数值类型"


def _misfit(m: Dict[str, float], params) -> float:
    """median |z| at the single best age, over the CpGs in the reference."""
    keys = [k for k in m if k in params][:3000]
    if not keys:
        return float("inf")
    best = float("inf")
    for age in range(0, 111, 5):
        b = basis(age, _CACHE_KNOTS[0])
        zs = sorted(abs(m[k] - _dot(params[k][0], b)) / params[k][1] for k in keys)
        best = min(best, zs[len(zs) // 2])
    return best


_CACHE_KNOTS: List[List[float]] = [[]]


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


# ---------------------------------------------------------------- prior and posterior -------------------------------

def parse_prior(value: Any) -> Optional[Tuple[float, float]]:
    """'20-45', '60+', '<18', [lo, hi] -> (lo, hi)."""
    if value in (None, "", []):
        return None
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            lo, hi = float(value[0]), float(value[1])
        except (TypeError, ValueError):
            raise LKError(f"prior age {value!r}: give two numbers [low, high]", "bad_input", 3) from None
    elif not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise LKError(f"prior age {value!r}: use an interval such as 18-110", "bad_input", 3)
    else:
        p = str(value).strip().replace("–", "-").replace("~", "-").replace(" to ", "-")
        if re.fullmatch(r"\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?", p):
            lo, hi = (float(x) for x in p.split("-"))
        elif re.fullmatch(r"\d+(?:\.\d+)?\s*\+", p):
            lo, hi = float(p.rstrip("+ ")), 110.0
        elif re.fullmatch(r"<\s*\d+(?:\.\d+)?", p):
            lo, hi = 0.0, float(p.lstrip("< "))
        else:
            raise LKError(f"prior age {value!r}: use an interval such as 18-110", "bad_input", 3)
    if not (math.isfinite(lo) and math.isfinite(hi)) or not 0 <= lo <= hi <= 110:
        raise LKError(f"prior age {value!r} must lie within 0-110 years (low <= high)", "bad_input", 3)
    return lo, hi


def log_prior(prior: Optional[Tuple[float, float]], soft: float) -> List[float]:
    """Flat over 0-110, or flat inside the host's interval with Gaussian shoulders (sd `soft` years) outside it,
    so a wrong prior is outweighed by strong data instead of forcing the answer."""
    if prior is None:
        return [0.0] * len(GRID)
    lo, hi = prior
    return [0.0 if lo <= a <= hi else -0.5 * ((lo - a if a < lo else a - hi) / soft) ** 2 for a in GRID]


def temperature(meta: Dict[str, Any], n: int) -> float:
    table = meta["temperature"]["table"]  # [[n_cpgs, T], ...] ascending
    if n <= table[0][0]:
        return table[0][1]
    if n >= table[-1][0]:
        return table[-1][1]
    for (n0, t0), (n1, t1) in zip(table, table[1:]):
        if n0 <= n <= n1:
            w = (math.log(n) - math.log(n0)) / (math.log(n1) - math.log(n0))
            return math.exp((1 - w) * math.log(t0) + w * math.log(t1))
    return table[-1][1]


def _solve_inverse(a: List[List[float]]) -> List[List[float]]:
    """Inverse of a small symmetric positive definite matrix (Gauss-Jordan)."""
    n = len(a)
    m = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        d = m[c][c]
        m[c] = [x / d for x in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [row[n:] for row in m]


def log_likelihood(meta: Dict[str, Any], m: Dict[str, float], params) -> List[float]:
    """Gaussian factor model: z_c(a) = (x_c - mu_c(a)) / sd_c, z ~ N(0, L L' + Psi).
    log L(a) = -0.5 [z' Psi^-1 z - u' (I + L' Psi^-1 L)^-1 u], u = L' Psi^-1 z. mu_c(a) = b_c . phi(a) is linear in the
    basis phi, so every sum over CpGs is taken once and each age costs only small matrix products."""
    knots_basis = meta["_extreme_basis"]
    clip = meta["clip_sd"]
    J = len(meta["knots"]) + 2
    K = meta["factors"]
    c0 = 0.0
    v = [0.0] * J
    mdd = [[0.0] * J for _ in range(J)]
    w = [0.0] * K
    wd = [[0.0] * J for _ in range(K)]
    mf = [[1.0 if i == j else 0.0 for j in range(K)] for i in range(K)]
    mul = operator.mul
    for key, x in m.items():
        b, sd, psi, lam, _info = params[key]
        ext = [sum(map(mul, b, e)) for e in knots_basis]
        x = min(max(x, min(ext) - clip * sd), max(ext) + clip * sd)
        pi = 1.0 / psi
        y = x / sd
        d = [bj / sd for bj in b]
        pd_ = [pi * dj for dj in d]
        c0 += pi * y * y
        for j in range(J):
            v[j] += pd_[j] * y
            row = mdd[j]
            pj = pd_[j]
            for l in range(j, J):
                row[l] += pj * d[l]
        for k in range(K):
            pl = pi * lam[k]
            w[k] += pl * y
            row = wd[k]
            for j in range(J):
                row[j] += pl * d[j]
            rowf = mf[k]
            for l in range(k, K):
                rowf[l] += pl * lam[l]
    for j in range(J):
        for l in range(j):
            mdd[j][l] = mdd[l][j]
    for k in range(K):
        for l in range(k):
            mf[k][l] = mf[l][k]
    inv = _solve_inverse(mf)
    ll = []
    for phi in meta["_mean_basis"]:
        q = c0 - 2 * sum(map(mul, v, phi)) + sum(phi[j] * sum(map(mul, mdd[j], phi)) for j in range(J))
        u = [wk - sum(map(mul, row, phi)) for wk, row in zip(w, wd)]
        q -= sum(u[k] * sum(map(mul, inv[k], u)) for k in range(K))
        ll.append(-0.5 * q)
    return ll


def _normalise(logp: List[float]) -> List[float]:
    top = max(logp)
    p = [math.exp(v - top) for v in logp]
    s = sum(p)
    return [v / s for v in p]


def _quantile(p: List[float], q: float) -> int:
    acc = 0.0
    for a, v in zip(GRID, p):
        acc += v
        if acc >= q:
            return a
    return GRID[-1]


def summarise(p: List[float], bands=None) -> Dict[str, Any]:
    """Point estimate, 90% interval and band probabilities. most_likely_band is the band with the highest probability;
    densest_band_per_year divides by the band's width (an open band such as 90+ counts up to 110 years); a note says
    when the bands leave part of 0-110 uncovered."""
    from .reference import band_of, parse_bands
    custom = parse_bands(bands) or DEFAULT_BANDS
    band_p = {lab: 0.0 for lab, _lo, _hi in custom}
    outside = 0.0
    for a, v in zip(GRID, p):
        lab = band_of(a, custom)
        if lab:
            band_p[lab] += v
        else:
            outside += v
    band_p = {k: round(v, 3) for k, v in band_p.items()}
    width = {lab: min(hi, GRID[-1]) - lo + 1 for lab, lo, hi in custom}
    density = {lab: band_p[lab] / max(1, width[lab]) for lab in band_p}
    out = {"age_estimate": _quantile(p, 0.5), "posterior_mean": round(sum(a * v for a, v in zip(GRID, p)), 1),
           "interval_90": [_quantile(p, 0.05), _quantile(p, 0.95)], "most_likely_age": GRID[p.index(max(p))],
           "band_probability": band_p, "most_likely_band": max(band_p, key=band_p.get),
           "densest_band_per_year": max(density, key=density.get)}
    open_bands = {lab: f"{lo}-{GRID[-1]} ({width[lab]} years)" for lab, lo, hi in custom if hi >= GRID[-1]}
    if open_bands:
        out["open_band_widths"] = open_bands
    if outside > 0.005:
        out["bands_uncovered_probability"] = round(outside, 3)
        out["bands_note_zh"] = f"给定的年龄段没有覆盖 0–110 岁的全部，约 {outside:.0%} 的概率落在这些年龄段之外。"
    return out


def p_older(pa: List[float], pb: List[float]) -> float:
    """P(age A > age B) for independent posteriors on the grid; ties count half."""
    cum, below = 0.0, []
    for v in pb:
        below.append(cum)
        cum += v
    return sum(va * (below[i] + 0.5 * pb[i]) for i, va in enumerate(pa))


# ---------------------------------------------------------------- the method ----------------------------------------

EXTREME_LOW, EXTREME_HIGH = 0.2, 0.8  # beta: a profile with no value between these is a list of the sample's end sites
MIN_FORM_CPGS = 20


def extremes_only(values: Dict[str, float]) -> bool:
    """Whether the profile holds only sites at the two ends of the beta scale (no value between 0.2 and 0.8, at least
    20 sites): a list of a sample's most and least methylated sites, not a random or age-chosen set. Read on beta or
    percent; M values and unknown ranges are not judged."""
    vals = [v for v in values.values() if isinstance(v, (int, float)) and math.isfinite(v)]
    if len(vals) < MIN_FORM_CPGS:
        return False
    lo, hi = _bulk_range(vals)
    if lo < 0 or hi > 100:
        return False
    scale = 100.0 if hi > 1 else 1.0
    return not any(EXTREME_LOW * scale < v < EXTREME_HIGH * scale for v in vals)


def end_sites_check(meta: Dict[str, Any]) -> Optional[str]:
    """The check of the end-sites form on complete arrays (tools/reference/check_dnam_end_sites.py): one sentence with
    the best within-series result per series, or None when the card has no such check."""
    chk = (meta.get("model_card") or {}).get("end_sites_check") or {}
    parts = []
    for g, s in (chk.get("series") or {}).items():
        rs = [s[u][k] for u in ("whole_450k_array", "27k_probes_only") if isinstance(s.get(u), dict)
              for k in ("listed_sites", "listed_sites_values_and_levels") if isinstance(s[u].get(k), dict)]
        if not rs:
            continue
        best = min(rs, key=lambda r: r["mae"] - r["median_guess_mae"])
        parts.append(f"{g}（{s.get('people')} 人，{s['age_range'][0]:.0f}–{s['age_range'][1]:.0f} 岁）平均误差 {best['mae']} 岁，"
                     f"猜中位年龄 {best['median_guess_mae']} 岁")
    if not parts:
        return None
    verdict = ("未达到事先定的“比猜中位数好 2 岁”的门槛，所以不出数" if chk.get("passes") is False else "达到事先定的门槛")
    return ("在完整芯片的公开全血系列上按同样形态检验（每人最低、最高各 100 个位点，全 450K 芯片和只含 27K 芯片位点两种；"
            "用“哪些位点上榜、数值、两端水平”拟合，在同一系列内交叉验证，这是最有利的情形）：最好的结果为 "
            + "；".join(parts) + f"，{verdict}。这种形态几乎没有年龄信息：两端的位点大多是终生不变的全甲基化或无甲基化位点，"
            "两端数值离 0 或 1 有多近主要取决于芯片和数据处理，不是年龄")


def external_check(meta: Dict[str, Any], n_used: Optional[int] = None, extremes: bool = False) -> Optional[str]:
    """The external check of single-sample estimates for the closest input form: the end-sites form, or random draws
    whose median number of CpGs used is closest to n_used. One sentence with the numbers, or None."""
    ext = (meta.get("model_card") or {}).get("external_validation") or {}
    single = ext.get("single") or {}
    if extremes:
        es = end_sites_check(meta)
        if es:
            return es
        e = single.get("extreme_100_high_100_low")
        if not e:
            return None
        return (f"外部检验（{ext.get('series')}）里这种输入形态（每人只给甲基化最高、最低的各 100 个位点）平均误差 {e['mae']} 岁，"
                f"一律猜训练中位年龄为 {e['baseline_mae']} 岁，年龄段准确率 {e['decade_accuracy']}（基线 {e['baseline_decade_accuracy']}）："
                "这种形态对年龄几乎没有信息（两端的位点大多是终生不变的全甲基化或无甲基化位点）")
    rand = [(k, v) for k, v in single.items() if k.startswith("random_") and isinstance(v, dict) and v.get("median_cpgs_matched")]
    if not rand or n_used is None:
        return None
    k, e = min(rand, key=lambda kv: abs(math.log(max(kv[1]["median_cpgs_matched"], 1)) - math.log(max(n_used, 1))))
    return (f"外部检验（{ext.get('series')}，随机位点）里用到约 {e['median_cpgs_matched']} 个位点时平均误差 {e['mae']} 岁"
            f"（一律猜训练中位年龄为 {e['baseline_mae']} 岁），90% 区间覆盖 {e['coverage_90']}")


def _head(lib: Library, meta: Dict[str, Any]) -> Dict[str, Any]:
    card = meta["model_card"]
    ext = card.get("external_validation") or {}
    short = {"tier": "library_reference",
             "training_series": "; ".join(f"{g} (n={v['n']}, {v['age_min']:g}-{v['age_max']:.0f} y)" if isinstance(v, dict) else str(g)
                                          for g, v in (card.get("training_series") or {}).items()),
             "exclusion": card.get("exclusion"),  # the card is written in neutral words by the fit script
             "external_validation": {"series": ext.get("series"), "summary": ext.get("summary")},
             "details": META_FILE + " (model_card) and docs/dnam-partial-age.md"}
    return {"method": "dnam-partial-age-blood", "tier": "library_reference",
            "label_zh": "本库的参考模型：任意一组血液 CpG 的年龄后验（公开全血数据拟合，不是已发表时钟）",
            "model_card": short, **lib.stamp()}


def _clean(values: Dict[str, Any]) -> Tuple[Dict[str, float], int]:
    """Finite numbers only; NaN, inf and non-numbers drop their own CpG (the count is reported)."""
    out, dropped = {}, 0
    for k, v in values.items():
        try:
            x = float(v)
        except (TypeError, ValueError):
            dropped += 1
            continue
        if isinstance(v, bool) or not math.isfinite(x):
            dropped += 1
            continue
        out[k] = x
    return out, dropped


def _spread(xs: List[float]) -> float:
    """Robust spread: median absolute deviation from the median."""
    med = _quantile_of(xs, 0.5)
    return _quantile_of([abs(x - med) for x in xs], 0.5)


def posterior(lib: Library, values: Dict[str, float], prior: Any = None, scale: Optional[str] = None) -> Dict[str, Any]:
    """The working core: returns status, the posterior list (with and without the prior) and what was read."""
    meta = load_meta(lib)
    _CACHE_KNOTS[0] = meta["knots"]
    pr = parse_prior(prior)  # a malformed prior is the caller's error whatever the data
    values, dropped = _clean(values)
    info: Dict[str, Any] = {"cpgs_read": len(values) + dropped}
    if dropped:
        info["cpgs_dropped_not_finite"] = dropped
    if not values and dropped:
        return {"status": "input_problem", "input": info,
                "message_zh": f"读到 {dropped} 个位点，但数值都不是有限数（NaN、inf 或非数字），没有可用的数值，不作估计。"}
    if not values:
        return {"status": "input_problem", "input": info, "message_zh": "没有读到“cg 编号 + 数值”的甲基化数据。"}
    params = load_params(lib, set(values))
    info["cpgs_matched"] = len(params)
    ends = extremes_only(values) and scale in (None, "beta", "percent")
    if ends:
        info["input_form"] = "extremes_only"
    form = ("；输入只有两端的位点（没有一个数值在 0.2–0.8 之间，像是这份样本甲基化最高、最低的位点名单），"
            + external_check(meta, extremes=True) if ends and external_check(meta, extremes=True) else "")
    if len(params) < meta["min_cpgs"]:
        return {"status": "input_problem", "input": info,
                "message_zh": f"读到 {len(values)} 个位点，参考模型里有的只有 {len(params)} 个，至少要 {meta['min_cpgs']} 个{form}。"}
    matched = {k: v for k, v in values.items() if k in params}
    scale_, m, why = judge_scale(matched, params, scale)
    info["scale"] = {"judged": scale_, "reason_zh": why}
    if scale_ is None:
        return {"status": "abstained", "input": info, "message_zh": f"量纲不明，不作估计：{why}。"}
    out_of_range = len(matched) - len(m)
    if out_of_range:
        info["cpgs_dropped_out_of_scale"] = out_of_range
    if out_of_range > max(1, int(0.02 * len(matched))):  # more than a stray value: the whole profile is off its scale
        return {"status": "abstained", "input": info, "reason": "out_of_scale",
                "message_zh": f"按 {scale_} 读时有 {out_of_range} 个数值超出范围（不止个别异常值）：数据可能整体乘过系数、加过常数或混用了量纲，不作估计。"}
    if len(m) < meta["min_cpgs"]:
        return {"status": "abstained", "input": info,
                "message_zh": f"按 {scale_} 读时只有 {len(m)} 个数值在合理范围内，至少要 {meta['min_cpgs']} 个，不作估计。"}
    if _spread(list(m.values())) < MIN_SPREAD_M:
        if ends:  # real values, but the sites the reference knows all sit at one end (and were rounded there)
            return {"status": "abstained", "input": info, "reason": "extremes_only",
                    "message_zh": f"参考模型里有的 {len(m)} 个位点数值几乎相同（都在 beta 两端、按两位小数记录），没有可用的年龄差别，不作估计{form}。"}
        return {"status": "abstained", "input": info, "reason": "degenerate_input",
                "message_zh": "各位点的数值几乎相同（例如全为 0、全为 0.5 或同一个数）：不像一份实测的甲基化数据，不作估计。"}
    if len(m) > MAX_CPGS:
        keep = sorted(m, key=lambda k: -params[k][4])[:MAX_CPGS]
        m = {k: m[k] for k in keep}
        info["cpgs_capped_to"] = MAX_CPGS
    misfit = _misfit(m, params)
    info["misfit_median_abs_z"] = round(misfit, 2)
    if misfit > MISFIT_ABSTAIN:
        return {"status": "abstained", "input": info, "reason": "misfit",
                "message_zh": f"数值与血液参考在任何年龄都对不上（最贴合年龄处的中位 |z| 为 {misfit:.2f}，超过 {MISFIT_ABSTAIN}）："
                              "可能不是全血、量纲有误（例如整体乘过系数）或经过了别的标准化，不作估计" + (form or "") + "。"}
    n = len(m)
    t = temperature(meta, n)
    ll = log_likelihood(meta, m, params)
    lp = log_prior(pr, meta["prior_soft_years"])
    p = _normalise([a + b / t for a, b in zip(lp, ll)])
    p_free = _normalise([b / t for b in ll]) if pr else p
    prior_p = _normalise(lp)
    info.update({"cpgs_used": n, "temperature": round(t, 2), "information_score": round(sum(params[k][4] for k in m), 3)})
    return {"status": "ok", "p": p, "p_without_prior": p_free, "prior_p": prior_p, "prior": pr, "input": info,
            "misfit": round(misfit, 2)}


# A prior the data contradict: the posterior without the prior puts at least this much probability outside the prior
PRIOR_CONFLICT_P = 0.9
NARROW_PRIOR_YEARS = 5  # a prior narrower than this mostly decides the answer by itself; said so in the output


def prior_decision(prior: Any, bands: Any) -> Tuple[Optional[Tuple[float, float]], Optional[str]]:
    """(prior to use or None, why it was not used). The prior may come only from facts about the population; one that
    equals or lies inside one of the age bands asked about is most likely the answer under consideration, not a fact,
    so it is not used (the result says so). A single age (0-0, 110+) is refused: it is a guess, not an interval."""
    pr = parse_prior(prior)
    if pr is None:
        return None, None
    lo, hi = pr
    if hi - lo < 1:
        raise LKError(f"prior age {prior!r} is a single age ({lo:g}), not an interval from a fact about the population; "
                      "give a range such as 18-110 for an adult cohort, or leave it out", "bad_input", 3)
    if bands not in (None, "", []):
        from .reference import parse_bands
        for lab, blo, bhi in parse_bands(bands) or []:
            bhi = min(float(bhi), 110.0)
            if blo <= lo and hi <= bhi:
                return None, (f"先验 {lo:g}–{hi:g} 岁与所问的年龄段 {lab} 重合或落在其内：这更像是待选的答案而不是人群事实，"
                              "没有采用；主结果不含先验。若它确实来自样本所属人群的事实，请不要同时把它列为待选年龄段。")
    return pr, None


def estimate(lib: Library, values: Dict[str, float], prior: Any = None, bands: Any = None,
             scale: Optional[str] = None) -> Dict[str, Any]:
    """The age posterior of one sample. `outputs` never includes a prior; a prior that was used (only from facts about
    the population, see prior_decision) gives the extra result `outputs.with_prior`, with how much of the data-only
    posterior lies outside it (`p_outside_prior`) and whether the two conflict."""
    meta = load_meta(lib)
    head = _head(lib, meta)
    pr, not_used = prior_decision(prior, bands)
    got = posterior(lib, values, pr, scale)
    if got["status"] != "ok":
        return {**head, "status": got["status"], "input": got["input"], "message_zh": got["message_zh"],
                **({"reason": got["reason"]} if got.get("reason") else {})}
    free_p = got["p_without_prior"]
    s = summarise(free_p, bands)
    flat = summarise(_normalise(log_prior(None, meta["prior_soft_years"])), bands)
    width, flat_width = s["interval_90"][1] - s["interval_90"][0], flat["interval_90"][1] - flat["interval_90"][0]
    uninformative = width >= meta["uninformative_ratio"] * flat_width
    n_used = got["input"]["cpgs_used"]
    ev = meta.get("evidence") or {}
    min_n, min_info = ev.get("min_cpgs_for_estimate"), ev.get("min_info_for_estimate")
    info_used = got["input"]["information_score"]
    corroborating = min_n is None or n_used < min_n or (min_info is not None and info_used < min_info)
    caveats = []
    prior_out: Dict[str, Any] = {}
    if uninformative:
        caveats.append("这些位点给出的 90% 区间几乎和 0–110 岁一样宽，年龄信息不足（uninformative）。")
    if got["misfit"] > meta["misfit_warn"]:
        caveats.append(f"数值与血液参考整体偏离较大（中位 |z| {got['misfit']}）：可能不是全血、标准化方式不同或量纲有误，结果把握低。")
    if got["input"].get("cpgs_dropped_out_of_scale"):
        caveats.append(f"有 {got['input']['cpgs_dropped_out_of_scale']} 个数值超出所判量纲的范围（个别异常值），只去掉了这些位点。")
    if got["input"].get("cpgs_dropped_not_finite"):
        caveats.append(f"有 {got['input']['cpgs_dropped_not_finite']} 个数值不是有限数（NaN、inf 或非数字），只去掉了这些位点。")
    if corroborating:
        why = []
        if min_n is not None and n_used < min_n:
            why.append(f"用到的位点（{n_used} 个）少于 {min_n} 个")
        if min_info is not None and info_used < min_info:
            why.append(f"这些位点的年龄信息量合计（{info_used:g}）低于 {min_info:g}")
        ext_n = None if got["input"].get("input_form") == "extremes_only" else external_check(meta, n_used)
        caveats.append(("、".join(why) or "没有可用的证据阈值") + "：在训练系列轮流留出的检验里，这种情况下误差没有在每个系列都比“一律猜该系列自身的"
                       "年龄中位数”好 2 岁以上，按事先定的规则标为旁证（corroborating_only）"
                       + (f"；{ext_n}，可据此给它权重" if ext_n else "") + "。")
    if got["input"].get("input_form") == "extremes_only" and external_check(meta, extremes=True):
        caveats.append("输入只有两端的位点（像是这份样本甲基化最高、最低的位点名单）：" + external_check(meta, extremes=True) + "。")
    if width >= WIDE_INTERVAL:
        caveats.append(f"90% 区间宽达 {width} 岁：这些位点对年龄的信息有限，点估计只能粗看。")
    if not_used:
        prior_out = {"requested": list(parse_prior(prior)), "used": False, "reason_zh": not_used}
        caveats.append(not_used)
    elif pr:
        lo, hi = pr
        withp = summarise(got["p"], bands)
        outside = sum(v for a, v in zip(GRID, free_p) if not lo <= a <= hi)
        conflict = outside >= PRIOR_CONFLICT_P
        prior_out = {"requested": [lo, hi], "used": True, "p_outside_prior": round(outside, 3), "conflict": conflict,
                     "age_estimate": withp["age_estimate"], "interval_90": withp["interval_90"],
                     "band_probability": withp["band_probability"], "most_likely_band": withp["most_likely_band"]}
        if conflict:
            caveats.append(f"先验 {lo:g}–{hi:g} 岁与数据冲突：不加先验时有 {outside:.0%} 的概率落在先验之外（主结果不含先验）。"
                           "请核对先验是否真来自样本所属人群的事实。")
        if hi - lo < NARROW_PRIOR_YEARS:
            caveats.append(f"先验只有 {hi - lo:g} 岁宽，含先验的结果基本由先验决定，只作参考；主结果不含先验。")
        caveats.append("先验只能来自样本所属人群的事实（例如成人队列），不能来自提问里列出的年龄范围；主结果不含先验，含先验的结果见 with_prior。")
    if s.get("bands_note_zh"):
        caveats.append(s["bands_note_zh"])
    caveats += ["这是“这些位点像多少岁的血”，不是生物年龄；和实际年龄的差没有验证过与健康结局的关系。",
                f"外部验证（{meta['model_card']['external_validation']['series']}，成人全血）见模型卡；结果的误差随位点数和位点年龄相关性变化很大。"]
    return {**head, "status": "ok", "evidence_level": "corroborating_only" if corroborating else "estimate",
            "outputs": {**s, "cpgs_used": n_used, "information_score": info_used, "informative": not uninformative,
                        **({"uninformative": True} if uninformative else {}),
                        "prior": prior_out or None, "with_prior": ({k: prior_out[k] for k in ("age_estimate", "interval_90",
                        "band_probability", "most_likely_band", "p_outside_prior", "conflict")} if prior_out.get("used") else None)},
            "input": got["input"], "caveats_zh": caveats,
            "summary_zh": "；".join(caveats[:-2]) if len(caveats) > 2 else ""}


def compare_pair(lib: Library, a: Dict[str, float], b: Dict[str, float], vote_share: Optional[float],
                 prior_a: Any = None, prior_b: Any = None, scales: Optional[List[Optional[str]]] = None,
                 posteriors: Optional[List[Any]] = None) -> Optional[Dict[str, Any]]:
    """P(A older) from the two posteriors and, when the direction vote ran, the fused probability. `posteriors` are
    the two posterior() results already computed by the gate (no prior), reused instead of computed again."""
    meta = load_meta(lib)
    scales = scales or [None, None]
    pre = posteriors if posteriors and prior_a is None and prior_b is None else [None, None]
    ga = pre[0] or posterior(lib, a, prior_a, scales[0])
    gb = pre[1] or posterior(lib, b, prior_b, scales[1])
    if ga["status"] != "ok" or gb["status"] != "ok":  # each sample is read on its own scale; both must be readable
        why = ga.get("message_zh") or gb.get("message_zh")
        return {"status": "not_computed", "message_zh": why}
    p = p_older(ga["p"], gb["p"])
    out = {"status": "ok", "p_A_older_posterior": round(p, 3),
           "A": summarise(ga["p"]), "B": summarise(gb["p"]),
           "cpgs_used": [ga["input"]["cpgs_used"], gb["input"]["cpgs_used"]],
           "scales": [ga["input"]["scale"]["judged"], gb["input"]["scale"]["judged"]]}
    fusion = meta.get("fusion") or {}
    if vote_share is not None and fusion.get("use"):
        lg = lambda x: math.log(min(max(x, 1e-4), 1 - 1e-4) / (1 - min(max(x, 1e-4), 1 - 1e-4)))  # noqa: E731
        z = fusion["w_vote"] * lg(vote_share) + fusion["w_posterior"] * lg(p)
        out["p_A_older_fused"] = round(1 / (1 + math.exp(-z)), 3)
    return out


def gate(lib: Library, values: Dict[str, Any], stated: Optional[str] = None) -> Dict[str, Any]:
    """The checks a sample must pass before it takes part in a two-sample vote: the same as a single sample's
    posterior (scale, values off their scale, degenerate values, misfit to blood). status:
      ok             passed; "m" holds the values on the M scale (every CpG, not capped), "posterior" the posterior
      scale_unknown  too few CpGs in the age model to judge, or the scale cannot be told; not degenerate under any
                     reading ("readings" lists the readings the range allows)
      failed         degenerate, off its scale, misfit, or nothing readable; "message_zh" says why"""
    meta = load_meta(lib)
    _CACHE_KNOTS[0] = meta["knots"]
    clean, _dropped = _clean(values)
    if not clean:
        return {"status": "failed", "scale": None, "scale_reason_zh": "没有数值", "message_zh": "没有可用的数值。"}
    got = posterior(lib, clean, None, stated)
    sc = (got.get("input") or {}).get("scale") or {}
    if got["status"] == "ok":
        params = load_params(lib, set(clean))
        scale_, m, why = judge_scale(clean, params, stated)
        if scale_ is None:  # the posterior judged it on the matched CpGs; use the same reading for every CpG
            scale_ = sc.get("judged")
            m = _convert(clean, scale_)
        return {"status": "ok", "scale": sc.get("judged"), "scale_reason_zh": sc.get("reason_zh") or why, "m": m,
                "posterior": got}
    few = got["status"] == "input_problem" and (got.get("input") or {}).get("cpgs_matched", 0) < meta["min_cpgs"]
    unknown_scale = got["status"] == "abstained" and "judged" in sc and sc.get("judged") is None
    if few or unknown_scale:
        # the model cannot judge: the range alone may still fix the scale; degenerate values fail under any reading
        readings = _readings(clean) if stated not in SCALE_RANGE else {stated: _convert(clean, stated)}
        if not readings:
            return {"status": "failed", "scale": None, "scale_reason_zh": sc.get("reason_zh") or "数值范围不像任何一种量纲",
                    "message_zh": "数值范围不像 beta（0–1）、百分比（0–100）或 M 值（约 −15 到 15）。"}
        # degenerate only when every reading the range allows is degenerate: a set of betas read as M values can look
        # flat while the beta reading is a normal profile; such readings are dropped from the candidates instead
        alive = {k: r for k, r in readings.items() if r and _spread(list(r.values())) >= MIN_SPREAD_M}
        if not alive:
            return {"status": "failed", "scale": None, "scale_reason_zh": "数值几乎相同",
                    "message_zh": "各位点的数值几乎相同（例如全为 0.5）：不像一份实测的甲基化数据。"}
        readings = alive
        if len(readings) == 1:
            name = next(iter(readings))
            return {"status": "ok", "scale": name, "scale_reason_zh": f"按数值范围读作 {name}", "m": readings[name]}
        return {"status": "scale_unknown", "scale": None, "readings": sorted(readings),
                "scale_reason_zh": sc.get("reason_zh") or f"参考模型里的位点太少，数值范围判断不了是 {'、'.join(sorted(readings))}"}
    return {"status": "failed", "scale": sc.get("judged"), "scale_reason_zh": sc.get("reason_zh") or "",
            "message_zh": got.get("message_zh") or "没有通过检查。"}


def to_m_values(lib: Library, values: Dict[str, Any], stated: Optional[str] = None) -> Tuple[Optional[str], Dict[str, float], str]:
    """One sample's values on the M scale, judged on its own (beta, percent or M): (scale, cpg -> M, reason). Values
    outside the scale and non-finite values drop their CpG; (None, {}, reason) when the scale cannot be told."""
    meta = load_meta(lib)
    _CACHE_KNOTS[0] = meta["knots"]
    clean, _ = _clean(values)
    if not clean:
        return None, {}, "没有数值"
    params = load_params(lib, set(clean))
    return judge_scale(clean, params, stated)


def percent_marked(text: Any) -> bool:
    """True when most CpG values in the text carry a % sign: the values are percentages whatever their range."""
    if not isinstance(text, str):
        return False
    lines = [ln for ln in re.split(r"[\n;|]", text) if _CG.search(ln)]
    if not lines:
        return False
    marked = sum(1 for ln in lines if re.search(r"\d\s*%", ln))
    return marked >= 0.8 * len(lines)


def _stated_scale(payload: Dict[str, Any], text: Any) -> Optional[str]:
    v = payload.get("value_scale")
    if v not in (None, ""):
        key = {"beta": "beta", "percent": "percent", "pct": "percent", "%": "percent", "m": "m_value", "m_value": "m_value",
               "mvalue": "m_value"}.get(str(v).strip().casefold())
        if key is None:
            raise LKError(f"value_scale {v!r} for methylation: use beta, percent or m_value", "bad_input", 3)
        return key
    return "percent" if percent_marked(text) else None


def estimate_from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    text = store.resolve(payload)
    if payload.get("file") and text is None:
        try:
            with open(str(payload["file"]), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            raise LKError(f"cannot read {payload['file']}: {exc}", "bad_input", 3) from exc
    parse_prior(payload.get("prior_age"))  # a malformed prior is refused before anything else
    if payload.get("values") is not None:
        if not isinstance(payload["values"], dict):
            raise LKError("values must be an object {cg id: number}", "bad_input", 3)
        values = {}
        for k, v in payload["values"].items():
            if not _CG.fullmatch(str(k)):
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise LKError(f"values[{k!r}] = {v!r} is not a number", "bad_input", 3) from None
            values[_base(k)] = float(v)
        return estimate(lib, values, payload.get("prior_age"), payload.get("bands"), _stated_scale(payload, None))
    if text is not None or payload.get("people") is not None:
        from .compare import read_two, pairs_of
        two = read_two(text, payload.get("people"))
        if two and not two.get("status"):
            pairs = {k: v for k, v in pairs_of(lib, two, "methylation").items() if k.startswith("cg")}
            if len(pairs) >= 5 or two["layout"] == "blocks":  # two samples: estimate each with its own CpGs
                if two["layout"] == "blocks":
                    from .compare import _single
                    each = [{k: v for k, v in _single(t).items() if k.startswith("cg")} for t in two["texts"]]
                    scales = [_stated_scale(payload, t) for t in two["texts"]]
                else:
                    each = [{k: v[i] for k, v in pairs.items()} for i in (0, 1)]
                    scales = [_stated_scale(payload, text)] * 2
                return {"status": "per_person", "labels": {"A": two["labels"][0], "B": two["labels"][1], "where": two.get("where")},
                        "people": [{"label": lab, **estimate(lib, vals, payload.get("prior_age"), payload.get("bands"), sc)}
                                   for lab, vals, sc in zip(two["labels"], each, scales)]}
        if text is None:
            raise LKError("people must hold two samples", "bad_input", 3)
        values = parse_values(text)
    else:
        raise LKError("give panel_text, panel_ref, file, people or values {cg id: value}", "bad_input", 3)
    return estimate(lib, values, payload.get("prior_age"), payload.get("bands"), _stated_scale(payload, text))
