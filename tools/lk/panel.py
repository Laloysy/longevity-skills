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
_UNIT = r"(?:[A-Za-zµμ%/^*×·0-9.\-⁰¹²³⁴⁵⁶⁷⁸⁹]+(?:\s?(?:cells|million|thousand)[A-Za-zµμ/^0-9]*)?(?:/[A-Za-zµμ0-9.^]+)?|%|‰|㎡|毫米汞柱|公斤|千克|厘米|斤|米)"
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
# The one person splitter of the engine: lab panels, omics profiles, methylation and compare all call `split_people`.
# A mark is either a keyword with a label anywhere in the text ("Participant A:", "Sample 2:", "患者甲：", "患者一：",
# "**Donor B**", "Individual A (male):", "Sample Mom:"; several on one line are fine), or, at the start of a line, a bare
# label or a relation ("A:", "乙：", "我：", "我老公：", "My wife:", "Me:"). Half- and full-width colons, Markdown bold
# and headings. Labels are kept as written (Mom, Kid, OLD); only a single ASCII letter is put in upper case.
PERSON_KEYWORDS = (r"(?:participant|patient|person|subject|individual|case|sample|donor|profile|"
                   r"患者|病人|受试者|参与者|对象|样本|供者|个体)")
_SHORT_LABEL = r"(?:[A-Za-z](?![A-Za-z0-9])|\d{1,3}(?![\d.])|[甲乙丙丁戊己庚辛]|[一二三四五六七八九十](?![十百千万]))"
# a word label ("Sample Mom:", "Donor OLD:") needs a colon, or the mark alone on its line
_WORD_LABEL = r"(?:[A-Za-z][A-Za-z0-9_\-]{1,20}|[\u4e00-\u9fff]{1,4})"
_LABEL_STOPWORDS = {"history", "information", "info", "name", "names", "id", "ids", "details", "data", "notes", "note", "summary",
                    "type", "types", "collected", "collection", "date", "dates", "age", "sex", "gender", "report", "results",
                    "result", "size", "number", "count", "group", "groups", "values", "value", "list", "level", "levels",
                    "sheet", "source", "status", "and", "or", "of", "the", "is", "was", "has", "with", "from", "at", "in",
                    "line", "processed", "received", "description", "comments", "comment", "remarks", "code", "no", "number",
                    "class", "category", "label", "labels", "tube", "volume", "quality", "storage", "site", "batch",
                    "类型", "编号", "来源", "信息", "姓名", "名称", "状态", "采集", "日期", "时间", "情况", "结果", "资料", "备注",
                    "号", "条码", "部位", "科室", "床号"}
_BOLD = r"(?:\*\*|__)?"
PERSON_MARK = re.compile(
    rf"(?<![A-Za-z]){_BOLD}[ \t]*{PERSON_KEYWORDS}[ \t]*[-_#]?[ \t]*(?:(?P<label>{_SHORT_LABEL})|(?P<word>{_WORD_LABEL}))"
    rf"[ \t]*{_BOLD}[ \t]*(?:[(（](?P<note>[^()（）\n]{{0,40}})[)）])?[ \t]*{_BOLD}[ \t]*"
    rf"(?:(?P<colon>[:：])[ \t]*{_BOLD}|(?P<eol>(?=[ \t]*(?:\n|$))))",
    re.I | re.M)
_RELATIONS_ZH = (r"我(?:的)?(?:老公|老婆|丈夫|妻子|爱人|先生|太太|爸爸|妈妈|父亲|母亲|爸|妈|哥哥|姐姐|弟弟|妹妹|儿子|女儿)|我|"
                 r"老公|老婆|丈夫|妻子|爱人|爸爸|妈妈|父亲|母亲")
_RELATIONS_EN = r"me|myself|my[ \t]+(?:husband|wife|father|mother|dad|mom|mum|partner|son|daughter|brother|sister)|husband|wife"
PERSON_LINE_MARK = re.compile(
    rf"^[ \t>#*\-•]*{_BOLD}[ \t]*(?:(?P<letter>[A-Z])(?![A-Za-z0-9])|(?P<zh>[甲乙丙丁戊])|(?P<num>\d{{1,2}})(?=[ \t]*{_BOLD}[ \t]*[:：][ \t]*{_BOLD}[ \t]*$)|"
    rf"(?P<rel>{_RELATIONS_ZH})|(?P<rel_en>{_RELATIONS_EN})(?![A-Za-z]))"
    rf"[ \t]*{_BOLD}[ \t]*(?:[(（](?P<note>[^()（）\n]{{0,40}})[)）])?[ \t]*{_BOLD}[ \t]*(?:[:：]|(?P<comma>[,，](?=[ \t]*\S)))[ \t]*{_BOLD}",
    re.M | re.I)
