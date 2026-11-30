"""Read a pasted lab panel (any language, free text) into measurement rows, per person.

Structural parsing only: it finds "name (unit) value", "name: value unit", "name value unit" and "name=value unit"
pieces, the age ("82-year-old", "age 55", "55岁") and sex of each person, and splits text that describes several
people ("Participant A:", "Participant B:", "患者甲："). Which method to run stays with the caller; `detect` lists
the methods whose required inputs the panel covers, using the same name matching as `run`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from . import aliases
from .library import Library

_NUM = r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,])|[-+]?\d+(?:[.,]\d+)?"
_UNIT = r"(?:[A-Za-zµμ%/^*×·0-9.\-⁰¹²³⁴⁵⁶⁷⁸⁹]+(?:\s?(?:cells|million|thousand)[A-Za-zµμ/^0-9]*)?(?:/[A-Za-zµμ0-9.^]+)?|%|‰|㎡)"
# what may follow a value and its unit on the same line: a separator, the end, a flag, a reference range or the next item
_AFTER = r"(?=\s*(?:[;,，；\n]|$)|\s+(?:[↑↓]|[HL]\b|[(（]?\s*[<>≤≥]?\s*\d+(?:\.\d+)?\s*[-–~～]\s*\d+(?:\.\d+)?)|\s+(?=[^\s\d.,;:+-]))"
# "Albumin (g/dL) 4.90"  /  "白细胞计数(WBC) 6.2 10^9/L": the bracket holds a unit or the item's abbreviation
_PAREN = re.compile(rf"(?P<item>[^;:\n()（）=]{{2,80}}?(?:\s*[(（][A-Za-z][^()（）]{{0,14}}[)）])?)\s*[(（](?P<unit>[^()（）]{{1,30}})[)）]\s*[:=：]?\s*"
                    rf"(?P<value>{_NUM})(?!\d)(?![.,]\d)(?:[ \t]+(?P<unit2>{_UNIT}))?")
# "Creatinine: 0.9 mg/dL", "肌酐=78 umol/L", "BMI 24.2 kg/m2", "肌酐 78 μmol/L", "身高 172 cm 体重 78 kg"
_PLAIN = re.compile(rf"(?P<item>[^\s;:,，；：=()（）\d][^;:,，；：=()（）\n]{{0,60}}?)\s*[:=：]?\s*(?<![A-Za-z0-9.])(?P<value>{_NUM})(?![\d])\s*(?P<unit>{_UNIT})?{_AFTER}")
# "血压 132/84 mmHg", "BP: 132/84", "收缩压/舒张压 132/84 mmHg"
_BP = re.compile(r"(?P<name>血压|收缩压\s*/\s*舒张压|SBP\s*/\s*DBP|systolic\s*/\s*diastolic(?:\s+blood\s+pressure)?|blood\s+pressure|\bBP)"
                 r"\s*[:：=]?\s*(?P<sbp>\d{2,3})\s*/\s*(?P<dbp>\d{2,3})\s*(?P<unit>mm\s?Hg)?", re.I)

# ---- people --------------------------------------------------------------------------------------------------------
# One pattern for every module that splits a text into people. A mark is either a keyword with a label anywhere in the
# text ("Participant A:", "Sample 2:", "患者甲：", "**Donor B**", "Individual A (male):") or, at the start of a line, a
# bare label or a relation ("A:", "乙：", "我：", "我老公：", "My wife:"). Half- and full-width colons, Markdown bold.
PERSON_KEYWORDS = r"(?:participant|patient|person|subject|individual|case|sample|donor|患者|病人|受试者|参与者|对象|样本|供者|个体)"
_LABEL = r"(?:[A-Za-z](?![A-Za-z0-9])|\d{1,2}(?!\d)|[甲乙丙丁戊]|[一二三四五](?![十百千]))"
PERSON_MARK = re.compile(
    rf"(?:(?<![A-Za-z]){PERSON_KEYWORDS}\s*(?P<label>{_LABEL})\s*(?:[(（](?P<note>[^()（）\n]{{0,30}})[)）])?\s*\**\s*(?:[:：]|(?=\s*\n)|$))",
    re.I | re.M)
_RELATIONS = ["我老公", "我老婆", "我丈夫", "我妻子", "我先生", "我太太", "我爸爸", "我妈妈", "我父亲", "我母亲", "我爸", "我妈",
              "我哥哥", "我姐姐", "我弟弟", "我妹妹", "我儿子", "我女儿", "老公", "老婆", "丈夫", "妻子", "爸爸", "妈妈", "父亲", "母亲",
              "我", "my husband", "my wife", "my father", "my mother", "my dad", "my mom", "my partner", "me", "husband", "wife"]
PERSON_LINE_MARK = re.compile(
    r"^[ \t>#*\-•]*\**\s*(?P<label>[A-Z]|[甲乙丙丁戊]|" + "|".join(re.escape(r) for r in _RELATIONS) + r")\s*\**\s*[:：]",
    re.M | re.I)
_LABEL_SEX = {"male": ["老公", "丈夫", "先生", "爸", "父亲", "哥哥", "弟弟", "儿子", "husband", "father", "dad"],
              "female": ["老婆", "妻子", "太太", "妈", "母亲", "姐姐", "妹妹", "女儿", "wife", "mother", "mom"]}


def _norm_label(label: str) -> str:
    return label.upper() if re.fullmatch(r"[A-Za-z]", label) else label.strip()


def person_marks(text: str) -> List[Tuple[int, int, str, str]]:
    """(start, end, label, note) of every person mark; keyword marks win over bare line marks when there are two or more.
    The note is what a mark carries in brackets ("Individual A (male):")."""
    kw = [(m.start(), m.end(), _norm_label(m.group("label")), m.group("note") or "") for m in PERSON_MARK.finditer(text)]
    if len({x[2] for x in kw}) >= 2:
        return kw
    bare = []
    for m in PERSON_LINE_MARK.finditer(text):
        lab = m.group("label")
        if re.fullmatch(r"[a-z]", lab):  # a bare lower-case letter is not a person label
            continue
        bare.append((m.start(), m.end(), _norm_label(lab), ""))
    if len({x[2] for x in bare}) >= 2:
        return bare
    return []


def split_people(text: str) -> List[Dict[str, Any]]:
    """[{label, text}] in the order the people first appear; one entry with label None when the text has no marks.
    Text under the same label in several places is joined."""
    marks = person_marks(text)
    if not marks:
        return [{"label": None, "text": text}]
    out: Dict[str, List[str]] = {}
    for i, (a, b, lab, note) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        out.setdefault(lab, []).append((note + "\n" if note else "") + text[b:end])
    return [{"label": lab, "text": "\n".join(parts)} for lab, parts in out.items()]


_split_people = split_people  # older name


# ---- age and sex of the person described -----------------------------------------------------------------------------
_AGE = [re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)[-\s]*(?:year|yr)s?[-\s]*old", re.I),
        re.compile(r"\bage[d]?\s*[:=：]?\s*(\d{1,3}(?:\.\d+)?)\b", re.I),
        re.compile(r"(?:年龄|年纪)\s*[:：=]?\s*(\d{1,3}(?:\.\d+)?)"),
        re.compile(r"(?<![\d.])(\d{1,3})\s*(?:周岁|岁)"),
        re.compile(r"(?:^|[\s,，;；(（])(\d{1,3})\s*(?:y/o|yo|y\.o\.)\b", re.I),
        re.compile(r"(?:\b(?:male|female|man|woman|M|F)\b|[男女](?:性)?)\s*[,，/]?\s*(\d{2,3})(?:\s*(?:years?|yrs?|y)\b|(?=\s*[,，;；。.\n]|$))", re.I)]
# words that make a clause about someone else (a relative) or about a duration, not the person's own age or sex
_OTHERS = re.compile(r"\b(?:father|mother|dad|mom|son|daughter|husband|wife|brother|sister|parent|parents|child|children|kid|kids|"
                     r"grandfather|grandmother|grandson|granddaughter|uncle|aunt|baby|sibling|friend|colleague)s?\b|"
                     r"父亲|母亲|爸爸|妈妈|儿子|女儿|丈夫|妻子|老公|老婆|哥哥|姐姐|弟弟|妹妹|孩子|孙子|孙女|爷爷|奶奶|外公|外婆|朋友|同事", re.I)
_DURATION = re.compile(r"\b(?:for|since|ago|of|history|duration|later|earlier|before|after)\b|病史|患病|史|持续|以来|已有|前", re.I)
_SELF_SEX = [(re.compile(r"(?:性别|sex|gender)\s*[:：=]?\s*(男|女|male|female|m|f)\b", re.I), None),
             (re.compile(r"\b(female|woman|girl|lady)\b", re.I), "female"),
             (re.compile(r"\b(male|man|boy|gentleman)\b", re.I), "male"),
             (re.compile(r"(?<![男女])(女)(?:性|士)?(?![儿友孩婿装])"), "female"),
             (re.compile(r"(?<![男女])(男)(?:性|士)?(?![友孩人装])"), "male")]
_REL_SEX = [(re.compile(r"\b(?:mother|mom|wife|daughter|sister)\b|我妈|妈妈|母亲|老妈|婆婆|奶奶|外婆|姥姥|妻子|老婆|姐姐|妹妹", re.I), "female"),
            (re.compile(r"\b(?:father|dad|husband|son|brother)\b|我爸|爸爸|父亲|老爸|公公|爷爷|外公|姥爷|丈夫|老公|哥哥|弟弟", re.I), "male")]
_CLAUSE_END = re.compile(r"[.;。；!?！？\n]|,\s+(?=[A-Za-z])|，")


def _about_someone_else(text: str, start: int, end: int) -> bool:
    """A relative named earlier in the same clause ("his father died at 80", "父亲 80 岁去世"), or right after the match
    ("a 10-year-old son", "10岁的儿子")."""
    clause_start = max((m.end() for m in _CLAUSE_END.finditer(text, 0, start)), default=0)
    after = text[end:end + 24]
    first_words = " ".join(after.split()[:2])
    return bool(_OTHERS.search(text[clause_start:start]) or _OTHERS.match(first_words)
                or _OTHERS.match(re.sub(r"^\s*的?", "", after)))


def _age(text: str) -> Optional[float]:
    """The person's own age: the first age-like phrase that is not about a relative and not a duration."""
    text = text.translate(_FULLWIDTH)
    found = []
    for pattern in _AGE:
        for m in pattern.finditer(text):
            value = float(m.group(1))
            if not 0 < value < 125 or _about_someone_else(text, m.start(), m.end()):
                continue
            tail = text[m.end():m.end() + 12]
            if re.match(r"\s*(?:of|ago|later|earlier|before|after|since)\b|\s*(?:前|后|以来|病史)", tail, re.I):
                continue
            found.append((m.start(), value))
    return min(found)[1] if found else None


