"""Medicine name -> survival-v2 medicine classes, from the NHANES prescription-medicine drug file (RXQ_DRUG.XPT).

The survival model was fitted with medicine classes assigned by nhanes_v2_data.DRUG_CLASSES from the Multum categories
of this same file. This writes the same assignment keyed by generic name, so a medicine written by name in a text is
classed exactly as in training. A name in the file with no modelled class is kept with an empty list: it is a
recognised prescription medicine that the model does not use by class (it still counts toward the number of medicines).

usage: python3 tools/reference/build_drug_classes.py   -> data/reference/drug_classes.json.gz
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nhanes_v2_data as nd  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "data" / "reference" / "drug_classes.json.gz"


def main() -> None:
    t = pd.read_sas(nd.RAW / "RXQ_DRUG.XPT", format="xport", encoding="latin-1")
    cols = [c for c in t.columns if c.startswith("RXDDCN")]
    names = {}
    for _, r in t.iterrows():
        name = str(r["RXDDRUG"]).strip().casefold()
        if not name or name == "nan":
            continue
        cats = [str(r[c]).strip().upper() for c in cols if isinstance(r[c], str) and r[c].strip()]
        names[name] = sorted(set(names.get(name, [])) | nd._classes_of(cats))
    doc = {"source": "NHANES RXQ_DRUG.XPT (Multum Lexicon drug file, US public domain); classes by "
                     "tools/reference/nhanes_v2_data.DRUG_CLASSES, the assignment used to fit survival v2",
           "n_names": len(names), "names": dict(sorted(names.items()))}
    with gzip.open(OUT, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    print(OUT, len(names), sum(1 for v in names.values() if v))


if __name__ == "__main__":
    main()
