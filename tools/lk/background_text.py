"""A person's own background as written in free text -> the structured background survival v2 takes.

Reads only statements that name the person's own history, medicines, schooling and smoking:
  * history: "history of A; B", "medical history: A, B", "diagnosed with A", "既往史：A、B" (family members' history is
    not read: "family history of ...", or a clause naming a relative);
  * medicines: a list after "medications:" / "current medicines:" / "用药：" (what is in brackets after a name, such as
    how long it was taken, is dropped); the number of medicines listed is the count the model takes;
  * education: the usual survey levels (less than 9th grade ... college graduate; 小学 ... 本科);
  * smoking: current / former / never.
Nothing is guessed: a statement that is not there leaves that part unknown (the model imputes it), and "none" is read as
none only where it is written. Mapping words to model terms is left to clinical_v2.background_from.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

_SPLIT_LIST = re.compile(r"\s*(?:[;；、，]|,(?![^()（）]*[)）])|\band\b)\s*")
_PAREN = re.compile(r"\s*[(（][^()（）]*[)）]")
_FAMILY = re.compile(r"(?:family|familial|relatives?|parents?|father|mother|sibling|brother|sister)(?:'s)?\s*(?:medical\s+)?"
                     r"(?:history|hx)?\s*(?:of|:|：)?\s*$|家族史|家族|父亲|母亲|父母|兄弟|姐妹", re.I)
_NEG = re.compile(r"(?:\bno|\bdenies|\bwithout|\bnegative for|无|否认|没有)\s*(?:known\s+|significant\s+|prior\s+|past\s+)?"
                  r"(?:medical\s+)?$", re.I)

# "history of A; B" (to the end of the sentence or line) and header lists "medical history: A, B"
_END = r"(?=\.\s|\.$|[\n。]|$)"   # a list runs to the end of its sentence or line (a point inside a number does not end it)
_HISTORY = [re.compile(r"\b(?:past\s+)?(?:medical\s+)?history\s+of\s+(?!(?:the\s+)?present\s+illness)(?P<list>.+?)" + _END, re.I),
            re.compile(r"(?:^|[\n.;；。])\s*(?:past\s+)?(?:medical\s+history|conditions|diagnoses|comorbidities|chronic\s+conditions)"
                       r"\s*[:：]\s*(?P<list>.+?)" + _END, re.I),
            re.compile(r"\bdiagnosed\s+with\s+(?P<list>[^.,;\n]+)", re.I),
            re.compile(r"(?:既往史|既往病史|病史|基础疾病|慢性病)\s*[:：]\s*(?P<list>[^。\n]+)|既往(?:史)?有(?P<list2>[^。\n]+)")]
_MEDS = re.compile(r"(?:^|[\n.;；。])\s*(?:current\s+|prescription\s+|regular\s+|daily\s+)?(?:medications?|medicines?|meds|drugs|"
                   r"用药|服药|药物|长期用药|目前用药)(?:\s+(?:taken|used|list))?\s*[:：]\s*(?P<list>.+?)" + _END, re.I)
_NO_HISTORY = re.compile(r"\b(?:no|denies|without)\s+(?:significant\s+|known\s+|relevant\s+|prior\s+|past\s+)*(?:medical\s+)?"
                         r"(?:history|illnesses|conditions|comorbidities)\b(?!\s+of)|无(?:特殊)?(?:既往)?病史|既往体健", re.I)
_EDUCATION = [(re.compile(r"less\s+than\s+(?:the\s+)?9th\s+grade|below\s+9th\s+grade|no\s+schooling|小学|文盲", re.I), "less_than_9th_grade"),
              (re.compile(r"9\s*[-–]\s*11th\s+grade|some\s+high\s+school|初中", re.I), "9_11th_grade"),
              (re.compile(r"high\s+school\s+(?:graduate|diploma)|\bGED\b|高中|中专", re.I), "high_school"),
              (re.compile(r"some\s+college|associate(?:'s)?\s+degree|\bAA\s+degree|大专", re.I), "some_college"),
              (re.compile(r"college\s+graduate|bachelor|master(?:'s)?\s+degree|doctoral|graduate\s+degree|本科|研究生|硕士|博士", re.I),
               "college_graduate")]
_SMOKING = [(re.compile(r"\b(?:former|ex[- ]?|past|quit)\s*smok|\bquit\s+smoking|已戒烟|戒烟", re.I), "former"),
            (re.compile(r"\bnever\s+smok|\bnon[- ]?smoker|\bdoes\s+not\s+smoke|不吸烟|从不吸烟|不抽烟", re.I), "never"),
            (re.compile(r"\bcurrent(?:ly)?\s+smok|\bsmokes\b|\bsmoker\b|吸烟者|现在吸烟|每天吸烟", re.I), "current")]


def _items(text: str) -> List[str]:
    """A written list -> its entries, with bracketed remarks dropped."""
    text = _PAREN.sub("", text)
    return [w.strip(" .。:：-") for w in _SPLIT_LIST.split(text) if w and w.strip(" .。:：-")]


def _med_items(text: str) -> List[str]:
    """Medicines: entries are separated by commas (or 、，); a semicolon inside an entry joins the ingredients of one
    combined product, unless the list has no commas at all (then semicolons separate medicines)."""
    text = _PAREN.sub("", text)
    sep = r"[,，、]" if re.search(r"[,，、]", text) else r"[;；,，、]"
    out = []
    for w in re.split(sep, text):
        w = re.split(r"\s+(?=\d)", w.strip(), maxsplit=1)[0]   # the dose and schedule after a name ("metformin 500 mg bid")
        w = w.strip(" .。:：-")
        if w:
            out.append(w)
    return out


def _is_others(text: str, start: int) -> bool:
    from . import panel   # local import: panel imports this module
    before = text[max(0, start - 40):start]
    clause = re.split(r"[.;\n。；]", before)[-1]
    return bool(_FAMILY.search(clause) or panel._OTHERS.search(clause))


def read_background(text: str) -> Optional[Dict[str, Any]]:
    """{conditions, medications, rx_count, education, smoking} for what the text states (keys absent when not stated),
    or None when it states none of them."""
    if not text:
        return None
    out: Dict[str, Any] = {}
    conds: List[str] = []
    said_none = False
    for pat in _HISTORY:
        for m in pat.finditer(text):
            if _is_others(text, m.start()):
                continue
            words = _items(m.group("list") if m.group("list") is not None else m.group("list2"))
            if _NEG.search(text[max(0, m.start() - 24):m.start()]):
                said_none = said_none or not words or all(w.casefold() in ("none", "无") for w in words)
                continue
            conds += [w for w in words if not _FAMILY.search(w + " history")]
    if not conds:
        said_none = said_none or any(not _is_others(text, m.start()) for m in _NO_HISTORY.finditer(text))
    if conds:
        out["conditions"] = list(dict.fromkeys(conds))
    elif said_none:
        out["conditions"] = ["none"]
    for m in _MEDS.finditer(text):
        if _is_others(text, m.start()):
            continue
        meds = _med_items(m.group("list"))
        if not meds:
            continue
        out.setdefault("medications", [])
        out["medications"] += meds
    if "medications" in out:
        from . import aliases
        real = [w for w in out["medications"] if not aliases.is_none_word(w)]
        out["medications"] = list(dict.fromkeys(real)) or ["none"]
        out["rx_count"] = len(dict.fromkeys(w.casefold() for w in real))
    for pat, level in _EDUCATION:
        m = pat.search(text)
        if m and not _is_others(text, m.start()):
            out["education"] = level
            break
    for pat, status in _SMOKING:
        m = pat.search(text)
        if m and not _is_others(text, m.start()):
            out["smoking"] = status
            break
    return out or None
