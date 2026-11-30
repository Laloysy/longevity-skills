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

from . import aliases, clinical_v2, compare, dnam_age, panel, proteome, reference, store, transcriptome
from .library import Library, LKError
from .run import run as run_method

SCHEMA = "longevity-assess/1"
MAX_TEXT = 200_000        # lab-panel scanning limit
MAX_OMICS_TEXT = 3_000_000  # a whole transcriptome as text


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


def _lab_age_v2(lib: Library, person: Dict[str, Any], rows: List[Dict[str, Any]], bands: Any) -> Optional[Dict[str, Any]]:
    try:
        out = clinical_v2.lab_age(lib, rows, person.get("sex"), bands)
    except LKError as exc:
        return {"method": "lab-age-v2", "tier": "library_reference", "status": "input_problem", "message": str(exc)}
    return out


def _survival_v2(lib: Library, person: Dict[str, Any], rows: List[Dict[str, Any]], background: Optional[Dict[str, Any]], bands: Any):
    try:
        return clinical_v2.survival(lib, rows, person.get("age"), person.get("sex"), background, bands)
    except LKError as exc:
        return {"method": "survival-v2", "tier": "library_reference", "status": "input_problem", "message": str(exc)}


def _facts_for(payload: Dict[str, Any], label: Optional[str], single: bool) -> Dict[str, Any]:
    """Age, sex and structured background the caller gave for one person (by label, or for the only person)."""
    by = payload.get("person_facts") or {}
    if not isinstance(by, dict):
        raise LKError("person_facts must be an object {label: {age, sex, background}}", "bad_input", 3)
    facts = dict(by.get(str(label)) or by.get(str(label).upper() if label else "") or {})
    if single:
        for k in ("age", "sex", "background"):
            if payload.get(k) is not None and k not in facts:
                facts[k] = payload[k]
    return facts