def _sex(text: str) -> Optional[str]:
    """The person's own sex: the first self-description (性别：男, female, 女，62岁); relatives' words only as a fallback."""
    found = []
    for pattern, sex in _SELF_SEX:
        for m in pattern.finditer(text):
            if _about_someone_else(text, m.start(), m.end()) and sex is not None:
                continue
            got = sex or aliases.norm_sex(m.group(1))
            if got:
                found.append((m.start(), got))
    if found:
        return min(found)[1]
    rel = {sex for pattern, sex in _REL_SEX if pattern.search(text)}
    return rel.pop() if len(rel) == 1 else None


def _label_sex(label: Optional[str]) -> Optional[str]:
    if not label:
        return None
    low = label.casefold()
    hits = {sex for sex, words in _LABEL_SEX.items() if any(w in low for w in words)}
    return hits.pop() if len(hits) == 1 else None


# ---- rows ------------------------------------------------------------------------------------------------------------
_SKIP_ITEMS = {"age", "aged", "年龄", "年纪", "year", "years", "岁"}
_NOT_ITEMS = re.compile(r"\b(?:born|birth|year|years|date|dated|sampled|collected|visit|page|tel|phone|id|no|age|aged|sex|gender)\b|"
                        r"出生|年份|日期|时间|采样|电话|编号|住院号|门诊号|床号|页|年龄|年纪|性别", re.I)
