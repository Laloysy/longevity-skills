"""Two models fitted by this library on NHANES 2003-2018 (not published methods), standard library only.

lab-age-v2    age unknown: "what age do these routine labs and body measurements look like", as a distribution over
              age 18-80+ (LightGBM multiclass over 5-year bins, trained with random masking so any subset works).
              Gives a point estimate, a 90% interval, the probability of any age band and P(A older than B).
survival-v2   age known: survival 5/10/15/20 years on, the probability of each survival-time band, each band's
              likelihood ratio against people of the same age and sex, and P(A outlives B) from the two curves.
              Cox model on the attained-age scale with a parametric (spline) baseline; inputs are labs, body
              measurements and structured background (conditions, medicines, smoking, self-rated health, activity
              limitation, education). Missing inputs are replaced by their conditional mean given what is known
              (per-sex multivariate normal) and the curve is averaged over the remaining uncertainty.

Both are tier `library_reference`. Neither was fitted, tuned or given features using 1999-2002 or any benchmark item.
Model files: data/reference/lab_age_v2.json.gz and survival_v2.json.gz (fitted by tools/reference/fit_*_v2.py).
"""

from __future__ import annotations

import gzip
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import aliases, reference
from .library import Library, LKError

LAB_AGE_FILE = Path("data") / "reference" / "lab_age_v2.json.gz"
SURVIVAL_FILE = Path("data") / "reference" / "survival_v2.json.gz"
_CACHE: Dict[str, Any] = {}

# report unit -> factor to the model unit, for the features the v1 table does not cover (the rest come from reference.CONVERT)
EXTRA_UNITS: Dict[str, Dict[str, float]] = {
    "iron": {"umol/l": 1, "ug/dl": 0.179, "mcg/dl": 0.179},
    "vitamin_b12": {"pmol/l": 1, "pg/ml": 0.738, "ng/l": 0.738},
    "mpv": {"fl": 1},
    "sbp": {"mmhg": 1}, "dbp": {"mmhg": 1},
    "pulse": {"/min": 1, "bpm": 1, "beats/min": 1, "次/分": 1, "min-1": 1},
    "crp": {"mg/l": 1, "mg/dl": 10},
    "hemoglobin": {"g/dl": 1, "g/l": 0.1},
}
# extra names for features the alias table lacks
EXTRA_NAMES = {"mean platelet volume": "mpv", "mpv": "mpv", "平均血小板体积": "mpv", "serum iron": "iron", "血清铁": "iron"}

# ---- structured background vocabulary (shared with advise.CONDITIONS / MEDICATIONS) -------------------------------
CONDITION_TERMS: Dict[str, List[str]] = {
    "coronary_heart_disease": ["coronary_heart_disease", "myocardial_infarction", "angina", "recent_cardiac_event"],
    "heart_failure": ["heart_failure"],
    "stroke": ["stroke"],
    "cancer": ["cancer_history", "active_cancer"],
    "diabetes": ["diabetes", "type_1_diabetes", "type_2_diabetes"],
    "copd": ["copd", "emphysema", "chronic_bronchitis"],
    "chronic_kidney_disease": ["chronic_kidney_disease"],
    "liver_disease": ["liver_disease"],
    "hypertension": ["hypertension", "uncontrolled_hypertension"],
}
MEDICATION_TERMS: Dict[str, List[str]] = {
    "rx_insulin": ["insulin"],
    "rx_antidiabetic_non_insulin": ["sulfonylurea", "sglt2_inhibitor", "metformin", "oral_antidiabetic", "glp1_agonist", "dpp4_inhibitor"],
    "rx_statin": ["statin"],
    "rx_antihypertensive": ["antihypertensive", "thiazide", "ace_inhibitor", "arb", "beta_blocker", "calcium_channel_blocker"],
    "rx_loop_diuretic": ["loop_diuretic"],
    "rx_anticoagulant": ["anticoagulant"],
    "rx_antiplatelet": ["antiplatelet"],
    "rx_digoxin": ["digoxin"],
    "rx_antianginal": ["antianginal", "nitrate"],
    "rx_inhaled_respiratory": ["inhaled_respiratory", "bronchodilator", "inhaled_corticosteroid"],
    "rx_opioid": ["opioid"],
    "rx_antidepressant": ["antidepressant"],
    "rx_antineoplastic": ["chemotherapy", "antineoplastic", "endocrine_cancer_therapy"],
    "rx_systemic_corticosteroid": ["corticosteroid"],
    "rx_immunosuppressant": ["immunosuppressant"],
    "rx_thyroid_hormone": ["thyroid_hormone"],
}
NEW_CONDITIONS = tuple(t for ts in CONDITION_TERMS.values() for t in ts)
NEW_MEDICATIONS = tuple(t for ts in MEDICATION_TERMS.values() for t in ts)
SMOKING = {"never": (0.0, 0.0), "former": (0.0, 1.0), "current": (1.0, 0.0),
           "从不": (0.0, 0.0), "不吸烟": (0.0, 0.0), "已戒": (0.0, 1.0), "戒烟": (0.0, 1.0), "吸烟": (1.0, 0.0), "现在吸烟": (1.0, 0.0)}