def assess(lib: Library, payload: Dict[str, Any], budget_seconds: float = 30.0) -> Dict[str, Any]:
    start = time.monotonic()
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    if text is not None and len(text) > MAX_OMICS_TEXT:
        raise LKError("the text is too long to scan; pass the measurements instead", "bad_input", 3)
    long_text = text is not None and len(text) > MAX_TEXT  # only omics profiles are read from very long text
    name_map = payload.get("name_map") or {}
    if not isinstance(name_map, dict):
        raise LKError("name_map must be an object {name in the text: name the library knows}", "bad_input", 3)
    methyl = text is not None and dnam_age.looks_like_methylation(text)
    if long_text:
        people = []
    elif text is not None:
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
    v2_raw: List[Dict[str, Any]] = []
    for person in people:
        facts = _facts_for(payload, person.get("label"), len(people) == 1)
        person = dict(person)
        if facts.get("age") is not None:
            person["age"] = float(facts["age"])
        if facts.get("sex"):
            person["sex"] = facts["sex"]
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
        lab_v2 = surv_v2 = None
        if include_reference == "never":
            pass
        elif person.get("age") is None and rows:
            lab_v2 = _lab_age_v2(lib, person, rows, payload.get("bands"))
        elif person.get("age") is not None:
            surv_v2 = _survival_v2(lib, person, rows, facts.get("background"), payload.get("bands"))
        v2_raw.append({"lab": lab_v2, "surv": surv_v2})
        ref = None
        v2_ok = lab_v2 is not None and lab_v2.get("status") == "ok"
        if include_reference == "always" or (include_reference == "auto" and person.get("age") is None and not v2_ok):
            ref = _reference(lib, person, rows, payload.get("bands"))
        unmatched = [n for n in names if english.get(n) is None and reference.analyte_for(n) is None
                     and not any(n in (r.get("uses") or []) for r in listed)]
        out_people.append({"label": person["label"], "age": person.get("age"), "sex": person.get("sex"),
                           "values_read": len(rows), "published": results, "reference_estimate": ref,
                           "lab_age_v2": _strip(lab_v2), "survival_v2": _strip(surv_v2),
                           "unmatched": list(dict.fromkeys(unmatched))})
    pair, omics = None, []
    try:
        two = compare.read_two(text, payload.get("people")) if text is not None else None
        pair, two_omics = _two_profiles(lib, two, payload, methyl)
    except LKError as exc:  # a missing omics reference must not stop the lab results
        two, two_omics = None, [{"kind": "omics", "status": "error", "message": str(exc)}]
    methylation = None
    if methyl and pair is None:
        methylation = methylation_summary(dnam_age.estimate_from_payload(
            lib, {"panel_text": text, "people": payload.get("people"), "prior_age": payload.get("prior_age"), "bands": payload.get("bands")}))
    meth_ok = bool(methylation) and any(m.get("status") == "ok" for m in methylation)
    if two_omics is not None:
        omics = two_omics
    else:
        try:
            omics = _omics(lib, text, payload) if (text is not None and not methyl) else []
        except LKError as exc:
            omics = [{"kind": "omics", "status": "error", "message": str(exc)}]
    pair_v2 = None
    if len(v2_raw) == 2:
        a, b = v2_raw
        labels = [p["label"] or str(i + 1) for i, p in enumerate(out_people)]
        if all(x["lab"] and x["lab"].get("status") == "ok" for x in (a, b)):
            pa = clinical_v2.p_older(a["lab"]["distribution"]["p"], b["lab"]["distribution"]["p"])
            pair_v2 = {"method": "lab-age-v2 pairwise", "tier": "library_reference", "A": labels[0], "B": labels[1],
                       "p_A_older_than_B": round(pa, 3), "how": "from the two age distributions, taken as independent"}
        elif all(x["surv"] and x["surv"].get("status") == "ok" for x in (a, b)):
            pair_v2 = {**clinical_v2.compare_survival(a["surv"], b["surv"]), "A": labels[0], "B": labels[1]}
    computed = (any(p["published"] or p["reference_estimate"] or ok(p["lab_age_v2"]) or ok(p["survival_v2"]) for p in out_people)
                or pair or pair_v2 or meth_ok or any(x.get("status") == "ok" for x in omics))
    result = {"schema": SCHEMA, "status": "ok" if computed else "nothing_computed",
              "people": out_people, "pair": pair, "pair_v2": pair_v2, "methylation": methylation, "omics": omics, "not_run": not_run, **lib.stamp()}
    result["brief"] = brief(result)
    return result


def ok(r: Optional[Dict[str, Any]]) -> bool:
    return bool(r) and r.get("status") == "ok"