_ALPHA_UNITS = {"g", "mg", "ug", "µg", "μg", "mcg", "ng", "pg", "kg", "lb", "lbs", "cm", "mm", "m", "in", "inch", "inches",
                "ft", "fl", "l", "dl", "ml", "u", "iu", "mu", "ku", "mmhg", "bpm", "mmol", "umol", "µmol", "μmol", "nmol", "pmol",
                "meq", "kat", "ukat", "µkat", "sec", "s", "min", "h", "hr", "pct", "percent", "ratio", "g/l", "kpa", "mosm"}
_FLAGS = {"h", "l", "high", "low", "hi", "lo", "n", "normal", "abnormal", "偏高", "偏低", "升高", "降低", "正常", "↑", "↓"}


def is_unit_text(s: str) -> bool:
    """Whether a token reads as a unit (g/dL, %, 10^9/L, fL, mmHg) rather than a name or abbreviation (WBC, NEUT%)."""
    t = s.strip()
    if not t or aliases.analyte_any(t):
        return False
    if re.fullmatch(r"[-+]?[\d.,]+", t):
        return False
    if re.search(r"[/%‰^㎡⁰¹²³⁴⁵⁶⁷⁸⁹]|\d", t):
        return True
    return t.casefold().replace(" ", "") in _ALPHA_UNITS


