"""Everything the library can compute from the data in a piece of text, in one call.

`assess` is the precompute step shared by every host: the Claude Code prompt hook, the command line, the MCP tool
and any wrapper that puts results in front of a model. It reads a pasted panel (or rows the caller already has),
finds the people in it, and for each person runs every published method the data completes. When a person's age is
not given it adds the library's reference estimate of the age the values look like; when the text holds two omics
profiles side by side it adds which one looks older. Nothing here decides what the answer to the user's question
is: the host reads the results together with what the tools cannot see (history, medicines) and answers.

Each result carries its tier:
  published           a method from a paper, run as published
  library_reference   an estimate fitted or assembled by this library from public data; not a published method

Names the library does not recognise are returned as `unmatched`; the host can map them with `name_map`
({"name in the text": "name the library knows"}) and call again. Standard library only.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

from . import aliases, compare, dnam_age, panel, reference, store
from .library import Library, LKError
from .run import run as run_method

SCHEMA = "longevity-assess/1"
MAX_TEXT = 200_000


def _round(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2) if abs(value) >= 1 else round(value, 4)
    return value


def _published(lib: Library, name: str, person: Dict[str, Any], rows: List[Dict[str, Any]], timeout: int) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"measurements": rows}
    if person.get("age") is not None:
        payload["age"] = person["age"]
    if person.get("sex"):
        payload["sex"] = person["sex"]
    try:
        out = run_method(lib, name, payload, timeout=timeout)
    except LKError as exc:
        return {"method": name, "tier": "published", "status": "input_problem", "message": str(exc)}
    paper = out.get("paper") or {}
    result: Dict[str, Any] = {"method": name, "tier": "published", "label_zh": out.get("label_zh"),
                              "validation_status": out.get("validation_status"),
                              "paper": {k: paper.get(k) for k in ("journal", "year", "doi") if paper.get(k)},
                              "status": out.get("status")}
    if out.get("status") == "ok":
        result["readouts"] = {k: {"value": _round(v.get("value")), "unit": v.get("unit"), "label_zh": v.get("label_zh")}
                              for k, v in (out.get("outputs") or {}).items() if isinstance(v, dict) and v.get("value") is not None}
    else:
        result["message_zh"] = out.get("message_zh") or "; ".join(str(p) for p in (out.get("problems") or [])[:3]) or None
    return result


def _reference(lib: Library, person: Dict[str, Any], rows: List[Dict[str, Any]], bands: Any) -> Optional[Dict[str, Any]]:
    if not person.get("sex") or len({a for a in (reference.analyte_for(r["item"]) for r in rows) if a}) < 3:
        return None
    out = reference.estimate_age(lib, rows, person["sex"], bands)
    if out.get("status") != "ok":
        return None
    o = out["outputs"]
    whole = (out.get("validation") or {}).get("all") or {}
    return {"method": out.get("method"), "tier": "library_reference", "label_zh": out.get("label_zh"), "status": "ok",
            "readouts": {k: _round(o[k]) for k in o if k != "band_probabilities"},
            "band_probabilities": o.get("band_probabilities"),
            "accuracy": {"held_out": out.get("held_out"), "mae_years": whole.get("mae"), "mae_if_guessing_the_mean": whole.get("mae_guess_mean")}}


def assess(lib: Library, payload: Dict[str, Any], budget_seconds: float = 30.0) -> Dict[str, Any]:
    start = time.monotonic()
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    if text is not None and len(text) > MAX_TEXT:
        raise LKError("the text is too long to scan; pass the measurements instead", "bad_input", 3)
    name_map = payload.get("name_map") or {}
    if not isinstance(name_map, dict):
        raise LKError("name_map must be an object {name in the text: name the library knows}", "bad_input", 3)
    methyl = text is not None and dnam_age.looks_like_methylation(text)
    if text is not None:
        people = panel.parse_panel(text)
        if methyl:  # CpG values are not lab rows
            for p in people:
                p["rows"] = [r for r in p["rows"] if not re.fullmatch(r"cg\d{0,8}(?:_[A-Z]{2}\d+)?", str(r["item"]).strip(), re.I)]
    elif payload.get("measurements"):
        people = [{"label": None, "age": payload.get("age"), "sex": payload.get("sex"), "rows": payload["measurements"]}]
    else:
        raise LKError("give panel_text, panel_ref or measurements", "bad_input", 3)
    include_reference = payload.get("include_reference", "auto")
    from .methods import methods as list_methods
    out_people, not_run = [], []
    for person in people:
        rows = [{**r, "item": name_map.get(r["item"], r["item"])} for r in person["rows"]]
        names = [r["item"] for r in rows]
        english = {n: aliases.analyte_of(n) for n in names}
        have = names + [a for a in english.values() if a] + [n for a in english.values() if a for n in aliases.ANALYTES[a]["lib"][:2]]
        have += ["age"] if person.get("age") is not None else []
        have += ["sex"] if person.get("sex") else []
        listed = list_methods(lib, have=have)["methods"] if names else []
        complete = [m["name"] for m in listed if m.get("complete") and m.get("status") == "runnable"]
        results = []
        for name in complete:
            left = budget_seconds - (time.monotonic() - start)
            if left < 1.5:
                not_run.append({"person": person["label"], "method": name, "reason": "time budget"})
                continue
            results.append(_published(lib, name, person, rows, timeout=max(2, int(left))))
        ref = None
        if include_reference == "always" or (include_reference == "auto" and person.get("age") is None):
            ref = _reference(lib, person, rows, payload.get("bands"))
        unmatched = [n for n in names if english.get(n) is None and reference.analyte_for(n) is None
                     and not any(n in (r.get("uses") or []) for r in listed)]
        out_people.append({"label": person["label"], "age": person.get("age"), "sex": person.get("sex"),
                           "values_read": len(rows), "published": results, "reference_estimate": ref,
                           "unmatched": list(dict.fromkeys(unmatched))})
    pair = None
    if text is not None and compare.looks_pairwise_omics(text):
        got = compare.compare_from_payload(lib, {"panel_text": text})
        if got.get("status") == "ok":
            pair = {"method": got.get("method"), "tier": "library_reference", "label_zh": got.get("label_zh"),
                    "reference": got.get("reference"), "readouts": got.get("outputs"), "accuracy": got.get("independent_check")}
            if got.get("age_posterior"):
                pair["age_posterior"] = got["age_posterior"]
    methylation = None
    if methyl and pair is None:
        methylation = methylation_summary(dnam_age.estimate_from_payload(
            lib, {"panel_text": text, "prior_age": payload.get("prior_age"), "bands": payload.get("bands")}))
    meth_ok = bool(methylation) and any(m.get("status") == "ok" for m in methylation)
    result = {"schema": SCHEMA, "status": "ok" if any(p["published"] or p["reference_estimate"] for p in out_people) or pair or meth_ok else "nothing_computed",
              "people": out_people, "pair": pair, "methylation": methylation, "not_run": not_run, **lib.stamp()}
    result["brief"] = brief(result)
    return result


def methylation_summary(out: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One entry per methylation sample: the age posterior, what was read, and the model card."""
    items = out["people"] if out.get("status") == "per_person" else [{"label": None, **out}]
    keep = ("label", "method", "tier", "label_zh", "evidence_level", "status", "outputs", "input", "message_zh", "caveats_zh", "model_card")
    return [{k: it.get(k) for k in keep if it.get(k) is not None} for it in items]