_LABEL_SEX = {"male": ["老公", "丈夫", "先生", "爸", "父亲", "哥哥", "弟弟", "儿子", "husband", "father", "dad", "son", "brother"],
              "female": ["老婆", "妻子", "太太", "妈", "母亲", "姐姐", "妹妹", "女儿", "wife", "mother", "mom", "mum", "daughter", "sister"]}


def norm_label(label: str) -> str:
    """A person label as written; a single ASCII letter in upper case ('a' and 'A' are the same person)."""
    s = str(label).strip()
    return s.upper() if re.fullmatch(r"[A-Za-z]", s) else s


_norm_label = norm_label  # older name


def short_label(label: str) -> str:
    """A column or inline label without its keyword ('Sample_A' -> 'A', 'donor_old' -> 'old'), case kept."""
    s = re.sub(rf"(?i)^{PERSON_KEYWORDS}[ _\-#]*", "", str(label).strip())
    return norm_label(s or str(label))


def person_marks(text: str) -> List[Tuple[int, int, str, str]]:
    """(start, end, label, note) of every person mark, in order; [] when fewer than two different people are marked.

    Keyword marks ("Participant A:") win over line marks ("A:", "我：") when they name two or more people."""
    if not isinstance(text, str):
        return []
    kw = []
    for m in PERSON_MARK.finditer(text):
        if m.group("word") is not None:
            word = m.group("word")
            alone = m.group("eol") is not None and (m.start() == 0 or text[:m.start()].rstrip(" \t*#>-").endswith("\n")
                                                     or not text[:m.start()].strip(" \t*#>-"))
            if word.casefold() in _LABEL_STOPWORDS or not (m.group("colon") or alone):
                continue
            label = word
        else:
            label = m.group("label")
        kw.append((m.start(), m.end(), norm_label(label), m.group("note") or ""))
    if len({x[2] for x in kw}) >= 2:
        return kw
    bare = []
    for m in PERSON_LINE_MARK.finditer(text):
        lab = next(m.group(g) for g in ("letter", "zh", "num", "rel", "rel_en") if m.group(g))
        if m.group("comma") and not m.group("rel"):
            continue  # "A, B and C ..." is a sentence; only a relation takes a comma ("我，男，45岁")
        if m.group("letter") and not m.group("letter").isupper():
            continue
        if m.group("letter") and aliases.analyte_any(m.group("letter")) and re.match(r"[ \t]*[-+]?\d", text[m.end():]):
            continue  # "K: 4.1 mmol/L" is potassium, not person K
        bare.append((m.start(), m.end(), norm_label(re.sub(r"[ \t]+", " ", lab)), m.group("note") or ""))
    if len({x[2] for x in bare}) >= 2:
        return bare
    return []


def split_people(text: str) -> List[Dict[str, Any]]:
    """[{label, text, offset}] in the order the people first appear; one entry with label None (offset 0) when the text
    marks fewer than two people. Text under the same label in several places is joined; offset is the first mark."""
    marks = person_marks(text)
    if not marks:
        return [{"label": None, "text": text, "offset": 0}]
    out: Dict[str, Dict[str, Any]] = {}
    for i, (a, b, lab, note) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        entry = out.setdefault(lab, {"label": lab, "parts": [], "offset": a})
        entry["parts"].append((note + "\n" if note else "") + text[b:end])
    return [{"label": e["label"], "text": "\n".join(e["parts"]), "offset": e["offset"]} for e in out.values()]


_split_people = split_people  # older name


# A feature id with a value at the start of a line: "cg00000029 0.51", "IL6\t2.3", "ABL1: -0.6"
_ID_VALUE = re.compile(r"^[ \t>*\-•]*(?P<id>cg\d{6,10}(?:_[A-Za-z]{2}\d+)?|ENSG\d{6,}(?:\.\d+)?|[A-Z][A-Z0-9]{1,12}(?:[-.][A-Z0-9]{1,6})?)"
                       r"[ \t]*[:=\t, ][ \t]*(?P<value>[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)[ \t]*$", re.M)