def _clean_item(item: str) -> str:
    item = re.sub(r"^.*?(?:blood panel|biomarkers|labs?|panel|化验|检验|生化|血常规)\s*[:：]\s*", "", item, flags=re.I)
    return item.strip(" \t-–—•*·.;:,，；：#>")


def _number_text(raw: str) -> Optional[str]:
    """The value as plain text with a decimal point ('1,050' -> '1050', '4,5' -> '4.5')."""
    try:
        value = aliases.parse_number(raw)
    except ValueError:
        return None
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", raw.strip()):
        return raw.strip()
    return str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)


def _keep_item(item: str) -> bool:
    if not item or item.casefold() in _SKIP_ITEMS or _NOT_ITEMS.search(item) or aliases.norm_sex(item):
        return False
    if not re.search(r"[A-Za-z\u4e00-\u9fff]", item):  # a name has a letter or a Chinese character
        return False
    if re.search(r"(?:^|\s)[-+]?\d+(?:\.\d+)?(?:\s|$)", item):  # a free-standing number inside: two pieces run together
        return False
    return len(item.split()) <= 7


def _unit_of_row(unit: str) -> Optional[str]:
    """The unit as printed, '' for none, or None when the token says the row is not a measurement (a bare number)."""
    u = (unit or "").strip().rstrip(".")
    if not u:
        return ""
    if re.fullmatch(r"[-+]?[\d.,]+", u):
        return None
    if u.casefold() in _FLAGS:
        return ""
    if re.fullmatch(r"[A-Za-z]+", u) and u.casefold() not in _ALPHA_UNITS:
        return ""  # a word after the value that is not a unit ("Glucose 5.2 fasting")
    return u


# full-width digits, letters, point, slash, percent and space -> ASCII (the Chinese comma and colon stay: they separate)
_FULLWIDTH = {**{0xFF10 + i: 0x30 + i for i in range(10)}, **{0xFF21 + i: 0x41 + i for i in range(26)},
              **{0xFF41 + i: 0x61 + i for i in range(26)}, 0xFF0E: 0x2E, 0xFF0F: 0x2F, 0xFF05: 0x25, 0x3000: 0x20,
              0xFF0D: 0x2D, 0xFF1D: 0x3D, 0xFF3E: 0x5E}