def brief(result: Dict[str, Any]) -> Optional[str]:
    """A short plain-text digest for a model's context, or None when nothing was computed."""
    lines: List[str] = []
    for p in result["people"]:
        who = f"Person {p['label']}" if p["label"] else "The person"
        known = ", ".join(x for x in ([f"{p['age']:g} y" if isinstance(p.get("age"), (int, float)) else None, p.get("sex")]) if x)
        body = []
        for r in p["published"]:
            paper = r.get("paper") or {}
            src = " ".join(str(paper[k]) for k in ("journal", "year") if paper.get(k)) or "paper in read_method"
            if r.get("status") == "ok" and r.get("readouts"):
                vals = "; ".join(f"{k} {v['value']}{(' ' + v['unit']) if v.get('unit') else ''}" for k, v in list(r["readouts"].items())[:8])
                body.append(f"  - {r['method']} [published method, {src}]: {vals}")
        ref = p.get("reference_estimate")
        if ref:
            ro, acc = ref["readouts"], ref.get("accuracy") or {}
            line = "  - reference age estimate [fitted by this library on public data, not a published method"
            line += f"; held-out mean error {acc['mae_years']} y" if acc.get("mae_years") else ""
            line += "]: " + "; ".join(f"{k} {'-'.join(str(x) for x in v) if isinstance(v, list) else v}"
                                      for k, v in ro.items() if not isinstance(v, dict))
            if ref.get("band_probabilities"):
                line += "; band probabilities " + ", ".join(f"{b} {round(pr * 100)}%" for b, pr in ref["band_probabilities"].items())
            body.append(line)
        if body:
            lines.append(f"{who}{(' (' + known + ')') if known else ''}, {p['values_read']} values read:")
            lines.extend(body)
            if p["unmatched"]:
                lines.append(f"  - not used by any method: {', '.join(p['unmatched'][:8])} (if a name is just spelled differently, "
                             f"map it with name_map)")
    pair = result.get("pair")
    if pair and pair.get("readouts"):
        ro = pair["readouts"]
        fused = (pair.get("age_posterior") or {}).get("p_A_older_fused") is not None
        lines.append(f"Two profiles compared [age-direction vote, this library's method on published cohorts"
                     f"{'; for methylation fused with both age posteriors, weights validated on held-out series' if fused else ''}]: "
                     f"{ro.get('looks_older')} looks older (weighted share for A older {ro.get('weighted_share_for_A_older')}"
                     f"{', P(A older) ' + str(ro['p_A_older']) if ro.get('p_A_older') is not None else ''}, "
                     f"{ro.get('features_used')} features used{', low confidence' if ro.get('low_confidence') else ''}).")
        post = pair.get("age_posterior") or {}
        if post.get("status") == "ok":
            lines.append(f"  - age posteriors [library reference model on public blood series]: A {post['A']['age_estimate']} "
                         f"(90% {post['A']['interval_90'][0]}-{post['A']['interval_90'][1]}), B {post['B']['age_estimate']} "
                         f"(90% {post['B']['interval_90'][0]}-{post['B']['interval_90'][1]}); P(A older) from posteriors "
                         f"{post['p_A_older_posterior']}" + (f", fused with the vote {post['p_A_older_fused']}" if post.get("p_A_older_fused") is not None else ""))
    for m in result.get("methylation") or []:
        who = f"Methylation sample {m['label']}" if m.get("label") else "Methylation sample"
        inp = m.get("input") or {}
        if m.get("status") == "ok":
            o, card = m["outputs"], m.get("model_card") or {}
            ext = (card.get("external_validation") or {})
            lines.append(f"{who} [age posterior, fitted by this library on public whole-blood GEO series, not a published clock"
                         f"{'; corroborating evidence only' if m.get('evidence_level') == 'corroborating_only' else ''}]: "
                         f"estimate {o['age_estimate']} y, 90% interval {o['interval_90'][0]}-{o['interval_90'][1]}, "
                         f"{o['cpgs_used']} of {inp.get('cpgs_read')} CpGs used, values read as {(inp.get('scale') or {}).get('judged')}, "
                         f"{'informative' if o['informative'] else 'uninformative (interval no narrower than the prior)'}"
                         + (f", prior {o['prior_age'][0]:g}-{o['prior_age'][1]:g}" if o.get("prior_age") else "")
                         + "; band probabilities " + ", ".join(f"{b} {round(pr * 100)}%" for b, pr in o["band_probability"].items() if pr >= 0.01)
                         + (f"; external check {ext.get('summary')}" if ext.get("summary") else "") + "."
                         + ("" if o.get("prior_age") else " If the context implies an age range (pregnancy, newborn cord blood, "
                            "an elderly cohort), estimate_age with prior_age multiplies it in."))
        else:
            lines.append(f"{who}: age posterior not computed ({inp.get('cpgs_read', 0)} CpGs read, "
                         f"{inp.get('cpgs_matched', 0)} in the reference): {m.get('message_zh')}")
    if not lines:
        return None
    return ("longevity plugin: already computed from the measurements in this prompt.\n" + "\n".join(lines) + "\n"
            "Use these numbers rather than judging the values by eye or recomputing by hand. Then weigh them with what the "
            "tools did not see (history, medicines, pregnancy), say which result you relied on and its source, and say so "
            "if you set a result aside.")
