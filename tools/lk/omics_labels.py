"""Who is who in a pasted omics comparison: labelled people, labelled columns, labelled inline pairs (structure only).

One function finds the people in a text (`split_people`); one puts two of them in A/B order by their real labels
(`order_two`). The lab-panel parser has its own person splitter; both follow the same rule list and the shared one
is meant to replace `split_people` when the two are merged, so keep the signature:

    split_people(text) -> list of (label, body, start offset) in the order they appear, or [] when none

Headers recognised at the start of a line, with an optional Markdown bold/heading prefix, an optional
"(note)" after the label and a half- or full-width colon (a header alone on its line needs no colon):
  Participant / Individual / Person / Sample / Subject / Donor / Patient / Profile / 患者 / 样本 / 受试者 / 参与者 / 个体
  followed by a label (A, B, 1, 2, 甲, 乙 ...); bare A: / B: / 甲: / 乙:; 我 / 我老公 / 我爸 and similar.
Standard library only.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

_WORDS = (r"participant|individual|person|sample|subject|donor|patient|profile|case|"
          r"患者|样本|受试者|参与者|个体|病人")
_LABEL = r"[A-Za-z]|\d{1,2}|[甲乙丙丁]"
_KIN = r"我(?:的)?(?:老公|老婆|丈夫|妻子|爱人|先生|太太|爸爸|妈妈|父亲|母亲|爸|妈|哥哥|姐姐|弟弟|妹妹|儿子|女儿)|我"
_B = r"(?:\*\*|__)?"
_HEADER = re.compile(
    rf"(?im)^[ \t]*(?:#{{1,6}}[ \t]*)?(?:[-*>][ \t]+)?{_B}[ \t]*"
    rf"(?:(?:{_WORDS})[ \t]*[-_#]?[ \t]*(?P<l1>{_LABEL})(?![A-Za-z0-9])|(?P<l2>[A-D甲乙])(?![A-Za-z0-9])|(?P<l3>{_KIN}))"
    rf"[ \t]*{_B}[ \t]*(?:[(（][^)）\n]{{0,40}}[)）])?[ \t]*{_B}[ \t]*(?:(?P<colon>[:：])|(?P<comma>[,，])|(?=[ \t]*$))[ \t]*{_B}")
_ORDER = {**{c: i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}, **{c: i for i, c in enumerate("甲乙丙丁")}}


def _label(m: "re.Match[str]") -> Optional[str]:
    if m.group("l1"):
        return m.group("l1").upper()
    if m.group("l2"):
        # a bare letter needs a colon and a body: "A:" at the start of a line
        return m.group("l2").upper() if m.group("colon") else None
    return m.group("l3") if (m.group("colon") or m.group("comma")) else None


def split_people(text: str) -> List[Tuple[str, str, int]]:
    """(label, body, offset) for every labelled person, in order of appearance; [] when fewer than two are labelled
    or a label repeats (the caller then asks for `people`)."""
    if not isinstance(text, str):
        return []
    marks = [(m, _label(m)) for m in _HEADER.finditer(text)]
    marks = [(m, lab) for m, lab in marks if lab]
    if len(marks) < 2 or len({lab for _, lab in marks}) != len(marks):
        return []
    out = []
    for i, (m, lab) in enumerate(marks):
        end = marks[i + 1][0].start() if i + 1 < len(marks) else len(text)
        out.append((lab, text[m.end():end], m.start()))
    return out


def _key(label: str) -> Optional[Tuple[int, int]]:
    if label in _ORDER:
        return (0, _ORDER[label])
    if label.isdigit():
        return (1, int(label))
    return None


def order_two(labels: Sequence[str]) -> List[int]:
    """Positions of the two labels in A, B order: by the labels themselves when both are letters, numbers or 甲乙,
    otherwise in order of appearance."""
    ka, kb = _key(labels[0]), _key(labels[1])
    if ka is not None and kb is not None and ka[0] == kb[0] and ka != kb:
        return [0, 1] if ka < kb else [1, 0]
    return [0, 1]


def two_people(text: str, people: Any = None) -> Optional[Dict[str, Any]]:
    """Exactly two labelled people, in A/B order: {'labels': [la, lb], 'texts': [ta, tb], 'where': {...}}.
    `people` ([{label, text}, ...]) from the caller wins over the text."""
    if people is not None:
        if not isinstance(people, list) or not all(isinstance(p, dict) and isinstance(p.get("text"), str) for p in people):
            from .library import LKError
            raise LKError("people must be a list of {label, text}", "bad_input", 3)
        found = [(str(p.get("label") or i + 1), p["text"], -1) for i, p in enumerate(people)]
        source = "people (given by the caller)"
    else:
        found = split_people(text)
        source = "labelled sections of the text"
    if len(found) != 2:
        return None
    idx = order_two([found[0][0], found[1][0]])
    a, b = found[idx[0]], found[idx[1]]
    where = {"A": _where(a, idx[0], source), "B": _where(b, idx[1], source)}
    return {"labels": [a[0], b[0]], "texts": [a[1], b[1]], "where": where}


def _where(item: Tuple[str, str, int], position: int, source: str) -> str:
    return f"{source}: '{item[0]}', section {position + 1} in the text"


def order_labelled_pair(la: str, lb: str) -> bool:
    """True when two inline labels (e.g. 'B: 0.3, A: 0.5') must be swapped to put them in A, B order."""
    return order_two([la, lb]) == [1, 0]


def relabel(out: Dict[str, Any], labels: Sequence[str], where: Any = None) -> Dict[str, Any]:
    """Add the real labels to a two-profile result: which text belongs to A and B, and the label that looks older."""
    out = dict(out)
    out["labels"] = {"A": labels[0], "B": labels[1], **({"where": where} if where else {})}
    o = out.get("outputs")
    if isinstance(o, dict) and o.get("looks_older") in ("A", "B"):
        o = dict(o)
        o["looks_older_label"] = labels[0] if o["looks_older"] == "A" else labels[1]
        if isinstance(o.get("p_A_older"), (int, float)):
            o["p_older_by_label"] = {labels[0]: o["p_A_older"], labels[1]: round(1 - o["p_A_older"], 3)}
        out["outputs"] = o
    if out.get("looks_older") in ("A", "B"):
        out["looks_older_label"] = labels[0] if out["looks_older"] == "A" else labels[1]
    return out