def conflicting_ids(text: str) -> List[Dict[str, Any]]:
    """Feature ids (CpG, gene, protein) listed more than once with different values in one person's text: usually two
    samples run together. [{id, values}]; the caller refuses and asks for `people`."""
    seen: Dict[str, List[float]] = {}
    for m in _ID_VALUE.finditer(text or ""):
        key = m.group("id")
        key = "cg" + key[2:] if key[:2].lower() == "cg" else key.upper()
        seen.setdefault(key, []).append(float(m.group("value")))
    return [{"id": k, "values": v[:4]} for k, v in seen.items() if len({round(x, 9) for x in v}) > 1]


# ---- age and sex of the person described -----------------------------------------------------------------------------
_AGE = [re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)[-\s]*(?:year|yr)s?[-\s]*old", re.I),
        re.compile(r"\bage[d]?\s*[:=：]?\s*(\d{1,3}(?:\.\d+)?)\b", re.I),
        re.compile(r"(?:年龄|年纪)\s*[:：=]?\s*(\d{1,3}(?:\.\d+)?)"),
        re.compile(r"(?<![\d.])(\d{1,3})\s*(?:周岁|岁)"),
        re.compile(r"(?:^|[\s,，;；(（])(\d{1,3})\s*(?:y/o|yo|y\.o\.)\b", re.I),
        re.compile(r"\bI(?:'|’)?m\s+(?:now\s+)?(\d{1,3})(?!\d|\.\d)(?!\s*(?:kg|kilo|lb|pound|cm|mm|m\b|ft|feet|inch|in\b|%|mg|st\b|stone|times|days?|weeks?|months?|hours?))", re.I),
        re.compile(r"\bI\s+am\s+(?:now\s+)?(\d{1,3})(?!\d|\.\d)(?!\s*(?:kg|kilo|lb|pound|cm|mm|m\b|ft|feet|inch|in\b|%|mg|st\b|stone|times|days?|weeks?|months?|hours?))", re.I),
        re.compile(r"我(?:今年|现在|目前)?\s*(\d{1,3})\s*(?:周岁|岁)"),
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
    """The person's own sex: the first self-description (性别：男, female, 女，62岁), or None."""
    found = []
    for pattern, sex in _SELF_SEX:
        for m in pattern.finditer(text):
            if _about_someone_else(text, m.start(), m.end()) and sex is not None:
                continue
            got = sex or aliases.norm_sex(m.group(1))
            if got:
                found.append((m.start(), got))
    # a relative's word (father, 妻子, son) never decides the person's own sex
    return min(found)[1] if found else None


def _label_sex(label: Optional[str]) -> Optional[str]:
    if not label:
        return None
    low = label.casefold()
    hits = {sex for sex, words in _LABEL_SEX.items() if any(w in low for w in words)}
    return hits.pop() if len(hits) == 1 else None


# ---- rows ------------------------------------------------------------------------------------------------------------
_SKIP_ITEMS = {"age", "aged", "年龄", "年纪", "year", "years", "岁"}
_NOT_ITEMS = re.compile(r"\b(?:born|birth|year|years|date|dated|sampled|collected|visit|page|tel|phone|id|no|age|aged|sex|gender|"
                        r"died|dies|death|diagnosed|i am|i'm)\b|\bat$|"
                        r"出生|年份|日期|时间|采样|电话|编号|住院号|门诊号|床号|页|年龄|年纪|性别", re.I)
_ALPHA_UNITS = {"g", "mg", "ug", "µg", "μg", "mcg", "ng", "pg", "kg", "lb", "lbs", "cm", "mm", "m", "in", "inch", "inches",
                "ft", "fl", "l", "dl", "ml", "u", "iu", "mu", "ku", "mmhg", "bpm", "mmol", "umol", "µmol", "μmol", "nmol", "pmol",
                "meq", "kat", "ukat", "µkat", "sec", "s", "min", "h", "hr", "pct", "percent", "ratio", "g/l", "kpa", "mosm",
                "st", "stone", "斤", "公斤", "千克", "厘米", "米", "毫米汞柱"}