def _strip(r: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if r is None:
        return None
    r = clinical_v2.public(r)
    return r


def _pct(x: Any) -> str:
    return f"{round(float(x) * 100)}%" if isinstance(x, (int, float)) else str(x)


def _brief_v2(p: Dict[str, Any]) -> List[str]:
    lines = []
    la = p.get("lab_age_v2")
    if ok(la):
        o, acc = la["outputs"], la.get("accuracy") or {}
        lines.append(f"  - lab age v2 [fitted by this library on NHANES 2003-2016, not a published method; held-out mean error "
                     f"{acc.get('mae_years')} y with all items, 90% interval coverage {acc.get('coverage_90')}]: looks like "
                     f"{o['age_estimate']} y (90% interval {o['interval_90'][0]}-{o['interval_90'][1]}, {o['n_values_used']} values); "
                     "band probabilities " + ", ".join(f"{b} {_pct(v)}" for b, v in o["band_probability"].items()))
    elif la and la.get("status") == "abstained":
        lines.append(f"  - lab age v2: not estimated ({la.get('reason_zh')})")
    sv = p.get("survival_v2")
    if ok(sv):
        o = sv["outputs"]
        mc = sv.get("model_card") or {}
        lines.append(f"  - survival v2 [fitted by this library on NHANES 2003-2018 with death follow-up, not a published method; held-out "
                     f"C index {((mc.get('held_out_c_index') or {}).get('v2_full'))}]: alive in 5/10/15/20 y "
                     + "/".join(_pct(o["survival_probability"][k]) for k in ("5", "10", "15", "20"))
                     + " (same age and sex average " + "/".join(_pct(o["population_survival_same_age_sex"][k]) for k in ("5", "10", "15", "20")) + ")")
        lines.append("    years until death: " + ", ".join(f"{b} {_pct(v)} (x{sv['outputs']['likelihood_ratio'][b]} vs same age and sex)"
                                                      for b, v in o["band_probability"].items()))
        if not sv.get("background_used"):
            lines.append("    history, medicines and smoking were not given and were inferred from the labs; pass them as background "
                         "(conditions, medications, smoking, self_rated_health, activity_limited) to use them")
    elif sv and sv.get("status") == "abstained":
        lines.append(f"  - survival v2: not computed ({sv.get('reason_zh')})")
    return lines


def _pair_entry(got: Dict[str, Any]) -> Dict[str, Any]:
    pair = {"method": got.get("method"), "tier": "library_reference", "label_zh": got.get("label_zh"), "modality": got.get("modality"),
            "labels": got.get("labels"), "reference": got.get("reference"), "readouts": got.get("outputs"),
            "accuracy": got.get("independent_check")}
    for k in ("organage_difference", "age_posterior"):
        if got.get(k):
            pair[k] = got[k]
    return pair


def _two_profiles(lib: Library, two: Optional[Dict[str, Any]], payload: Dict[str, Any], methyl: bool):
    """(pair, omics entries) for two profiles side by side, or (None, None) when the text does not hold two omics
    profiles. Protein and methylation comparisons go to `pair`; expression to `omics` with each profile's age band."""
    if not two:
        return None, None
    if two["layout"] != "blocks":  # a table or inline pairs: only when the names are omics features, not lab items
        names = two.get("names") or list(two.get("pairs") or {})
        if len(names) < 10 or compare.omics_share(lib, names[:5000]) < 0.5:
            return None, None
    if two.get("status") == "too_many_columns":
        return None, [{"kind": "omics_pair", "status": "input_problem",
                       "message_zh": f"表格里每行有 {two['columns']} 列数值；一次只比较两份，请用 people 分别传入。"}]
    tissue, bands = payload.get("tissue"), payload.get("bands")
    modality = compare.decide_modality(lib, two, payload.get("modality"), tissue)
    if modality == "methylation" and not methyl and two["layout"] == "blocks":
        return None, None
    if modality == "transcriptomics":
        pa, pb = compare.tx_profiles(lib, two)
        if not all(p.get("kind") in ("bins", "ranked", "bins_unordered") or len(p.get("values") or {}) >= 10 for p in (pa, pb)):
            return None, None
        out = [{"kind": "transcriptome_pair", **compare.compare_two_profiles(lib, two, "transcriptomics", tissue, bands)}]
        for lab, p in zip(two["labels"], (pa, pb)):
            out.append({"kind": "transcriptome", "label": lab, **transcriptome.estimate(lib, p, tissue, bands, payload.get("value_scale"))})
        return None, out
    pairs = compare.pairs_of(lib, two, modality)
    if modality == "proteomics" and two["layout"] == "blocks":
        named = sum(1 for k in pairs if proteome.norm_name(lib, k))
        if named < 5 or named < 0.5 * len(pairs):  # e.g. two lab panels: not protein profiles
            return None, None
    got = compare.compare_two_profiles(lib, two, modality, tissue, bands)
    if got.get("status") != "ok":
        return None, ([{"kind": f"{modality}_pair", **got}] if len(pairs) >= 5 else None)
    out = []
    if modality == "proteomics":
        for i, lab in enumerate(two["labels"]):
            vals = {k: v[i] for k, v in pairs.items()}
            if len(vals) >= proteome.MIN_PROTEINS:
                out.append({"kind": "proteome", "label": lab, **proteome.protein_age(lib, vals, payload.get("protein_scale"), bands)})
    return _pair_entry(got), out


def _omics(lib: Library, text: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One expression or Olink profile found in the text (structure only)."""
    out: List[Dict[str, Any]] = []
    tissue, bands = payload.get("tissue"), payload.get("bands")
    profile = transcriptome.parse_profile(lib, text)
    prot = proteome.parse_npx(lib, text)
    n_gene = len(profile.get("values") or {})
    olink = len(prot) >= proteome.MIN_PROTEINS and len(prot) >= 0.6 * max(n_gene, 1)
    modality = payload.get("modality") or ("transcriptomics" if tissue else "proteomics" if olink else None)
    if modality != "proteomics" and profile.get("kind") in ("values", "bins", "ranked", "bins_unordered"):
        out.append({"kind": "transcriptome", "label": None, **transcriptome.estimate(lib, profile, tissue, bands, payload.get("value_scale"))})
        return out
    if modality == "proteomics" and len(prot) >= proteome.MIN_PROTEINS:
        out.append({"kind": "proteome", "label": None, **proteome.protein_age(lib, prot, payload.get("protein_scale"), bands)})
    return out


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
        body.extend(_brief_v2(p))
        if body:
            lines.append(f"{who}{(' (' + known + ')') if known else ''}, {p['values_read']} values read:")
            lines.extend(body)
            if p["unmatched"]:
                lines.append(f"  - not used by any method: {', '.join(p['unmatched'][:8])} (if a name is just spelled differently, "
                             f"map it with name_map)")
    pair = result.get("pair")
    if pair and pair.get("readouts"):
        ro = pair["readouts"]
        lab = pair.get("labels") or {"A": "A", "B": "B"}
        fused = (pair.get("age_posterior") or {}).get("p_A_older_fused") is not None
        p_a = ro.get("p_A_older")
        lines.append(f"Two {pair.get('modality') or 'omics'} profiles compared [age-direction vote, this library's method on published cohorts"
                     f"{'; for methylation fused with both age posteriors, weights validated on held-out series' if fused else ''}]: "
                     f"A = {_where(lab, 'A')}, B = {_where(lab, 'B')}. Leans to {ro.get('looks_older_label') or ro.get('looks_older')} "
                     f"looking older, confidence {ro.get('confidence')} (weighted share for A older {ro.get('weighted_share_for_A_older')}"
                     f"{', P(A older) ' + str(p_a) if p_a is not None else ''}, "
                     f"{ro.get('features_used')} features used{', few strongly age-related features' if ro.get('low_confidence') else ''}).")
        post = pair.get("age_posterior") or {}
        if post.get("status") == "ok":
            lines.append(f"  - age posteriors [library reference model on public blood series]: A {post['A']['age_estimate']} "
                         f"(90% {post['A']['interval_90'][0]}-{post['A']['interval_90'][1]}), B {post['B']['age_estimate']} "
                         f"(90% {post['B']['interval_90'][0]}-{post['B']['interval_90'][1]}); P(A older) from posteriors "
                         f"{post['p_A_older_posterior']}" + (f", fused with the vote {post['p_A_older_fused']}" if post.get("p_A_older_fused") is not None else ""))
        if pair.get("organage_difference"):
            od = pair["organage_difference"]
            lines.append(f"  - OrganAge on the difference [published model, {od.get('tier')}; non-commercial licence, research use only]: "
                         f"A minus B {od['years_a_minus_b']:+} y, P(A older) {od['p_a_older']}.")
    pv = result.get("pair_v2")
    if pv:
        if "p_A_older_than_B" in pv:
            lines.append(f"Two people compared [lab age v2]: P({pv['A']} looks older than {pv['B']}) = {pv['p_A_older_than_B']}.")
        else:
            lines.append(f"Two people compared [survival v2, from both survival curves]: P({pv['A']} survives longer from now) = "
                         f"{pv['p_A_survives_longer_from_now']}; P({pv['A']} dies at an older age) = {pv['p_A_dies_at_older_age']}.")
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
    for o in result.get("omics") or []:
        lines.extend(_omics_lines(o))
    if not lines:
        return None
    return ("longevity plugin: already computed from the measurements in this prompt.\n" + "\n".join(lines) + "\n"
            "Use these numbers rather than judging the values by eye or recomputing by hand. Then weigh them with what the "
            "tools did not see (history, medicines, pregnancy), say which result you relied on and its source, and say so "
            "if you set a result aside.")


def _where(labels: Dict[str, Any], side: str) -> str:
    where = (labels.get("where") or {}).get(side)
    return f"'{labels.get(side)}'" + (f" ({where})" if where else "")


def _omics_lines(o: Dict[str, Any]) -> List[str]:
    who = f"Profile {o['label']}" if o.get("label") else "The profile"
    kind = o.get("kind")
    if kind == "transcriptome":
        if o.get("status") == "outside_training_range":
            return [f"{who} (expression, tissue {o.get('tissue')}): outside the training range - {o.get('message_zh')} "
                    f"(reading held at the edge: {(o.get('outputs') or {}).get('age_estimate')})"]
        if o.get("status") != "ok":
            return [f"{who} (expression): not computed - {o.get('message_zh') or o.get('reason_zh') or o.get('status')}"
                    + (f" Tissues: {', '.join(o.get('tissues', [])[:70])}." if o.get("status") == "tissue_needed" else "")]
        ro, inp, card = o["outputs"], o["input"], o["model_card"]
        cv = next((v for k, v in card.items() if k.startswith("cv_")), {}) or {}
        return [f"{who} (expression, tissue {o['tissue']}, {inp.get('kind')}, model genes present {inp.get('model_genes_present')}) "
                f"[age-band model of this library trained on GTEx v10 public data, a held-out donor list excluded; "
                f"donor-grouped CV band accuracy {cv.get('band_accuracy')}, MAE {cv.get('mae_years_vs_band_midpoint')} y, pairwise {cv.get('pairwise_accuracy')}]: "
                f"age estimate {ro['age_estimate']} (90% {ro['interval_90'][0]}-{ro['interval_90'][1]}); band probabilities "
                + ", ".join(f"{b} {round(p * 100)}%" for b, p in ro["band_probability"].items())
                + (f"; {inp.get('feature')}" if str(inp.get("feature", "")).startswith("partial rank") else "")]
    if kind == "transcriptome_pair":
        line = (f"Two expression profiles [age-direction vote over non-GTEx published age effects, table '{o.get('reference_table')}'"
                f"{', across-tissue fallback, low confidence' if not o.get('tissue_specific_table', True) else ''}]: ")
        lab = o.get("labels") or {"A": "A", "B": "B"}
        line += f"A = {_where(lab, 'A')}, B = {_where(lab, 'B')}; "
        if o.get("status") == "ok":
            ro = o["outputs"]
            line += (f"leans to {ro.get('looks_older_label') or ro['looks_older']} looking older, confidence {ro.get('confidence')} "
                     f"(weighted share for A older {ro['weighted_share_for_A_older']}, {ro['features_used']} genes)")
        else:
            line += f"vote not computed - {o.get('message_zh')}"
        gm = o.get("gtex_model") or {}
        if gm.get("status") == "ok":
            line += (f"; GTEx-trained model: P(A older) {gm.get('p_a_older')}, confidence {gm.get('confidence')} "
                     f"(CV pairwise accuracy {gm.get('pairwise_check')})")
        return [line + "."]
    if kind == "proteome":
        g = o.get("scale_gate") or {}
        if o.get("status") != "ok":
            return [f"{who} (Olink): scale {g.get('scale')}; no age - {o.get('reason_zh') or o.get('message_zh')}"]
        ro, cov = o["outputs"], o["coverage"]
        corrected = o.get("tier") == "published_with_library_correction"
        return [f"{who} (Olink, scale gate: {g.get('scale')}, {cov['present']}/{cov['model_proteins']} model proteins, age sensitivity covered {cov['age_sensitivity_share']}) "
                f"[published OrganAge conventional model, Goeminne 2025 Cell Metab{'; rescaled for missing proteins by this library' if corrected else ''}; "
                f"non-commercial licence, research use only]: "
                f"age estimate {ro['age_estimate']} (90% {ro['interval_90'][0]}-{ro['interval_90'][1]}; as published {ro['published_prediction']}; "
                f"{ro['years_vs_ukb_mean_age']:+} y vs the UK Biobank mean age, the only part that counts if the batch was centred)"]
    return []
