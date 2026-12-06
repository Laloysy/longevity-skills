"""Combined lifespan effect of two (or more) interventions whose single effects are known (a method of this library,
not a published one).

Given each intervention's own effect on mean lifespan (percent change against its control), the combination is
estimated with the independent-action null: lifespan ratios multiply, 1 + D = (1 + a)(1 + b) (equivalently, log
lifespan changes add). This rule was chosen among five zero-parameter candidates registered beforehand (multiply, add,
the stronger one masks the other, the shorter-lived one dominates, halfway between multiply and masking), on
interaction records of another organism (C. elegans) than the ones it is usually asked about; see
tools/reference/validate_combine.py and data/reference/combine_validation.json. Nothing is fitted: the error band is
the spread of the validation residuals around the rule, and the direction against each single is scored by how often
that direction was right on the validation records at the same predicted gap.

Standard library only.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from typing import Any, Dict, List, Optional

from .library import Library, LKError

VALIDATION_FILE = "data/reference/combine_validation.json"
_CACHE: Dict[str, Any] = {}
_NUM = r"[+\-−]?\d+(?:\.\d+)?"


def multiplicative(effects: List[float]) -> float:
    """Percent change of the combination under independent action: product of (1 + e/100), minus 1."""
    ratio = 1.0
    for e in effects:
        ratio *= 1 + e / 100
    return (ratio - 1) * 100


def _validation(lib: Library) -> Dict[str, Any]:
    key = f"{lib.root}:{VALIDATION_FILE}"
    if key not in _CACHE:
        path = lib.root / VALIDATION_FILE
        _CACHE[key] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return _CACHE[key]


def _float(text: str) -> float:
    return float(text.replace("−", "-"))


def parse_effect(value: Any) -> Dict[str, Any]:
    """One intervention's effect -> {"percent": x, "from": how it was read}.

    Accepts a number (percent), a list of numbers (replicates: their mean), a dict {"percent": x} / {"values": [...]} /
    {"treated": days, "control": days}, or text: "+8.6", "-39.2%", "-24.4, -0.4" (replicates), "592/545" or
    "592 vs 545" (treated and control lifespans, any unit). Text that also says "mean: x" uses that mean.
    """
    if isinstance(value, bool):
        raise LKError("an effect must be a number, a list of numbers or text such as '+8.6' or '592/545'", "bad_input", 3)
    if isinstance(value, (int, float)):
        return {"percent": float(value), "from": "percent"}
    if isinstance(value, list):
        nums = [float(v) for v in value if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if not nums or len(nums) != len(value):
            raise LKError("a list of effects must hold numbers only", "bad_input", 3)
        return {"percent": statistics.mean(nums), "from": f"mean of {len(nums)} values", "values": nums}
    if isinstance(value, dict):
        if value.get("percent") is not None:
            return parse_effect(value["percent"])
        if value.get("values") is not None:
            return parse_effect(value["values"])
        t, c = value.get("treated"), value.get("control")
        if isinstance(t, (int, float)) and isinstance(c, (int, float)) and c > 0 and t >= 0:
            return {"percent": (t / c - 1) * 100, "from": f"{t} vs {c} (treated vs control)"}
        raise LKError("an effect object needs percent, values, or treated and control lifespans", "bad_input", 3)
    if not isinstance(value, str) or not value.strip():
        raise LKError("an effect must be a number, a list of numbers or text such as '+8.6' or '592/545'", "bad_input", 3)
    text = value.strip()
    m = re.search(r"mean\s*[:=]?\s*(" + _NUM + r")\s*%", text, re.I) or re.search(r"(?:平均|均值)\s*[:：=]?\s*(" + _NUM + r")", text)
    if m:
        return {"percent": _float(m.group(1)), "from": "stated mean"}
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:[a-z天日]*)\s*(?:/|vs\.?|versus|对|比)\s*(\d+(?:\.\d+)?)\s*(?:[a-z天日]*)\s*", text, re.I)
    if m:
        t, c = float(m.group(1)), float(m.group(2))
        if c <= 0:
            raise LKError(f"control lifespan must be above 0: {text!r}", "bad_input", 3)
        return {"percent": (t / c - 1) * 100, "from": f"{m.group(1)} vs {m.group(2)} (treated vs control)"}
    pct = re.findall(r"(" + _NUM + r")\s*%", text)
    if pct:  # words around percentages ("+8.6% lifespan (592 days vs 545 days)"): the percentages are the effect
        vals = [_float(n) for n in pct]
        return ({"percent": vals[0], "from": "percent"} if len(vals) == 1 else
                {"percent": statistics.mean(vals), "from": f"mean of {len(vals)} values", "values": vals})
    nums = re.findall(_NUM, text)
    if not nums or re.search(r"[A-Za-z一-鿿]", re.sub(r"%|percent", "", text, flags=re.I)):
        raise LKError(f"cannot read an effect from {text!r}: give a percent (+8.6), replicates (-24.4,-0.4) or "
                      "treated/control lifespans (592/545)", "bad_input", 3)
    vals = [_float(n) for n in nums]
    if len(vals) == 1:
        return {"percent": vals[0], "from": "percent"}
    return {"percent": statistics.mean(vals), "from": f"mean of {len(vals)} values", "values": vals}


def _split_label(item: str) -> List[str]:
    if "=" in item:
        label, value = item.split("=", 1)
        return [label.strip(), value.strip()]
    return ["", item.strip()]


def _band(point: float, q: Dict[str, float], lo: str, hi: str) -> Optional[List[float]]:
    if lo not in q or hi not in q:
        return None
    base = 1 + point / 100
    return [round((base * math.exp(q[lo]) - 1) * 100, 1), round((base * math.exp(q[hi]) - 1) * 100, 1)]


def _agreement(doc: Dict[str, Any], gap: float) -> Optional[Dict[str, Any]]:
    for row in doc.get("direction_by_gap") or []:
        lo, hi = row["gap_pp"]
        if lo <= abs(gap) and (hi is None or abs(gap) < hi):
            return row
    return None


def estimate(lib: Library, effects: List[Dict[str, Any]]) -> Dict[str, Any]:
    """effects: [{"label": str, "effect": <anything parse_effect takes>}, ...] (two or more)."""
    if len(effects) < 2:
        raise LKError("give at least two interventions, each with its own effect on lifespan", "bad_input", 3)
    singles = []
    for i, e in enumerate(effects):
        parsed = parse_effect(e.get("effect"))
        label = str(e.get("label") or "").strip() or f"intervention {i + 1}"
        if parsed["percent"] <= -100:
            raise LKError(f"{label}: an effect of {parsed['percent']:.1f}% leaves no lifespan; give the change of mean lifespan "
                          "against the control (above -100%)", "bad_input", 3)
        singles.append({"label": label, "percent": round(parsed["percent"], 2), "read_as": parsed["from"]})
    point = multiplicative([s["percent"] for s in singles])
    doc = _validation(lib)
    q = doc.get("log_residual_quantiles") or {}
    vs = []
    for s in singles:
        gap = point - s["percent"]
        row = _agreement(doc, gap)
        if gap == 0 or row is None or row.get("agreement") is None or row["agreement"] <= 0.5:
            p_longer = 0.5  # no gap, or a gap this small was no better than a coin toss in validation
        else:
            p_longer = row["agreement"] if gap > 0 else 1 - row["agreement"]
        vs.append({"single": s["label"], "single_percent": s["percent"], "predicted_gap_pp": round(gap, 1),
                   "combination_lives_longer": "yes" if p_longer > 0.5 else ("no" if p_longer < 0.5 else "even"),
                   "p_combination_longer": round(p_longer, 3),
                   "basis": ({"validation_pairs": row["n"], "gap_bin_pp": row["gap_pp"]} if row else None)})
    res = doc.get("results") or {}
    chosen = doc.get("chosen", "mult")
    out: Dict[str, Any] = {
        "schema": "longevity-combine/1", "status": "ok", "tier": "library_reference",
        "method": "independent action (multiplicative null): 1 + D = product of (1 + single effect); log lifespan changes add",
        "singles": singles,
        "combined_percent": round(point, 1),
        "band_percent": {"50%": _band(point, q, "0.25", "0.75"), "80%": _band(point, q, "0.1", "0.9"),
                         "90%": _band(point, q, "0.05", "0.95")},
        "versus_each_single": vs,
        "validation": {
            "data": (doc.get("data") or {}).get("source"),
            "records": (doc.get("data") or {}).get("records"), "papers": (doc.get("data") or {}).get("papers"),
            "chosen_rule": chosen, "lowest_mae_rule": doc.get("lowest_mae"),
            "mae_pp": {k: v.get("mae_pp") for k, v in res.items()},
            "direction_vs_single_agreement": {k: v.get("direction_vs_single") for k, v in res.items()},
            "abs_error_by_predicted_size": doc.get("abs_error_by_predicted_size"),
            "median_log_residual": q.get("0.5"),
            "preregistration": doc.get("preregistration"),
        },
        "how_to_read_zh": (
            "combined_percent 是“两种作用互不相干”时的合并效果（寿命比值相乘），不含任何拟合参数；band_percent 是这条规则在验证记录上"
            "实际误差的范围（50%、80%、90% 的记录落在其中），中位残差为负表示验证中实际合并效果常比相乘略差。"
            "versus_each_single 回答“合并后是否比某一个单独干预活得更久”：按相乘规则，合并比单独 X 更长寿当且仅当另一个干预本身延寿；"
            "p_combination_longer 是验证中同样预测差距下这个方向说对的比例。"
            "已知的特定生物学关系（例如一个基因的延寿作用依赖另一个基因、两者在同一通路上互相遮盖、两种缺陷叠加导致早死）是这条规则看不到的："
            "你有这类具体依据时据此调整，并说明依据；没有具体依据时以这里的估计为准，它在验证中优于“取较强者”“取较短者”和“相加”。"
            "最终仍给出一个数或一个选项。"),
        "caveats_zh": [
            "验证记录全部来自秀丽隐杆线虫；果蝇、小鼠等其他物种没有独立的双干预验证，误差可能不同。",
            "单独效果与合并效果最好来自同一实验、同一对照；来自不同实验时误差更大。",
            "超过两种干预时同样相乘，但只验证过两种的情形。",
            "动物实验结果不是对人的效果。"],
    }
    if len(singles) > 2:
        out["note_zh"] = "超过两种干预：按相乘规则合并，验证只覆盖两种干预的组合。"
    if not doc:
        out["validation"] = None
        out["caveats_zh"].insert(0, "验证文件缺失：没有误差范围。")
    return out


def from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    items = payload.get("effects")
    if isinstance(items, dict):
        items = [{"label": k, "effect": v} for k, v in items.items()]
    if not isinstance(items, list):
        raise LKError("give effects: [{label, effect}, ...] with each intervention's own effect on lifespan", "bad_input", 3)
    effects = []
    for it in items:
        if isinstance(it, str):
            label, value = _split_label(it)
            effects.append({"label": label, "effect": value})
        elif isinstance(it, dict):
            effects.append({"label": it.get("label"), "effect": it.get("effect", {k: it[k] for k in ("percent", "values", "treated", "control") if k in it})})
        else:
            raise LKError("each effect is 'label=value' text or {label, effect}", "bad_input", 3)
    return estimate(lib, effects)


def from_cli(lib: Library, items: List[str]) -> Dict[str, Any]:
    return from_payload(lib, {"effects": list(items)})