HEALTH = {"excellent": 1, "very_good": 2, "very good": 2, "good": 3, "fair": 4, "poor": 5,
          "很好": 1, "好": 2, "较好": 2, "一般": 3, "较差": 4, "差": 5, "很差": 5}
EDUCATION = {"less_than_9th_grade": 1, "9_11th_grade": 2, "high_school": 3, "some_college": 4, "college_graduate": 5,
             "小学": 1, "初中": 2, "高中": 3, "中专": 3, "大专": 4, "本科": 5, "研究生": 5}
NOT_MODELLED_ALWAYS = ["family history", "genetics", "diet", "physical activity amount", "alcohol", "income and insurance",
                       "medicine doses and adherence", "how recent or severe a condition is", "anything after the examination"]


def _load(lib: Library, rel: Path) -> Dict[str, Any]:
    path = lib.root / rel
    key = str(path)
    if key not in _CACHE:
        if not path.is_file():
            raise LKError(f"reference model {rel} is missing from this library", "library_broken")
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            _CACHE[key] = json.load(fh)
    return _CACHE[key]


def lab_age_model(lib: Library) -> Dict[str, Any]:
    return _load(lib, LAB_AGE_FILE)


def survival_model(lib: Library) -> Dict[str, Any]:
    return _load(lib, SURVIVAL_FILE)


# ---- reading measurement rows into model units ---------------------------------------------------------------------

def feature_for(name: str) -> Optional[str]:
    folded = aliases._fold(name)
    for k, v in EXTRA_NAMES.items():
        if aliases._fold(k) == folded:
            return v
    return reference.analyte_for(name)


def read_rows(rows: List[Dict[str, Any]], features: Sequence[str], ranges: Dict[str, List[float]]):
    """-> (values {feature: value in model unit}, used {feature: text}, problems, not_modelled names)."""
    values: Dict[str, float] = {}
    used: Dict[str, str] = {}
    problems: List[Dict[str, str]] = []
    not_modelled: List[str] = []
    for r in rows:
        item = str(r.get("item", ""))
        f = feature_for(item)
        if f not in features:
            not_modelled.append(item)
            continue
        try:
            value = float(str(r.get("value")).replace(",", "."))
        except (TypeError, ValueError):
            problems.append({"key": f, "message_zh": f"{item} 的值「{r.get('value')}」不是数。"})
            continue
        table = {**reference.CONVERT.get(f, {}), **EXTRA_UNITS.get(f, {})}
        unit = reference._unit_key(r.get("unit", ""))
        lo, hi = ranges.get(f, [None, None])

        def plausible(x: float) -> bool:
            return lo is None or (lo - abs(lo) * 0.5 - 1e-9 <= x <= hi * 2 + 1e-9)

        note = ""
        if unit and unit in table:
            x = value * table[unit]
        elif not unit and len(set(table.values())) <= 1:
            x = value * (next(iter(table.values())) if table else 1.0)
        else:
            fits = sorted({value * fac for fac in table.values() if plausible(value * fac)})
            if len(fits) == 1:
                x, note = fits[0], "unit_guessed"
            else:
                problems.append({"key": f, "message_zh": f"{item} 的单位「{r.get('unit') or '未写'}」不认识或缺失；可用：{'、'.join(table)}。"})
                continue
        if not plausible(x):
            problems.append({"key": f, "message_zh": f"{item} {value} {r.get('unit', '')} 远超人群范围，多半是单位写错；这一项没有用。"})
            continue
        if f in values and abs(values[f] - x) > 1e-9:
            problems.append({"key": f, "message_zh": f"{item} 出现两次且数值不同，这一项没有用。"})
            values.pop(f)
            used.pop(f, None)
            continue
        values[f] = x
        used[f] = f"{item} {r.get('value')} {r.get('unit', '')}".strip() + (" (unit guessed from the value)" if note else "")
    return values, used, problems, not_modelled