def parse_rows(text: str) -> List[Dict[str, str]]:
    text = re.sub(r"[|｜]", "\t", text.translate(_FULLWIDTH))  # Markdown and plain-text tables: cells become tab-separated
    rows: List[Dict[str, str]] = []
    taken: List[Tuple[int, int]] = []
    for m in _BP.finditer(text):
        zh = bool(re.search(r"[\u4e00-\u9fff]", m.group("name")))
        rows.append({"item": "收缩压" if zh else "systolic blood pressure", "value": m.group("sbp"), "unit": "mmHg"})
        rows.append({"item": "舒张压" if zh else "diastolic blood pressure", "value": m.group("dbp"), "unit": "mmHg"})
        taken.append((m.start(), m.end()))
    for m in _PAREN.finditer(text):
        if any(a <= m.start() < b for a, b in taken):
            continue
        item = _clean_item(m.group("item"))
        inner = m.group("unit").strip()
        after = (m.group("unit2") or "").strip()
        end = m.end() if after else m.end("value")
        if re.search(r"[*=]", inner) or len(inner.split()) > 2 or not is_unit_text(inner):
            # the bracket is part of the name (an abbreviation such as WBC or NEUT%); the unit, if any, follows the value
            item, unit = f"{item}({inner})", _unit_of_row(after)
        else:
            unit, end = inner, m.end("value")
        value = _number_text(m.group("value"))
        if unit is None or value is None or not _keep_item(item):
            continue
        rows.append({"item": item, "value": value, "unit": unit})
        taken.append((m.start(), end))
    rest = list(text)
    for a, b in taken:
        rest[a:b] = [" "] * (b - a)
    rest_text = re.sub(r",\s*((?:frozen |refrigerated )?(?:serum|plasma|whole blood|blood|fasting))\b", r" \1", "".join(rest), flags=re.I)
    for piece in re.split(r"[;\n；。，]|(?<!\d)\.(?=\s)", rest_text):
        for m in _PLAIN.finditer(piece):
            item = _clean_item(m.group("item"))
            if not _keep_item(item) or re.search(r"(?:\byears?\b|岁|\bold\b|taken for|months?|days?|\bat age\b|\bage at\b)",
                                                 piece[m.start():m.end()], re.I):
                continue
            unit = _unit_of_row(m.group("unit") or "")
            value = _number_text(m.group("value"))
            if unit is None or value is None:
                continue
            rows.append({"item": item, "value": value, "unit": unit})
    return rows


def parse_person(text: str, label: Optional[str] = None) -> Dict[str, Any]:
    return {"label": label, "age": _age(text), "sex": _sex(text) or _label_sex(label), "rows": parse_rows(text)}


def parse_panel(text: str) -> List[Dict[str, Any]]:
    """[{label, age, sex, rows}] — one entry per person described in the text.

    Marked parts that hold no measurement, age or sex (an answer key such as "A: 40-49 / B: 50-59") are not people;
    when fewer than two marked parts hold anything the text is read as one person."""
    people = [parse_person(p["text"], p["label"]) for p in split_people(text)]
    if len(people) > 1:
        real = [p for p in people if p["rows"] or p["age"] is not None]
        if len(real) < 2:
            return [parse_person(text)]
        people = real
    return people


def parse_people(people: Any) -> List[Dict[str, Any]]:
    """Explicit people [{label, text}] from a caller that has already split the text."""
    from .library import LKError
    if not isinstance(people, list) or not people:
        raise LKError("people must be a non-empty list of {label, text}", "bad_input", 3)
    out, seen = [], set()
    for i, p in enumerate(people):
        if not isinstance(p, dict) or not isinstance(p.get("text"), str) or not p["text"].strip():
            raise LKError(f"people[{i}] must be an object with a non-empty text", "bad_input", 3)
        label = p.get("label")
        label = str(label).strip() if label not in (None, "") else str(i + 1)
        if label in seen:
            raise LKError(f"people: label {label!r} is used twice", "bad_input", 3)
        seen.add(label)
        out.append(parse_person(p["text"], label))
    return out


