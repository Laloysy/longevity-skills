"""Who is who in a pasted omics comparison: a thin layer over the engine's one person splitter (`panel.split_people`).

It keeps the omics callers' interface: `split_people(text)` gives (label, body, offset) tuples, `two_people` puts
exactly two people in A/B order by their real labels, `relabel` adds the real labels to a two-profile result.
Standard library only.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import panel

_ORDER = {**{c: i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}, **{c: i for i, c in enumerate("甲乙丙丁戊己庚辛")}}
_ZH_NUM = {c: i + 1 for i, c in enumerate("一二三四五六七八九十")}


def split_people(text: str) -> List[Tuple[str, str, int]]:
    """(label, body, offset) for every labelled person, in order of appearance; [] when fewer than two are labelled
    or a label is marked twice (the caller then asks for `people`)."""
    marks = panel.person_marks(text) if isinstance(text, str) else []
    # a mention with nothing under it before the next mark ("A. Sample A  B. Sample B" in a list of choices above the
    # two sections) is not a section: it does not count as marking that person twice
    marks = [m for i, m in enumerate(marks) if i + 1 == len(marks) or text[m[1]:marks[i + 1][0]].strip(" \t\r\n*#>-")]
    if len(marks) < 2 or len({panel.label_key(m[2]) for m in marks}) != len(marks):
        return []
    return [(p["label"], p["text"], p["offset"]) for p in panel.split_people(text)]


def _key(label: str) -> Optional[Tuple[int, int]]:
    label = re.sub(r"^(?:患者|病人|受试者|参与者|对象|样本|供者|个体)(?=[一二三四五六七八九十]$)", "", label)
    if label in _ORDER:
        return (0, _ORDER[label])
    if label.isdigit():
        return (1, int(label))
    if label in _ZH_NUM:
        return (1, _ZH_NUM[label])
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
        found = [(panel.norm_label(p.get("label")) if p.get("label") not in (None, "") else str(i + 1), p["text"], -1)
                 for i, p in enumerate(people)]
        if len({panel.label_key(f[0]) for f in found}) != len(found):
            from .library import LKError
            raise LKError("people: a label is used twice (labels that differ only in case are the same person)", "bad_input", 3)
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
    if isinstance(o, dict) and o.get("looks_older") in ("A", "B", "either"):
        o = dict(o)
        o["looks_older_label"] = {"A": labels[0], "B": labels[1]}.get(o["looks_older"])
        if isinstance(o.get("p_A_older"), (int, float)):
            o["p_older_by_label"] = {labels[0]: o["p_A_older"], labels[1]: round(1 - o["p_A_older"], 3)}
        out["outputs"] = o
    if out.get("looks_older") in ("A", "B"):
        out["looks_older_label"] = {"A": labels[0], "B": labels[1]}.get(out["looks_older"])
    return out