# ---- lab age v2 ------------------------------------------------------------------------------------------------------

def _walk(model: Dict[str, Any], x: List[Optional[float]]) -> List[float]:
    k = model["num_class"]
    raw = [0.0] * k
    for i, t in enumerate(model["trees"]):
        if not t["f"]:
            raw[i % k] += t["v"][0]
            continue
        node = 0
        f, thr, dl, mt, left, right = t["f"], t["t"], t["d"], t["m"], t["l"], t["r"]
        while node >= 0:
            v = x[f[node]]
            m = mt[node]
            if v is None and m == 2 or m == 1 and (v is None or v == 0.0):
                go = dl[node] == 1
            else:
                go = (0.0 if v is None else v) <= thr[node]
            node = left[node] if go else right[node]
        raw[i % k] += t["v"][-node - 1]
    top = max(raw)
    e = [math.exp(r - top) for r in raw]
    s = sum(e)
    return [v / s for v in e]


def age_distribution(meta: Dict[str, Any], values: Dict[str, float], sex: Optional[str]) -> Tuple[List[int], List[float]]:
    feats = meta["features"]
    x = [values.get(f) for f in feats[:-1]] + [1.0 if sex == "male" else 0.0 if sex == "female" else None]
    probs = _walk(meta["model"], x)
    edges = meta["bins"]
    ages = list(range(18, 81))
    dist = [0.0] * len(ages)
    for k, p in enumerate(probs):
        lo, hi = edges[k], (edges[k + 1] if k + 1 < len(edges) else 81)
        for a in range(lo, hi):
            dist[a - 18] += p / (hi - lo)
    return ages, dist


def band_probabilities(ages: List[int], dist: List[float], bands: Any) -> Dict[str, float]:
    custom = reference.parse_bands(bands)
    if not custom:
        custom = [(f"{a}-{b}" if b < 80 else f"{a}+", a, b if b < 80 else 200) for a, b in reference.BANDS]
    out = {lab: 0.0 for lab, _lo, _hi in custom}
    for a, p in zip(ages, dist):
        lab = reference.band_of(a, custom)
        if lab:
            out[lab] += p
    return {k: round(v, 4) for k, v in out.items()}


SEX = {"male": "male", "female": "female", "m": "male", "f": "female", "man": "male", "woman": "female", "男": "male", "女": "female"}


def norm_sex(sex: Any) -> Optional[str]:
    return SEX.get(str(sex).strip().lower()) if sex not in (None, "") else None


def _as_list(v: Any) -> Optional[List[str]]:
    if v is None:
        return None
    if isinstance(v, str):
        return [x.strip() for x in v.replace("，", ",").replace("；", ",").split(",") if x.strip()]
    return [str(x) for x in v]


