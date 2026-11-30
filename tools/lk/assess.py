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
    pair = None
    if text is not None and (not long_text or methyl) and compare.looks_pairwise_omics(text):
        got = compare.compare_from_payload(lib, {"panel_text": text})
        if got.get("status") == "ok":
            pair = {"method": got.get("method"), "tier": "library_reference", "label_zh": got.get("label_zh"),
                    "reference": got.get("reference"), "readouts": got.get("outputs"), "accuracy": got.get("independent_check")}
            if got.get("organage_difference"):
                pair["organage_difference"] = got["organage_difference"]
            if got.get("age_posterior"):
                pair["age_posterior"] = got["age_posterior"]
    methylation = None
    if methyl and pair is None:
        methylation = methylation_summary(dnam_age.estimate_from_payload(
            lib, {"panel_text": text, "prior_age": payload.get("prior_age"), "bands": payload.get("bands")}))
    meth_ok = bool(methylation) and any(m.get("status") == "ok" for m in methylation)
    try:
        omics = _omics(lib, text, payload) if (text is not None and not methyl) else []
    except LKError as exc:  # a missing omics reference must not stop the lab results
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


def _omics(lib: Library, text: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Expression profiles and Olink profiles found in the text (structure only), one or two of them."""
    out: List[Dict[str, Any]] = []
    tissue, bands = payload.get("tissue"), payload.get("bands")
    two = transcriptome.split_two(text)
    blocks = list(two) if two else [text]
    labels = ["A", "B"] if two else [None]
    profiles = [transcriptome.parse_profile(lib, b) for b in blocks]
    prots = [proteome.parse_npx(lib, b) for b in blocks]
    n_gene = [len(p.get("values") or {}) for p in profiles]
    # an Olink panel: nearly every name with a number is an Olink assay; an expression profile: most are not
    olink = all(len(pr) >= proteome.MIN_PROTEINS and len(pr) >= 0.6 * max(ng, 1) for pr, ng in zip(prots, n_gene))
    modality = payload.get("modality") or ("transcriptomics" if tissue else "proteomics" if olink else None)
    if modality != "proteomics" and all(p.get("kind") in ("values", "bins", "ranked", "bins_unordered") for p in profiles):
        if two:
            got = compare.compare_transcriptomes(lib, profiles[0], profiles[1], tissue, bands)
            out.append({"kind": "transcriptome_pair", **got})
        for lab, p in zip(labels, profiles):
            out.append({"kind": "transcriptome", "label": lab, **transcriptome.estimate(lib, p, tissue, bands, payload.get("value_scale"))})
        return out
    if compare.looks_pairwise_omics(text):
        return out  # side-by-side (A: x, B: y) profiles are handled as `pair`
    if modality == "proteomics" and all(len(p) >= proteome.MIN_PROTEINS for p in prots):
        for lab, p in zip(labels, prots):
            out.append({"kind": "proteome", "label": lab, **proteome.protein_age(lib, p, payload.get("protein_scale"), bands)})
        if two:
            pairs = {k: (prots[0][k], prots[1][k]) for k in prots[0] if k in prots[1]}
            got = compare.compare_age(lib, pairs, "proteomics")
            rel = proteome.relative_pair(lib, prots[0], prots[1])
            out.append({"kind": "proteome_pair", **got, **({"organage_difference": rel} if rel else {})})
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
        if pair.get("organage_difference"):
            lines.append(f"  - OrganAge on the difference: A minus B {pair['organage_difference']['years_a_minus_b']:+} y, "
                         f"P(A older) {pair['organage_difference']['p_a_older']}.")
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


def _omics_lines(o: Dict[str, Any]) -> List[str]:
    who = f"Profile {o['label']}" if o.get("label") else "The profile"
    kind = o.get("kind")
    if kind == "transcriptome":
        if o.get("status") != "ok":
            return [f"{who} (expression): not computed - {o.get('message_zh') or o.get('reason_zh') or o.get('status')}"
                    + (f" Tissues: {', '.join(o.get('tissues', [])[:70])}." if o.get("status") == "tissue_needed" else "")]
        ro, inp, card = o["outputs"], o["input"], o["model_card"]
        cv = next((v for k, v in card.items() if k.startswith("cv_")), {}) or {}
        return [f"{who} (expression, tissue {o['tissue']}, {inp.get('kind')}, model genes present {inp.get('model_genes_present')}) "
                f"[GTEx-trained age-band model of this library, same source as GTEx benchmark items but test donors excluded; "
                f"donor-grouped CV band accuracy {cv.get('band_accuracy')}, MAE {cv.get('mae_years_vs_band_midpoint')} y, pairwise {cv.get('pairwise_accuracy')}]: "
                f"age estimate {ro['age_estimate']} (90% {ro['interval_90'][0]}-{ro['interval_90'][1]}); band probabilities "
                + ", ".join(f"{b} {round(p * 100)}%" for b, p in ro["band_probability"].items())
                + ("; WARNING: the model reading is far outside the GTEx training range for this tissue (wrong tissue, platform or "
                   "format?), so this result is not reliable" if inp.get("far_outside_training_range") else "")]
    if kind == "transcriptome_pair":
        line = (f"Two expression profiles [age-direction vote over non-GTEx published age effects, table '{o.get('reference_table')}'"
                f"{', across-tissue fallback, low confidence' if not o.get('tissue_specific_table', True) else ''}]: ")
        if o.get("status") == "ok":
            ro = o["outputs"]
            line += f"{ro['looks_older']} looks older (weighted share for A older {ro['weighted_share_for_A_older']}, {ro['features_used']} genes)"
        else:
            line += f"not computed - {o.get('message_zh')}"
        gm = o.get("gtex_model") or {}
        if gm.get("status") == "ok":
            line += f"; GTEx-trained model: P(A older) {gm.get('p_a_older')} (CV pairwise accuracy {gm.get('pairwise_check')})"
        return [line + "."]
    if kind == "proteome":
        g = o.get("scale_gate") or {}
        if o.get("status") != "ok":
            return [f"{who} (Olink): scale {g.get('scale')}; no age - {o.get('reason_zh') or o.get('message_zh')}"]
        ro, cov = o["outputs"], o["coverage"]
        return [f"{who} (Olink, scale gate: {g.get('scale')}, {cov['present']}/{cov['model_proteins']} model proteins, age sensitivity covered {cov['age_sensitivity_share']}) "
                f"[published OrganAge conventional model, Goeminne 2025 Cell Metab; coverage correction by this library]: "
                f"age estimate {ro['age_estimate']} (90% {ro['interval_90'][0]}-{ro['interval_90'][1]}; as published {ro['published_prediction']}; "
                f"{ro['years_vs_ukb_mean_age']:+} y vs the UK Biobank mean age, the only part that counts if the batch was centred)"]
    if kind == "proteome_pair":
        line = "Two Olink profiles"
        if o.get("status") == "ok":
            ro = o["outputs"]
            line += (f" [age-direction vote, CKB + UKB-PPP per-protein age effects]: {ro['looks_older']} looks older "
                     f"(weighted share for A older {ro['weighted_share_for_A_older']}, {ro['features_used']} proteins)")
        rel = o.get("organage_difference")
        if rel:
            line += f"; OrganAge on the difference: A minus B {rel['years_a_minus_b']:+} y, P(A older) {rel['p_a_older']}"
        return [line + "."]
    return []
