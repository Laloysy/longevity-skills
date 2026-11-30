"""data/: shared reference tables the personal harness reads.

biological_variation.json  within-person variation per marker (reference change value)
readout_noise.json         technical-replicate noise of computed readouts (epigenetic clocks)
effects.jsonl              average intervention effects from trials and meta-analyses

Both hold medical constants, so every row names its source and says whether it
was checked against that source (verified). The checks here keep the shape
honest and confirm each number appears in the quoted source text; they cannot
tell whether the source itself is right.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from . import jsonschema_lite
from .common import ROOT, SCHEMA, read_json, read_jsonl

BIOVAR = ROOT / "data" / "biological_variation.json"
EFFECTS = ROOT / "data" / "effects.jsonl"
READOUT_NOISE = ROOT / "data" / "readout_noise.json"
INTERVENTIONS = ROOT / "data" / "interventions.json"


def check_biovar() -> List[str]:
    if not BIOVAR.exists():
        return []
    schema = read_json(SCHEMA / "biological_variation.schema.json")
    data = read_json(BIOVAR)
    errors = [f"data/biological_variation.json{message}" for message in jsonschema_lite.validate(data, schema)]
    seen: Dict[str, int] = {}
    codes: Dict[str, str] = {}
    for index, row in enumerate(data.get("markers", []) if isinstance(data, dict) else []):
        if not isinstance(row, dict):
            continue
        key = row.get("key", "")
        if key in seen:
            errors.append(f"data/biological_variation.json: duplicate marker key {key}")
        seen[key] = index
        for code in row.get("loinc", []) + row.get("device_codes", []):
            if code in codes and codes[code] != key:
                errors.append(f"data/biological_variation.json: code {code} is on both {codes[code]} and {key}")
            codes[code] = key
        source = row.get("cvi_source", {}) if isinstance(row.get("cvi_source"), dict) else {}
        if "biologicalvariation.eu" in str(source.get("url", "")):
            errors.append(f"data/biological_variation.json: {key} cites the EFLM database, whose terms restrict redistribution; use a journal article")
        if row.get("verified"):
            if "doi" not in source:
                errors.append(f"data/biological_variation.json: {key} is verified but its CVI source has no DOI")
            if not source.get("quote"):
                errors.append(f"data/biological_variation.json: {key} is verified but its CVI source has no quote")
            else:
                missing = numbers_missing(source["quote"], [row.get("cvi_pct")] + list(row.get("cvi_ci_pct") or []))
                if missing:
                    errors.append(f"data/biological_variation.json: {key} quote does not contain {', '.join(str(item) for item in missing)}; copy the numbers exactly as printed")
        if "long_term_cvi_pct" in row:
            long_term = row.get("long_term_source") if isinstance(row.get("long_term_source"), dict) else {}
            if not long_term.get("doi") or not long_term.get("quote"):
                errors.append(f"data/biological_variation.json: {key} has long_term_cvi_pct but no long_term_source with a DOI and a quote")
            elif numbers_missing(long_term["quote"], [row["long_term_cvi_pct"]]):
                errors.append(f"data/biological_variation.json: {key} long_term_source quote does not contain {row['long_term_cvi_pct']}; copy the number exactly as printed")
            if "biologicalvariation.eu" in str(long_term.get("url", "")):
                errors.append(f"data/biological_variation.json: {key} long_term_source cites the EFLM database; use a journal article")
        elif "long_term_source" in row:
            errors.append(f"data/biological_variation.json: {key} has long_term_source but no long_term_cvi_pct")
    return errors


def check_readout_noise() -> List[str]:
    if not READOUT_NOISE.exists():
        return []
    where = "data/readout_noise.json"
    schema = read_json(SCHEMA / "readout_noise.schema.json")
    data = read_json(READOUT_NOISE)
    errors = [f"{where}{message}" for message in jsonschema_lite.validate(data, schema)]
    seen: Dict[str, str] = {}
    keys: List[str] = []
    for row in data.get("readouts", []) if isinstance(data, dict) else []:
        if not isinstance(row, dict):
            continue
        key = row.get("key", "")
        if key in keys:
            errors.append(f"{where}: duplicate readout key {key}")
        keys.append(key)
        for name in [key] + list(row.get("match") or []):
            if fold(name) in seen and seen[fold(name)] != key:
                errors.append(f"{where}: {name} names both {seen[fold(name)]} and {key}")
            seen[fold(name)] = key
        source = row.get("source", {}) if isinstance(row.get("source"), dict) else {}
        wanted = [row[name] for name in ("sd_abs", "icc") if isinstance(row.get(name), (int, float))]
        if not wanted:
            errors.append(f"{where}: {key} gives neither sd_abs nor icc")
        missing = numbers_missing(source.get("quote", ""), wanted)
        if missing:
            errors.append(f"{where}: {key} quote does not contain {', '.join(str(item) for item in missing)}; copy the numbers exactly as printed")
        quote = str(source.get("quote", ""))
        if "\u2026" in quote or "..." in quote:
            errors.append(f"{where}: {key} quote is cut with an ellipsis; copy one continuous span")
    return errors


def load_biovar() -> Dict[str, Any]:
    return read_json(BIOVAR) if BIOVAR.exists() else {"markers": []}


def check_effects() -> List[str]:
    if not EFFECTS.exists():
        return []
    schema = read_json(SCHEMA / "effect.schema.json")
    biovar = {row.get("key"): row for row in load_biovar().get("markers", [])}
    markers = set(biovar)
    errors: List[str] = []
    seen: Dict[str, int] = {}
    for index, row in enumerate(read_jsonl(EFFECTS), start=1):
        where = f"data/effects.jsonl:{index}"
        for message in jsonschema_lite.validate(row, schema):
            errors.append(f"{where}{message}")
        if not isinstance(row, dict):
            continue
        if row.get("id") in seen:
            errors.append(f"{where}: duplicate id {row.get('id')} (also line {seen[row['id']]})")
        seen[row.get("id")] = index
        key = row.get("marker_key")
        if key and BIOVAR.exists() and key not in markers:
            errors.append(f"{where}: marker_key {key} is not in data/biological_variation.json")
        ci = row.get("effect", {}).get("ci")
        value = row.get("effect", {}).get("value")
        if isinstance(ci, list) and len(ci) == 2 and isinstance(value, (int, float)) and not min(ci) <= value <= max(ci):
            errors.append(f"{where}: effect value {value} is outside its confidence interval {ci}")
        if row.get("verified") and row.get("verified_by") not in ("person", "quote_match"):
            errors.append(f"{where}: verified rows say who checked them (verified_by: person or quote_match)")
        missing = numbers_missing_from_quote(row)
        if missing:
            errors.append(f"{where}: the quote does not contain {', '.join(str(item) for item in missing)}; copy the numbers exactly as printed")
        quote = str(row.get("quote", ""))
        if "\u2026" in quote or "..." in quote:
            errors.append(f"{where}: the quote is cut with an ellipsis; copy one continuous span")
        names = marker_names(row, biovar.get(key) or {})
        if quote and not any(fold(item) in fold(quote) for item in names if item):
            errors.append(f"{where}: the quote never names the marker ({', '.join(item for item in names if item)}); quote the span that says which measure moved")
        if isinstance(value, (int, float)) and value < 0 and not sign_shown(quote, value):
            errors.append(f"{where}: effect {value} is negative but the quote shows neither a minus sign on it nor a word for a fall")
        if row.get("verified_by") == "person" and not (row.get("verified_by_name") and row.get("verified_on")):
            errors.append(f"{where}: a person review names the reviewer and the date (verified_by_name, verified_on)")
        if row.get("verified_by") != "person" and (row.get("verified_by_name") or row.get("verified_on")):
            errors.append(f"{where}: verified_by_name and verified_on belong to a person review (verified_by: person)")
        if "tau_pct" in row and not row.get("tau_source"):
            errors.append(f"{where}: tau_pct needs its own tau_source (doi, quote, locator)")
        if "tau_source" in row and "tau_pct" not in row:
            errors.append(f"{where}: tau_source without tau_pct")
    return errors


# "cohort_meta-analysis": a meta-analysis of observational cohorts; it never counts as randomised evidence in advise
_DESIGNS = {"rct", "meta-analysis", "cohort_meta-analysis", "cohort", "pilot", "registry", "case-control", "cross-sectional",
            "systematic review"}
_DIRECTIONS = {"benefit", "no_effect", "harm", "mixed", "surrogate_only"}
_KINDS = {"lifestyle", "supplement", "drug"}


def check_interventions() -> List[str]:
    """data/interventions.json: shape, vocabulary, every row verified against a source, thresholds shown in the quotes.

    Offline: the quotes themselves are matched against the fetched source texts by
    `python3 -m tools.reference.intervention_sources check data/interventions.json --stamp`, which writes the
    verified fields this check requires."""
    if not INTERVENTIONS.exists():
        return []
    from tools.lk import advise  # the engine's vocabulary is the one the table must use
    where = "data/interventions.json"
    data = read_json(INTERVENTIONS)
    errors: List[str] = []
    sources = data.get("sources") or {}
    for sid, src in sources.items():
        if not (src.get("doi") or src.get("url")):
            errors.append(f"{where}: source {sid} has neither doi nor url")
        if not src.get("fetch"):
            errors.append(f"{where}: source {sid} has no fetch spec, so its quotes cannot be re-checked")
        if not src.get("text_sha256"):
            errors.append(f"{where}: source {sid} was never fetched and checked (run intervention_sources check --stamp)")
    used = set()
    ids, row_ids = set(), set()
    for item in data.get("interventions") or []:
        iid = item.get("id")
        if iid in ids:
            errors.append(f"{where}: duplicate intervention {iid}")
        ids.add(iid)
        if item.get("kind") not in _KINDS:
            errors.append(f"{where}: {iid} kind {item.get('kind')!r} is not one of {sorted(_KINDS)}")
        if not item.get("names_zh") or not item.get("names_en"):
            errors.append(f"{where}: {iid} needs names_zh and names_en")
        for kind in ("human_evidence", "cautions", "monitoring"):
            for index, row in enumerate(item.get(kind) or []):
                at = f"{where}: {iid}.{kind}[{index}]"
                rows = [row] + list(row.get("also") or [])
                for r in rows:
                    used.add(r.get("source"))
                    if r.get("source") not in sources:
                        errors.append(f"{at}: source {r.get('source')!r} is not in sources")
                    if r.get("verified") is not True or r.get("verified_by") not in ("quote_match", "person"):
                        errors.append(f"{at}: not verified against its source (run intervention_sources check --stamp)")
                    quote = str(r.get("quote") or "")
                    if not quote or "..." in quote or "\u2026" in quote:
                        errors.append(f"{at}: needs one continuous quote")
                if kind == "human_evidence":
                    if str(row.get("design", "")).lower() not in _DESIGNS:
                        errors.append(f"{at}: design {row.get('design')!r} not one of {sorted(_DESIGNS)}")
                    for term in row.get("population_condition") or []:
                        if term not in advise.CONDITIONS:
                            errors.append(f"{at}: population_condition {term!r} is not in the vocabulary")
                    if row.get("direction") not in _DIRECTIONS:
                        errors.append(f"{at}: direction {row.get('direction')!r} not one of {sorted(_DIRECTIONS)}")
                if kind == "human_evidence":
                    for cond in row.get("population_when") or []:
                        why = advise.condition_problem(cond)
                        if why:
                            errors.append(f"{at}: population_when: {why}")
                    why = advise.benefit_fields_problem(row)
                    if why:
                        errors.append(f"{at}: {why}")
                    gap_ids = {c.get("id") for c in item.get("cautions") or [] if c.get("level") == "not_studied"}
                    for gid in row.get("represents") or []:
                        gap = next((c for c in item.get("cautions") or [] if c.get("id") == gid), None)
                        if gid not in gap_ids:
                            errors.append(f"{at}: represents {gid!r} is not a not_studied row of {iid}")
                        elif row.get("id") in (gap.get("limits") or []):
                            errors.append(f"{at}: represents {gid!r}, whose limits name this row")
                if kind != "cautions":
                    continue
                if row.get("level") == "not_studied":
                    known = {h.get("id") for h in item.get("human_evidence") or []}
                    limits = row.get("limits")
                    if not isinstance(limits, list) or any(x != "*" and x not in known for x in limits):
                        errors.append(f"{at}: limits must list this intervention's human_evidence ids (or '*')")
                rid = row.get("id")
                if not rid or rid in row_ids:
                    errors.append(f"{at}: caution id {rid!r} missing or duplicated")
                row_ids.add(rid)
                if row.get("level") not in advise.LEVELS:
                    errors.append(f"{at}: level {row.get('level')!r}")
                if not row.get("applies_when"):
                    errors.append(f"{at}: a caution states when it applies")
                if not row.get("reason_zh"):
                    errors.append(f"{at}: reason_zh missing")
                quotes = fold(" ".join(str(r.get("quote") or "") for r in rows))
                for cond in row.get("applies_when") or []:
                    why = advise.condition_problem(cond)
                    if why:
                        errors.append(f"{at}: {why}")
                    if cond.get("field") in advise.NUMERIC:
                        if cond.get("unit") != advise.NUMERIC[cond["field"]]:
                            errors.append(f"{at}: {cond['field']} needs unit {advise.NUMERIC[cond['field']]}")
                        printed = cond.get("printed")
                        shown = [str(printed)] if printed else [f"{cond.get('value'):g}" if isinstance(cond.get("value"), (int, float)) else ""]
                        number = re.findall(r"\d+(?:[.,]\d+)?", shown[0])
                        # a threshold with digits must show one of them; a definitional one ("pediatric" -> age < 18) its words
                        if (not number and fold(shown[0]) not in quotes) or (number and not any(n in quotes for n in number)):
                            errors.append(f"{at}: threshold {shown[0]!r} does not appear in its quotes; quote the span that prints it "
                                          "or give printed with the threshold as printed")
    for section, index, row in [("thresholds", i, r) for i, r in enumerate(data.get("thresholds") or [])] + \
            [("classifications", i, r) for i, r in enumerate(data.get("classifications") or [])]:
        at = f"{where}: {section}[{index}] {row.get('id')}"
        used.add(row.get("source"))
        for extra in row.get("also") or []:
            used.add(extra.get("source"))
            if extra.get("verified") is not True or extra.get("verified_by") not in ("quote_match", "person"):
                errors.append(f"{at}: an also quote is not verified against its source")
        if row.get("source") not in sources:
            errors.append(f"{at}: source {row.get('source')!r} is not in sources")
        if row.get("verified") is not True or row.get("verified_by") not in ("quote_match", "person"):
            errors.append(f"{at}: not verified against its source (run intervention_sources check --stamp)")
        if section == "classifications":
            if row.get("fact") not in advise.NUMERIC or not row.get("class_zh"):
                errors.append(f"{at}: a classification names a numeric fact and a class")
        elif row.get("sets") is not None:
            if not row["sets"] or any(k not in advise.BOOLEAN or not isinstance(v, bool) for k, v in row["sets"].items()):
                errors.append(f"{at}: a threshold sets only yes/no facts")
        elif row.get("condition") not in advise.CONDITIONS:
            errors.append(f"{at}: condition {row.get('condition')!r} is not in the vocabulary")
        quotes = fold(" ".join([str(row.get("quote") or "")] + [str(x.get("quote") or "") for x in row.get("also") or []]))
        for cond in row.get("when") or []:
            why = advise.condition_problem(cond)
            if why:
                errors.append(f"{at}: {why}")
            if cond.get("field") in advise.NUMERIC and cond.get("field") != "age":
                number = f"{cond.get('value'):g}" if isinstance(cond.get("value"), (int, float)) else ""
                if number not in quotes and fold(str(cond.get("printed") or "")) not in quotes:
                    errors.append(f"{at}: threshold {number!r} does not appear in its quote")
    for sid in sources:
        if sid not in used:
            errors.append(f"{where}: source {sid} is not used by any row")
    return errors


def effects_review_share() -> str:
    """One line for `lsk check`: how many effect rows a person has checked against the paper."""
    rows = [row for row in read_jsonl(EFFECTS) if isinstance(row, dict)] if EFFECTS.exists() else []
    person = sum(1 for row in rows if row.get("verified_by") == "person")
    script = sum(1 for row in rows if row.get("verified_by") == "quote_match")
    share = f"{100 * person / len(rows):.0f}%" if rows else "n/a"
    return f"data/effects.jsonl: {person} of {len(rows)} rows checked by a person ({share}), {script} by quote match only"


_DASHES = str.maketrans({"\u2212": "-", "\u2013": "-", "\u2010": "-", "\u2011": "-", "\u00b7": "."})
_FALL = re.compile(r"reduc|decreas|lower|declin|fell|fall|drop|loss|less|slow|降低|下降|减少|减慢|减轻|改善", re.I)


def fold(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).translate(_DASHES)).casefold()


def marker_names(row: Dict[str, Any], marker: Dict[str, Any]) -> List[str]:
    return [row.get("marker", ""), row.get("marker_zh", ""), marker.get("label_zh", ""), *marker.get("aliases", [])] + list(row.get("marker_terms") or [])


def sign_shown(quote: str, value: float) -> bool:
    text = fold(quote)
    digits = f"{abs(value):.10f}".rstrip("0").rstrip(".")
    if re.search(rf"-\s?{re.escape(digits)}(?:\.?0*)(?!\d)", text):
        return True
    return bool(_FALL.search(text))


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def numbers_missing(quote: str, wanted: List[Any]) -> List[float]:
    """Numbers (sign aside) that do not appear in a verbatim quote."""
    text = str(quote).replace("\u00b7", ".").replace("\u2212", "-")
    have = {float(item) for item in _NUMBER.findall(text)}
    return [abs(item) for item in wanted if isinstance(item, (int, float)) and not any(abs(abs(item) - seen) < 1e-9 for seen in have)]


def numbers_missing_from_quote(row: Dict[str, Any]) -> List[float]:
    """Effect value and interval bounds (sign aside) that do not appear in the verbatim quote."""
    effect = row.get("effect") or {}
    return numbers_missing(row.get("quote", ""), [effect.get("value")] + list(effect.get("ci") or []))