def lab_age(lib: Library, rows: List[Dict[str, Any]], sex: Optional[str], bands: Any = None) -> Dict[str, Any]:
    sex = norm_sex(sex)
    meta = lab_age_model(lib)
    tr = meta["training"]
    v = meta["validation"]
    head = {"method": "lab-age-v2", "tier": "library_reference",
            "label_zh": "化验年龄 v2：这些化验和体测“像多少岁的人”（本库用美国 NHANES 2003–2016 拟合，2017–2018 留出；不是已发表方法）",
            "model_card": model_card_lab_age(meta), **lib.stamp()}
    values, used, problems, not_modelled = read_rows(rows, meta["features"][:-1], meta.get("ranges", {}))
    if len(values) < 3:
        return {**head, "status": "abstained", "reason_zh": f"能用的化验/体测只有 {len(values)} 项，至少要 3 项才估计。",
                "problems": problems, "not_modelled": not_modelled}
    ages, dist = age_distribution(meta, values, sex)
    cdf, acc = [], 0.0
    for p in dist:
        acc += p
        cdf.append(acc)
    pick = lambda q: ages[next(i for i, c in enumerate(cdf) if c >= q - 1e-12)]  # noqa: E731
    est = sum(a * p for a, p in zip(ages, dist))
    bp = band_probabilities(ages, dist, bands)
    missing = [f for f in meta["features"][:-1] if f not in values]
    return {**head, "status": "ok",
            "outputs": {"age_estimate": round(est, 1), "median_age": pick(0.5), "interval_90": [pick(0.05), pick(0.95)],
                        "band_probability": bp, "most_likely_band": max(bp, key=bp.get), "n_values_used": len(values),
                        "sex_used": sex if sex in ("male", "female") else None},
            "distribution": {"ages": [18, 80], "p": [round(p, 5) for p in dist], "note": "80 = 80 and over"},
            "used": used, "missing": {"features": missing, "handling": "not measured: the trees route a missing value as learned under random masking; nothing is filled in"},
            "problems": problems, "not_modelled": not_modelled + ([] if sex in ("male", "female") else ["sex (unknown: averaged over as learned in training)"]),
            "accuracy": {"held_out": tr["held_out"], "mae_years": v["all_features"]["mae"], "coverage_90": v["all_features"]["coverage_90"],
                         "mae_by_items_kept": {k: c["mae"] for k, c in v.get("items_kept_random", {}).items()},
                         "mae_if_guessing_the_mean": v["guess_training_mean"]["mae"]},
            "caveats_zh": ["美国成人人群训练，没有在中国人群验证；80 表示 80 岁及以上。",
                           "这是“这些数值像多少岁的人”，不是生物年龄；与实际年龄之差没有验证过与健康结局的关系。"]}


def p_older(dist_a: List[float], dist_b: List[float]) -> float:
    """P(A's age > B's age) for two independent distributions on the same age grid; ties count half."""
    ta, tb = sum(dist_a) or 1.0, sum(dist_b) or 1.0     # outputs are rounded; renormalise
    dist_a, dist_b = [p / ta for p in dist_a], [p / tb for p in dist_b]
    cum_b, acc = [], 0.0
    for p in dist_b:
        cum_b.append(acc)
        acc += p
    return sum(pa * (cb + 0.5 * pb) for pa, cb, pb in zip(dist_a, cum_b, dist_b))


def model_card_lab_age(meta: Dict[str, Any]) -> Dict[str, Any]:
    tr = meta["training"]
    return {"tier": "library_reference", "training_data": tr["data"], "held_out": tr["held_out"], "excluded_cycles": tr["excluded_cycles"],
            "n_train": tr["n_train_people"], "held_out_results": meta["validation"]["all_features"], "method": meta["method"],
            "file": str(LAB_AGE_FILE)}


# ---- survival v2 -----------------------------------------------------------------------------------------------------

def _chol(a: List[List[float]]) -> List[List[float]]:
    n = len(a)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li = L[i]
        for j in range(i + 1):
            Lj = L[j]
            s = a[i][j] - sum(Li[k] * Lj[k] for k in range(j))
            if i == j:
                Li[j] = math.sqrt(max(s, 1e-10))
            else:
                Li[j] = s / Lj[j]
    return L


