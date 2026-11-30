"""Age posterior from any set of blood CpG values (a reference model of this library; not a published clock).

For every kept CpG the parameter file stores how the blood M value (log2 beta/(1-beta)) moves with age: a mean curve
(a linear spline in Horvath's transformed age, so childhood change is on a log scale and adult change is linear), the
residual SD, and the CpG's loadings on 12 shared factors of the residuals (cell mixture, batch and other deviations
that move many CpGs together), all fitted on public whole-blood GEO series (model card in the JSON beside the
parameters). Given any subset of a person's CpGs, each age on a 0-110 grid is scored by the Gaussian factor-model
likelihood of the residuals (Woodbury identity: a shared deviation is counted once, not once per CpG), then divided by
a temperature chosen on whole training series held out in turn (never on test individuals). The posterior (times an optional prior interval the host derives from the text, e.g. pregnancy or
newborn cord blood) gives a point estimate (posterior median), a 90% interval, the probability of any age band, and,
for two samples, P(A is older than B).

Values may be beta (0-1), percent (0-100) or M values; the scale is judged from the numbers and, when the numbers
alone cannot tell, from which reading fits the blood reference; when neither settles it the method abstains.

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
    records = [r for r in re.split(r"[\n;|]", text) if _CG.search(r)]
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


def _pick(seg: str, last: bool = False) -> Optional[float]:
    """The measurement in a piece of text next to a CpG id: a number with a decimal point (or %, or exponent) is
    preferred over bare integers such as chromosome numbers or positions."""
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


def _readings(values: Dict[str, float]) -> Dict[str, Dict[str, float]]:
    """The readings the numbers allow. All in 0-1: beta (with fewer than 10 values M is also possible); negatives:
    M; above 15: percent; between 1 and 15 with no negatives: percent or M."""
    vals = list(values.values())
    lo, hi = min(vals), max(vals)
    beta = lambda: {k: _to_m(v) for k, v in values.items()}  # noqa: E731
    pct = lambda: {k: _to_m(v / 100) for k, v in values.items()}  # noqa: E731
    mval = lambda: {k: max(-10.0, min(10.0, v)) for k, v in values.items()}  # noqa: E731
    if lo < 0:
        return {"m_value": mval()} if lo >= -15 and hi <= 15 else {}
    if hi <= 1:
        return {"beta": beta()} if len(vals) >= 10 else {"beta": beta(), "m_value": mval()}
    if hi <= 15:
        return {"percent": pct(), "m_value": mval()}
    return {"percent": pct()} if hi <= 100 else {}


def judge_scale(values: Dict[str, float], params) -> Tuple[Optional[str], Dict[str, float], str]:
    """(scale, M values, reason). Rules first; the blood reference breaks ties; abstain when it cannot."""
    vals = list(values.values())
    lo, hi = min(vals), max(vals)
    readings = _readings(values)
    if not readings:
        return None, {}, f"数值范围 {lo:g} 到 {hi:g} 既不是 beta（0–1）、百分比（0–100），也不是 M 值（约 −15 到 15）"
    if len(readings) == 1:
        name = next(iter(readings))
        why = {"beta": "所有数值在 0–1 之间，按 beta 值读", "percent": "有大于 15 的数值且都在 0–100，按百分比读",
               "m_value": "有负值，按 M 值（log2 比值）读"}[name]
        return name, readings[name], why
    # ambiguous by range: which reading sits closer to the blood reference at its best-fitting age
    fit = {name: _misfit(m, params) for name, m in readings.items()}
    ranked = sorted(fit.items(), key=lambda kv: kv[1])
    best, second = ranked[0], ranked[1]
    if best[1] < 0.6 * second[1]:
        return best[0], readings[best[0]], (f"数值范围本身判断不了是 {'/'.join(readings)}；按哪种读法更贴合血液参考判断为 {best[0]}"
                                            f"（中位偏离 {best[1]:.2f} 对 {second[1]:.2f}）")
    return None, {}, f"数值范围判断不了是 {'、'.join(readings)}，与参考的贴合程度也相近，不作估计；请注明数值类型"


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
        lo, hi = float(value[0]), float(value[1])
    else:
        p = str(value).strip().replace("–", "-").replace("~", "-").replace(" to ", "-")
        if re.fullmatch(r"\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?", p):
            lo, hi = (float(x) for x in p.split("-"))
        elif re.fullmatch(r"\d+(?:\.\d+)?\s*\+", p):
            lo, hi = float(p.rstrip("+ ")), 110.0
        elif re.fullmatch(r"<\s*\d+(?:\.\d+)?", p):
            lo, hi = 0.0, float(p.lstrip("< "))
        else:
            raise LKError(f"prior age {value!r}: use 20-45, 60+ or <18", "bad_input", 3)
    if not 0 <= lo <= hi <= 120:
        raise LKError(f"prior age {value!r} must satisfy 0 <= low <= high <= 120", "bad_input", 3)
    return lo, min(hi, 110.0)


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
    from .reference import band_of, parse_bands
    custom = parse_bands(bands) or DEFAULT_BANDS
    band_p = {lab: 0.0 for lab, _lo, _hi in custom}
    for a, v in zip(GRID, p):
        lab = band_of(a, custom)
        if lab:
            band_p[lab] += v
    band_p = {k: round(v, 3) for k, v in band_p.items()}
    return {"age_estimate": _quantile(p, 0.5), "posterior_mean": round(sum(a * v for a, v in zip(GRID, p)), 1),
            "interval_90": [_quantile(p, 0.05), _quantile(p, 0.95)], "most_likely_age": GRID[p.index(max(p))],
            "band_probability": band_p, "most_likely_band": max(band_p, key=band_p.get)}


def p_older(pa: List[float], pb: List[float]) -> float:
    """P(age A > age B) for independent posteriors on the grid; ties count half."""
    cum, below = 0.0, []
    for v in pb:
        below.append(cum)
        cum += v
    return sum(va * (below[i] + 0.5 * pb[i]) for i, va in enumerate(pa))


# ---------------------------------------------------------------- the method ----------------------------------------

def _neutral(text: Any) -> Any:
    """Runtime output names no evaluation set: 'the <name> test list' becomes 'a held-out test list'."""
    if not isinstance(text, str):
        return text
    text = re.sub(r"(?i)\bthe\s+longevity\s*bench\b", "a held-out", text)
    return re.sub(r"(?i)\blongevity\s*bench\b", "held-out", text)


def _head(lib: Library, meta: Dict[str, Any]) -> Dict[str, Any]:
    card = meta["model_card"]
    ext = card.get("external_validation") or {}
    short = {"tier": "library_reference",
             "training_series": "; ".join(f"{g} (n={v['n']}, {v['age_min']:g}-{v['age_max']:.0f} y)" if isinstance(v, dict) else str(g)
                                          for g, v in (card.get("training_series") or {}).items()),
             "exclusion": _neutral(card.get("exclusion")),
             "external_validation": {"series": ext.get("series"), "summary": ext.get("summary")},
             "details": META_FILE + " (model_card) and docs/dnam-partial-age.md"}
    return {"method": "dnam-partial-age-blood", "tier": "library_reference",
            "label_zh": "本库的参考模型：任意一组血液 CpG 的年龄后验（公开全血数据拟合，不是已发表时钟）",
            "model_card": short, **lib.stamp()}


def posterior(lib: Library, values: Dict[str, float], prior: Any = None) -> Dict[str, Any]:
    """The working core: returns status, the posterior list and what was read (no band summary)."""
    meta = load_meta(lib)
    _CACHE_KNOTS[0] = meta["knots"]
    info: Dict[str, Any] = {"cpgs_read": len(values)}
    if not values:
        return {"status": "input_problem", "input": info, "message_zh": "没有读到“cg 编号 + 数值”的甲基化数据。"}
    params = load_params(lib, set(values))
    info["cpgs_matched"] = len(params)
    if len(params) < meta["min_cpgs"]:
        return {"status": "input_problem", "input": info,
                "message_zh": f"读到 {len(values)} 个位点，参考模型里有的只有 {len(params)} 个，至少要 {meta['min_cpgs']} 个。"}
    scale, m, why = judge_scale(values, params)
    info["scale"] = {"judged": scale, "reason_zh": why}
    if scale is None:
        return {"status": "abstained", "input": info, "message_zh": f"量纲不明，不作估计：{why}。"}
    m = {k: v for k, v in m.items() if k in params}
    if len(m) > MAX_CPGS:
        keep = sorted(m, key=lambda k: -params[k][4])[:MAX_CPGS]
        m = {k: m[k] for k in keep}
        info["cpgs_capped_to"] = MAX_CPGS
    n = len(m)
    t = temperature(meta, n)
    ll = log_likelihood(meta, m, params)
    pr = parse_prior(prior)
    lp = log_prior(pr, meta["prior_soft_years"])
    p = _normalise([a + b / t for a, b in zip(lp, ll)])
    prior_p = _normalise(lp)
    info.update({"cpgs_used": n, "temperature": round(t, 2)})
    return {"status": "ok", "p": p, "prior_p": prior_p, "prior": pr, "input": info,
            "misfit": round(_misfit(m, params), 2)}


def estimate(lib: Library, values: Dict[str, float], prior: Any = None, bands: Any = None) -> Dict[str, Any]:
    meta = load_meta(lib)
    head = _head(lib, meta)
    got = posterior(lib, values, prior)
    if got["status"] != "ok":
        return {**head, "status": got["status"], "input": got["input"], "message_zh": got["message_zh"]}
    s = summarise(got["p"], bands)
    pri = summarise(got["prior_p"], bands)
    width, prior_width = s["interval_90"][1] - s["interval_90"][0], pri["interval_90"][1] - pri["interval_90"][0]
    uninformative = width >= meta["uninformative_ratio"] * prior_width
    n_used = got["input"]["cpgs_used"]
    threshold = (meta.get("evidence") or {}).get("min_cpgs_for_estimate")
    corroborating = threshold is None or n_used < threshold
    caveats = []
    if uninformative:
        caveats.append("这些位点给出的 90% 区间不比先验窄，年龄信息不足（uninformative）：读数基本反映先验。")
    if got["misfit"] > meta["misfit_warn"]:
        caveats.append(f"数值与血液参考整体偏离较大（中位 |z| {got['misfit']}）：可能不是全血、标准化方式不同或量纲有误，结果把握低。")
    if corroborating:
        caveats.append(("外部验证中，用到的位点在这个数量级时（" + str(n_used) + " 个）误差没有比“一律猜训练集中位数”好 2 岁以上，"
                        "本结果只能作旁证。") if threshold is not None else "外部验证中本方法的误差没有比“一律猜训练集中位数”好 2 岁以上，只能作旁证。")
    caveats += ["这是“这些位点像多少岁的血”，不是生物年龄；和实际年龄的差没有验证过与健康结局的关系。",
                f"外部验证（{meta['model_card']['external_validation']['series']}）见模型卡；结果的误差随位点数和位点年龄相关性变化很大。"]
    return {**head, "status": "ok", "evidence_level": "corroborating_only" if corroborating else "estimate",
            "outputs": {**s, "cpgs_used": got["input"]["cpgs_used"], "informative": not uninformative,
                        **({"uninformative": True} if uninformative else {}),
                        "prior_interval_90": pri["interval_90"] if got["prior"] else None,
                        "prior_age": list(got["prior"]) if got["prior"] else None},
            "input": got["input"], "caveats_zh": caveats}


def compare_pair(lib: Library, a: Dict[str, float], b: Dict[str, float], vote_share: Optional[float],
                 prior_a: Any = None, prior_b: Any = None) -> Optional[Dict[str, Any]]:
    """P(A older) from the two posteriors and, when the direction vote ran, the fused probability."""
    meta = load_meta(lib)
    ga, gb = posterior(lib, a, prior_a), posterior(lib, b, prior_b)
    if ga["status"] != "ok" or gb["status"] != "ok" or ga["input"]["scale"]["judged"] != gb["input"]["scale"]["judged"]:
        why = ga.get("message_zh") or gb.get("message_zh") or "两份数据的量纲判断不一致"
        return {"status": "not_computed", "message_zh": why}
    p = p_older(ga["p"], gb["p"])
    out = {"status": "ok", "p_A_older_posterior": round(p, 3),
           "A": summarise(ga["p"]), "B": summarise(gb["p"]),
           "cpgs_used": [ga["input"]["cpgs_used"], gb["input"]["cpgs_used"]]}
    fusion = meta.get("fusion") or {}
    if vote_share is not None and fusion.get("use"):
        lg = lambda x: math.log(min(max(x, 1e-4), 1 - 1e-4) / (1 - min(max(x, 1e-4), 1 - 1e-4)))  # noqa: E731
        z = fusion["w_vote"] * lg(vote_share) + fusion["w_posterior"] * lg(p)
        out["p_A_older_fused"] = round(1 / (1 + math.exp(-z)), 3)
    return out


def estimate_from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    text = store.resolve(payload)
    if payload.get("file") and text is None:
        try:
            with open(str(payload["file"]), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            raise LKError(f"cannot read {payload['file']}: {exc}", "bad_input", 3) from exc
    if payload.get("values") and isinstance(payload["values"], dict):
        values = {_base(k): float(v) for k, v in payload["values"].items() if _CG.fullmatch(str(k))}
    elif text is not None or payload.get("people") is not None:
        from .compare import read_two, pairs_of
        two = read_two(text, payload.get("people"))
        if two and not two.get("status"):
            pairs = {k: v for k, v in pairs_of(lib, two, "methylation").items() if k.startswith("cg")}
            if len(pairs) >= 5 or two["layout"] == "blocks":  # two samples: estimate each with its own CpGs
                if two["layout"] == "blocks":
                    from .compare import _single
                    each = [{k: v for k, v in _single(t).items() if k.startswith("cg")} for t in two["texts"]]
                else:
                    each = [{k: v[i] for k, v in pairs.items()} for i in (0, 1)]
                return {"status": "per_person", "labels": {"A": two["labels"][0], "B": two["labels"][1], "where": two.get("where")},
                        "people": [{"label": lab, **estimate(lib, vals, payload.get("prior_age"), payload.get("bands"))}
                                   for lab, vals in zip(two["labels"], each)]}
        if text is None:
            raise LKError("people must hold two samples", "bad_input", 3)
        values = parse_values(text)
    else:
        raise LKError("give panel_text, panel_ref, file, people or values {cg id: value}", "bad_input", 3)
    return estimate(lib, values, payload.get("prior_age"), payload.get("bands"))