def detect(lib: Library, text: str) -> Dict[str, Any]:
    """Which runnable methods a pasted panel covers, per person, with the rows the library recognised."""
    from .methods import methods  # local import: methods imports nothing from here
    people = []
    for person in parse_panel(text):
        names = [r["item"] for r in person["rows"]]
        english = {n: aliases.analyte_of(n) for n in names}
        have = names + [a for a in english.values() if a] + [lib_name for a in english.values() if a
                                                               for lib_name in aliases.ANALYTES[a]["lib"][:2]]
        if person["age"] is not None:
            have.append("age")
        if person["sex"]:
            have.append("sex")
        listed = methods(lib, have=have)["methods"] if names else []
        complete = []
        for m in listed:
            if not (m.get("complete") and m["status"] == "runnable"):
                continue
            paper = (lib.skills[m["name"]].get("paper") or {})
            outputs = [o["key"] for o in (lib.manifest(m["name"]).get("outputs") or []) if isinstance(o, dict) and o.get("key")]
            complete.append({"name": m["name"], "label_zh": m.get("label_zh"), "uses": m.get("uses_from_have", []),
                             "outputs": outputs,
                             "paper": " ".join(str(paper[k]) for k in ("journal", "year") if paper.get(k)) or None})
        from .reference import analyte_for  # local import: reference imports this module
        ref_items = sorted({a for a in (analyte_for(r["item"]) for r in person["rows"]) if a})
        people.append({"label": person["label"], "age": person["age"], "sex": person["sex"],
                       "rows": len(person["rows"]), "complete_methods": complete,
                       "age_reference_items": len(ref_items) if person["sex"] and len(ref_items) >= 3 else 0})
    from .compare import looks_pairwise_omics
    return {"people": people, "pairwise_omics": looks_pairwise_omics(text), **lib.stamp()}


def hook_context(result: Dict[str, Any]) -> Optional[str]:
    """One short paragraph for an agent host's prompt hook, or None when the text has no usable panel."""
    lines = []
    for p in result["people"]:
        who = f"Person {p['label']}" if p["label"] else "The person"
        if p.get("age_reference_items"):
            lines.append(f"- {who}: {p['age_reference_items']} routine values fit the age reference model -> MCP tool "
                         f"estimate_age gives the age these values look like, a 90% interval and age-band "
                         f"probabilities (fitted on NHANES 2011-2016, held-out mean error ~10 years; not a published method).")
        if not p["complete_methods"]:
            continue
        methods_text = "; ".join(
            f"{m['name']} [{m['paper'] or 'paper in read_method'}] -> {', '.join(m['outputs'][:8]) or 'see read_method'}"
            for m in p["complete_methods"][:6])
        lines.append(f"- {who} ({p['rows']} values read): {methods_text}.")
    if result.get("pairwise_omics"):
        lines.append("- The prompt compares two proteomic or methylation profiles -> MCP tool compare_age votes over every "
                     "protein/CpG with its direction of change with age in a published cohort (gives which looks older, not an "
                     "age; independent check about 87-89% correct on public benchmark pairs).")
    if not lines:
        return None
    return ("longevity plugin: the prompt contains measurements that methods in the longevity library can compute from "
            "directly.\n" + "\n".join(lines) + "\n"
            "Before answering a question about these people's age, which is older, biological age, mortality or survival, "
            "kidney function or body composition, run the relevant tool (run_method with name=<method>, estimate_age, "
            "compare_age). A fitted model is more reliable than judging the values by eye. Then weigh its result together "
            "with the rest of the profile (history, medicines), cite its source and caveats, and say if you chose not to use it.")