def _solve(L: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    y = [0.0] * n
    for i in range(n):
        y[i] = (b[i] - sum(L[i][k] * y[k] for k in range(i))) / L[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(L[k][i] * x[k] for k in range(i + 1, n))) / L[i][i]
    return x


def _inverse(L: List[List[float]]) -> List[List[float]]:
    n = len(L)
    cols = [_solve(L, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def _conditional(normal: Dict[str, Any], x: List[Optional[float]]):
    """Conditional mean and covariance of the missing entries of a multivariate normal given the observed ones.

    Uses the covariance when few entries are observed and the precision matrix when few are missing, so the work is
    cubic in the smaller of the two."""
    mu, S, P = normal["mean"], normal["cov"], normal["precision"]
    o = [i for i, v in enumerate(x) if v is not None]
    m = [i for i, v in enumerate(x) if v is None]
    if not m:
        return m, [], []
    d = [x[i] - mu[i] for i in o]
    if len(m) <= len(o):
        L = _chol([[P[i][j] for j in m] for i in m])
        cov = _inverse(L)
        rhs = [sum(P[i][o[k]] * d[k] for k in range(len(o))) for i in m]
        shift = _solve(L, rhs)
        mean = [mu[i] - shift[a] for a, i in enumerate(m)]
        return m, mean, cov
    L = _chol([[S[i][j] for j in o] for i in o])
    r = _solve(L, d)
    mean = [mu[i] + sum(S[i][o[k]] * r[k] for k in range(len(o))) for i in m]
    W = [_solve(L, [S[i][j] for j in o]) for i in m]
    cov = [[S[i][j] - sum(S[i][o[k]] * W[b][k] for k in range(len(o))) for b, j in enumerate(m)] for i in m]
    return m, mean, cov


GH = [(-2.651961356835233, 0.0009717812450995), (-1.673551628767471, 0.0545155828191270), (-0.816287882858965, 0.4256072526101278),
      (0.0, 0.8102646175568073), (0.816287882858965, 0.4256072526101278), (1.673551628767471, 0.0545155828191270),
      (2.651961356835233, 0.0009717812450995)]   # Gauss-Hermite (physicists'), 7 nodes; weights sum to sqrt(pi)


def _transform(kind: str, x: float) -> Optional[float]:
    if kind == "none":
        return x
    if kind == "log":
        return math.log(x) if x > 0 else None
    if kind == "log1p":
        return math.log1p(x) if x >= 0 else None
    raise ValueError(kind)


def linear_predictor(model: Dict[str, Any], age: float, sex: str, values: Dict[str, float], background: Dict[str, float]):
    """-> (mean lp, variance of lp from the missing inputs, imputed {feature: value on the z scale})."""
    base, labs = model["base"], {d["name"]: d["transform"] for d in model["labs"]}
    mean, sd, clip = model["scale"]["mean"], model["scale"]["sd"], model["z_clip"]
    z: List[Optional[float]] = []
    for j, f in enumerate(base):
        if f in labs:
            raw = values.get(f)
            t = _transform(labs[f], raw) if raw is not None else None
            z.append(None if t is None else max(-clip, min(clip, (t - mean[j]) / sd[j])))
        else:
            raw = background.get(f)
            if raw is not None and f == "rx_count":
                raw = math.log1p(raw)
            z.append(None if raw is None else (raw - mean[j]) / sd[j])
    x = [(age - 50) / 15] + z
    m, cm, cv = _conditional(model["normal"][sex], x)
    zm = list(z)
    zv = [0.0] * len(z)
    for k, i in enumerate(m):
        j = i - 1
        val = cm[k]
        f = base[j]
        if f not in labs and f != "rx_count" and f not in ("self_rated_health", "education"):
            lo, hi = (0 - mean[j]) / sd[j], (1 - mean[j]) / sd[j]   # a yes/no answer imputed as a probability in [0, 1]
            val = max(lo, min(hi, val))
        zm[j] = val
        zv[j] = max(cv[k][k], 0.0)
    beta = model["beta"]
    lp = 0.0
    grad = [0.0] * len(z)
    for j, f in enumerate(base):
        b = beta.get(f, 0.0)
        lp += b * zm[j]
        grad[j] = b
        q = beta.get(f + "^2")
        if q is not None:
            lp += q * min(zm[j] ** 2 + zv[j], 16.0)
            grad[j] += 2 * q * zm[j]
    lp -= model["lp_center"]
    var = 0.0
    for a, i in enumerate(m):
        for b_, j in enumerate(m):
            var += grad[i - 1] * cv[a][b_] * grad[j - 1]
    imputed = {base[i - 1]: zm[i - 1] for i in m}
    return lp, max(var, 0.0), imputed


def _log_h0(base: Dict[str, Any], sex: str, a: float) -> float:
    p = base[sex]
    s = [a - 60] + [max(a - k, 0.0) for k in base["knots"]]
    return p["intercept"] + sum(c * v for c, v in zip(p["slopes"], s))


STEP = 0.25
MAX_AGE = 115.0


def curve(model: Dict[str, Any], sex: str, age: float, lp: float) -> List[float]:
    """S(t) at t = 0, STEP, 2*STEP, ... up to MAX_AGE."""
    base = model["baseline"]
    n = max(1, int(math.ceil((MAX_AGE - age) / STEP)))
    out = [1.0]
    cum = 0.0
    for k in range(n):
        t = (k + 0.5) * STEP
        h = math.exp(_log_h0(base, sex, age + t) + lp * (base["theta"] + base["gamma"] * min(t, base["t_cap"])))
        cum += h * STEP
        out.append(math.exp(-cum))
    return out


def marginal_curve(model: Dict[str, Any], sex: str, age: float, lp: float, var: float) -> List[float]:
    if var < 1e-8:
        return curve(model, sex, age, lp)
    sdv = math.sqrt(2 * var)
    acc = None
    for node, w in GH:
        c = curve(model, sex, age, lp + sdv * node)
        acc = [w * v for v in c] if acc is None else [a + w * v for a, v in zip(acc, c)]
    return [a / math.sqrt(math.pi) for a in acc]


def at(c: List[float], years: float) -> float:
    k = years / STEP
    i = int(k)
    if i >= len(c) - 1:
        return c[-1] if i == len(c) - 1 else 0.0
    return c[i] + (c[i + 1] - c[i]) * (k - i)


def parse_survival_bands(text: Any) -> List[Tuple[str, float, float]]:
    """'0-5,5-10,10-15,15+' -> [(label, from, to)] in years from now; to = inf for 'N+'."""
    if text in (None, "", []):
        text = "0-5,5-10,10-15,15+"
    out = []
    for lab, lo, hi in reference.parse_bands(text) or []:
        out.append((lab, float(lo), math.inf if hi >= 200 else float(hi)))
    return out


def band_probs(c: List[float], bands: List[Tuple[str, float, float]]) -> Dict[str, float]:
    return {lab: round(at(c, lo) - (0.0 if hi == math.inf else at(c, hi)), 4) for lab, lo, hi in bands}


def population_curves(model: Dict[str, Any], sex: str, age: float) -> List[List[float]]:
    pq = model["population_lp_quantiles"]
    a = int(round(min(max(age, pq["ages"][0]), pq["ages"][1])))
    return [curve(model, sex, age, q) for q in pq[sex][a - pq["ages"][0]]]


def survival_core(model: Dict[str, Any], age: float, sex: str, values: Dict[str, float], background: Dict[str, float],
                  horizons: Sequence[int] = (5, 10, 15, 20), bands: Any = None, with_population: bool = False) -> Dict[str, Any]:
    lp, var, imputed = linear_predictor(model, age, sex, values, background)
    c = marginal_curve(model, sex, age, lp, var)
    out: Dict[str, Any] = {"lp": lp, "lp_sd_from_missing": math.sqrt(var), "imputed": imputed, "curve": c,
                           "survival": {str(h): at(c, h) for h in horizons}}
    out["log_hazard_at_exam"] = _log_h0(model["baseline"], sex, age) + lp * model["baseline"]["theta"]
    if bands is not None or with_population:
        bl = parse_survival_bands(bands)
        bp = band_probs(c, bl)
        out["band_probability"] = bp
        if with_population:
            pops = population_curves(model, sex, age)
            pop = {lab: sum(band_probs(pc, bl)[lab] for pc in pops) / len(pops) for lab, _lo, _hi in bl}
            out["population_band_probability"] = {k: round(v, 4) for k, v in pop.items()}
            out["likelihood_ratio"] = {k: (round(bp[k] / pop[k], 3) if pop[k] > 1e-6 else None) for k in bp}
            out["population_survival"] = {str(h): round(sum(at(pc, h) for pc in pops) / len(pops), 4) for h in horizons}
    return out


def background_from(spec: Optional[Dict[str, Any]], model: Dict[str, Any]) -> Tuple[Dict[str, float], Dict[str, str], List[str], List[Dict[str, str]]]:
    """Structured background -> (model values, how each was set, not modelled terms, problems)."""
    bg: Dict[str, float] = {}
    how: Dict[str, str] = {}
    nm: List[str] = []
    problems: List[Dict[str, str]] = []
    if not spec:
        return bg, how, nm, problems
    unknown_c = set(_as_list(spec.get("conditions_unknown")) or [])
    conds = _as_list(spec.get("conditions"))
    if conds is not None:
        given = {str(c).strip().lower() for c in conds}
        for term, names in CONDITION_TERMS.items():
            hit = [c for c in given if c in names]
            if term in unknown_c or any(n in unknown_c for n in names):
                continue
            bg[term] = 1.0 if hit else 0.0
            how[term] = f"given ({', '.join(hit)})" if hit else "not in the list of conditions given: taken as absent"
        nm += [f"condition {c}" for c in given if not any(c in names for names in CONDITION_TERMS.values())]
    meds = _as_list(spec.get("medications"))
    if meds is not None:
        given = {str(m).strip().lower() for m in meds}
        for term, names in MEDICATION_TERMS.items():
            hit = [m for m in given if m in names]
            bg[term] = 1.0 if hit else 0.0
            how[term] = f"given ({', '.join(hit)})" if hit else "not in the list of medicines given: taken as not taken"
        nm += [f"medication {m}" for m in given if not any(m in names for names in MEDICATION_TERMS.values())]
        if not given and spec.get("rx_count") is None:
            bg["rx_count"] = 0.0
            how["rx_count"] = "no prescription medicines given: 0"
    if spec.get("rx_count") is not None:
        try:
            bg["rx_count"] = max(0.0, float(spec["rx_count"]))
            how["rx_count"] = "given"
        except (TypeError, ValueError):
            problems.append({"key": "rx_count", "message_zh": "处方药数量要写成数字。"})
    if spec.get("smoking") is not None:
        s = SMOKING.get(str(spec["smoking"]).strip().lower())
        if s is None:
            problems.append({"key": "smoking", "message_zh": "吸烟状态用 never / former / current。"})
        else:
            bg["smoking_current"], bg["smoking_former"] = s
            how["smoking_current"] = how["smoking_former"] = f"given ({spec['smoking']})"
    if spec.get("self_rated_health") is not None:
        h = HEALTH.get(str(spec["self_rated_health"]).strip().lower())
        if h is None:
            problems.append({"key": "self_rated_health", "message_zh": "自评健康用 excellent / very_good / good / fair / poor。"})
        else:
            bg["self_rated_health"] = float(h)
            how["self_rated_health"] = f"given ({spec['self_rated_health']})"
    if spec.get("activity_limited") is not None:
        v = spec["activity_limited"]
        bg["activity_limited"] = 1.0 if (v is True or str(v).strip().lower() in ("yes", "true", "1", "是", "y")) else 0.0
        how["activity_limited"] = f"given ({v})"
    if spec.get("education") is not None:
        e = EDUCATION.get(str(spec["education"]).strip().lower())
        if e is None:
            problems.append({"key": "education", "message_zh": "教育程度用 less_than_9th_grade / 9_11th_grade / high_school / some_college / college_graduate。"})
        else:
            bg["education"] = float(e)
            how["education"] = f"given ({spec['education']})"
    return bg, how, nm, problems


def survival(lib: Library, rows: List[Dict[str, Any]], age: Any, sex: Optional[str], background: Optional[Dict[str, Any]] = None,
             bands: Any = None) -> Dict[str, Any]:
    sex = norm_sex(sex)
    model = survival_model(lib)
    head = {"method": "survival-v2", "tier": "library_reference",
            "label_zh": "生存模型 v2：按年龄、性别、化验、体测和病史等估计今后 5–20 年存活概率（本库用美国 NHANES 2003–2018 及死亡随访拟合，2005–2006 留出；不是已发表方法）",
            "model_card": model_card_survival(model), **lib.stamp()}
    try:
        age_f = float(age)
    except (TypeError, ValueError):
        return {**head, "status": "abstained", "reason_zh": "需要实际年龄：这个模型以年龄为时间尺度。"}
    if sex not in ("male", "female"):
        return {**head, "status": "abstained", "reason_zh": "需要性别：男女的基线死亡率不同。"}
    if not 18 <= age_f <= 100:
        return {**head, "status": "abstained", "reason_zh": "年龄超出 18–100 岁，模型不适用。"}
    ranges = lab_age_model(lib).get("ranges", {})
    feats = [d["name"] for d in model["labs"]]
    values, used, problems, not_modelled = read_rows(rows, feats, ranges)
    bg, how, nm, bproblems = background_from(background, model)
    try:
        sb = parse_survival_bands(bands)
    except LKError:
        raise
    core = survival_core(model, age_f, sex, values, bg, bands=bands, with_population=True)
    c = core["curve"]
    imputed = sorted(core["imputed"])
    known_bg = sorted(bg)
    caveats = ["美国 NHANES 人群训练，没有在中国人群验证；死亡随访最长约 16 年，20 年存活是沿年龄外推的。",
               "缺项不按“正常”处理：用已知信息推算其条件期望，并把推算的不确定性计入存活曲线。"]
    if age_f > 85:
        caveats.append("85 岁以上训练样本很少，基线是外推的。")
    if not values and not bg:
        caveats.append("只有年龄和性别：结果相当于同龄同性别人群的平均。")
    life_q = {}
    for q in (0.5, 0.25, 0.75):
        idx = next((i for i, s in enumerate(c) if s <= q), None)
        life_q[str(q)] = None if idx is None else round(age_f + idx * STEP, 1)
    return {**head, "status": "ok",
            "outputs": {"survival_probability": {k: round(v, 4) for k, v in core["survival"].items()},
                        "population_survival_same_age_sex": core["population_survival"],
                        "band_probability": core["band_probability"], "bands_are": "years from now until death",
                        "population_band_probability": core["population_band_probability"],
                        "likelihood_ratio": core["likelihood_ratio"],
                        "age_at_death_quantiles": {"median": life_q["0.5"], "25%_die_by": life_q["0.75"], "75%_die_by": life_q["0.25"]},
                        "log_hazard_vs_same_age_sex_average": round(core["lp"] - _pop_mean_lp(model, sex, age_f), 3),
                        "n_values_used": len(values), "n_background_known": len(known_bg)},
            "used": used, "background_used": how,
            "missing": {"features": imputed, "handling": "conditional mean given age, sex and the observed inputs (multivariate normal fitted on the training data); survival averaged over the remaining spread",
                        "lp_sd_from_missing": round(core["lp_sd_from_missing"], 3)},
            "problems": problems + bproblems, "not_modelled": not_modelled + nm + NOT_MODELLED_ALWAYS, "caveats_zh": caveats,
            "_curve": c, "_age": age_f}


def _pop_mean_lp(model: Dict[str, Any], sex: str, age: float) -> float:
    pq = model["population_lp_quantiles"]
    a = int(round(min(max(age, pq["ages"][0]), pq["ages"][1])))
    qs = pq[sex][a - pq["ages"][0]]
    return sum(qs) / len(qs)


def p_outlives(ca: List[float], cb: List[float], shift: float = 0.0) -> float:
    """P(T_A > T_B + shift) with S_A, S_B on the same STEP grid (shift in years, may be negative); ties count half."""
    def sb(t: float) -> float:
        return 1.0 if t <= 0 else at(cb, t)
    p = 0.0
    for k in range(len(ca) - 1):
        f = ca[k] - ca[k + 1]
        t0, t1 = k * STEP - shift, (k + 1) * STEP - shift
        p += f * (1.0 - (sb(t0) + sb(t1)) / 2)   # A dies in (k, k+1]; B already dead before that point
    tail_a = ca[-1]
    return p + tail_a * (1.0 - 0.5 * sb(len(ca) * STEP - shift))


def compare_survival(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    ca, cb = a["_curve"], b["_curve"]
    p_long = p_outlives(ca, cb)
    p_older = p_outlives(ca, cb, shift=b["_age"] - a["_age"])
    return {"method": "survival-v2 pairwise", "tier": "library_reference",
            "p_A_survives_longer_from_now": round(p_long, 3),
            "p_A_dies_at_older_age": round(p_older, 3),
            "how": "integrated over both survival curves (not a difference of linear predictors)"}


def model_card_survival(model: Dict[str, Any]) -> Dict[str, Any]:
    tr = model["training"]
    v = model.get("validation", {})
    return {"tier": "library_reference", "training_data": tr["data"], "held_out": tr["held_out"], "excluded_cycles": tr["excluded_cycles"],
            "n_train": tr["n_people"], "deaths": tr["deaths"],
            "held_out_c_index": {k: (round(x, 3) if isinstance(x, float) else x) for k, x in (v.get("c_index") or {}).items()},
            "held_out_calibration_slope_10y": (v.get("calibration_10y") or {}).get("v2_full", {}).get("slope"),
            "method": "Cox on attained age, sex-stratified, spline baseline with fading lab effects; missing inputs imputed by conditional mean",
            "file": str(SURVIVAL_FILE)}


def public(result: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in result.items() if not k.startswith("_")}
