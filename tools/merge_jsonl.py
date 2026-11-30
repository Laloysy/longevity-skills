"""Three-way merge for JSON Lines files whose rows carry a unique `id`
(skills/longevity-evidence/data/claims.jsonl, data/effects.jsonl).

A line merge (or git's `union`) goes wrong when one side rewrites existing rows
(the label command adds `topic` and `evidence_level` to every row) while the
other appends rows: union keeps the old and the new version of a row. Merge per
id instead:

- a row only one side added or changed: take that side;
- a row both sides changed: start from ours and apply every field theirs changed
  from base (theirs adds labels, ours adds labels: both kept); where both changed
  the same field differently, ours wins;
- a row one side deleted and the other left alone: delete it; deleted on one side
  and changed on the other: keep the change.

Order: ours order, then rows only theirs has, in theirs order.

Used as a git merge driver:
    git config merge.jsonlid.driver "python3 tools/merge_jsonl.py %O %A %B"
with `<path> merge=jsonlid` in .gitattributes. Writes the result to the second
path and exits 0; exits 1 (a conflict) when a file is not JSON Lines with ids.
"""

from __future__ import annotations

import json
import sys
from typing import Dict, List, Optional, Tuple

_MISSING = object()


def load(path: str) -> Tuple[List[str], Dict[str, dict]]:
    order: List[str] = []
    rows: Dict[str, dict] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            key = row["id"]
            if key not in rows:
                order.append(key)
            rows[key] = row
    return order, rows


def combine(base: Optional[dict], ours: dict, theirs: dict) -> dict:
    out = dict(ours)
    base = base or {}
    for key in list(theirs) + [key for key in base if key not in theirs]:
        before, after = base.get(key, _MISSING), theirs.get(key, _MISSING)
        if before == after:
            continue  # theirs left this field alone
        mine = ours.get(key, _MISSING)
        if mine != before:
            continue  # ours changed it too: ours wins
        if after is _MISSING:
            out.pop(key, None)
        else:
            out[key] = after
    return out


def merge(base: Dict[str, dict], ours: Dict[str, dict], theirs: Dict[str, dict]) -> Dict[str, dict]:
    merged: Dict[str, dict] = {}
    for key in set(base) | set(ours) | set(theirs):
        b, o, t = base.get(key), ours.get(key), theirs.get(key)
        if o == t:
            row = o
        elif o == b:
            row = t
        elif t == b:
            row = o
        elif o is None or t is None:
            row = o or t
        else:
            row = combine(b, o, t)
        if row is not None:
            merged[key] = row
    return merged


def main(argv: List[str]) -> int:
    base_path, ours_path, theirs_path = argv[1:4]
    try:
        _, base = load(base_path)
        ours_order, ours = load(ours_path)
        theirs_order, theirs = load(theirs_path)
    except (ValueError, KeyError, OSError) as error:
        sys.stderr.write(f"merge_jsonl: {error}\n")
        return 1
    merged = merge(base, ours, theirs)
    order = [key for key in ours_order if key in merged] + [key for key in theirs_order if key in merged and key not in ours]
    with open(ours_path, "w", encoding="utf-8") as handle:
        for key in order:
            handle.write(json.dumps(merged[key], ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