# words that may follow a value without being its unit
_NOT_UNIT_WORDS = {"fasting", "nonfasting", "random", "serum", "plasma", "blood", "whole", "venous", "capillary", "morning",
                   "evening", "result", "results", "ref", "reference", "range", "and", "or", "with", "was", "is", "at", "on",
                   "in", "of", "the", "today", "yesterday", "repeat", "repeated", "measured", "approx", "about", "only",
                   "baseline", "after", "before", "then", "now", "previous", "prior", "last", "recent", "earlier", "later"}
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
    return _restore_names(item).strip(" \t-–—•*·.;:,，；：#>")


# Names that start with a number ("25-羟维生素D", "25(OH)D", "1,25-dihydroxyvitamin D", "2-hour glucose"): the number
# prefix is swapped for a placeholder while the row patterns run (they take a leading number for a value), then restored.
_NAME_PREFIX = re.compile(r"(?<![\w.,])(?:\d{1,2},)?\d{1,2}\s*(?:\(\s*OH\s*\)\s*-?|（\s*OH\s*）\s*-?|[-‐])\s*(?=[A-Za-z\u4e00-\u9fff])")
_PREFIXES: List[str] = []


def _protect_names(text: str) -> str:
    def sub(m: "re.Match[str]") -> str:
        _PREFIXES.append(m.group(0))
        return f"\ue000{len(_PREFIXES) - 1}\ue001".translate(_PRIVATE_DIGITS)
    # "Vitamin D, 25-hydroxy: 30 ng/mL" (name, qualifier): one name
    text = re.sub(r"(?i)\b(vitamin\s*d[23]?)\s*,\s*(25\s*-?\s*(?:hydroxy|oh))\b", r"\2 \1", text)
    return _NAME_PREFIX.sub(sub, text)


_PRIVATE_DIGITS = str.maketrans("0123456789", "\ue010\ue011\ue012\ue013\ue014\ue015\ue016\ue017\ue018\ue019")
_PUBLIC_DIGITS = str.maketrans("\ue010\ue011\ue012\ue013\ue014\ue015\ue016\ue017\ue018\ue019", "0123456789")


def _restore_names(item: str) -> str:
    def sub(m: "re.Match[str]") -> str:
        k = int(m.group(1).translate(_PUBLIC_DIGITS))
        return _PREFIXES[k].strip() if k < len(_PREFIXES) else ""
    return re.sub("\ue000([\ue010-\ue019]+)\ue001", sub, item)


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
        if u.casefold() in _NOT_UNIT_WORDS or aliases.analyte_any(u):
            return ""  # a word after the value that is not a unit ("Glucose 5.2 fasting", the next item's name)
        return u  # a word in the unit's place ("mgdl", "furlongs"): kept, so the reader reports it instead of guessing
    return u


# full-width digits, letters, point, slash, percent and space -> ASCII (the Chinese comma and colon stay: they separate)
_FULLWIDTH = {**{0xFF10 + i: 0x30 + i for i in range(10)}, **{0xFF21 + i: 0x41 + i for i in range(26)},
              **{0xFF41 + i: 0x61 + i for i in range(26)}, 0xFF0E: 0x2E, 0xFF0F: 0x2F, 0xFF05: 0x25, 0x3000: 0x20,
              0xFF0D: 0x2D, 0xFF1D: 0x3D, 0xFF3E: 0x5E}


def parse_rows(text: str) -> List[Dict[str, str]]:
    text = re.sub(r"[|｜]", "\t", text.translate(_FULLWIDTH))  # Markdown and plain-text tables: cells become tab-separated
    _PREFIXES.clear()
    text = _protect_names(text)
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
                     "age; see the result for its independent check).")
    if not lines:
        return None
    return ("longevity plugin: the prompt contains measurements that methods in the longevity library can compute from "
            "directly.\n" + "\n".join(lines) + "\n"
            "Before answering a question about these people's age, which is older, biological age, mortality or survival, "
            "kidney function or body composition, run the relevant tool (run_method with name=<method>, estimate_age, "
            "compare_age). A fitted model is more reliable than judging the values by eye. Then weigh its result together "
            "with the rest of the profile (history, medicines), cite its source and caveats, and say if you chose not to use it.")
