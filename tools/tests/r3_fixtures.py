"""Inputs of the third review round (H1), rebuilt from the shipped reference tables exactly as the review scripts built
them (same seeds, same CpG choice, same lab text). Self-made values only; no benchmark text."""

import gzip
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import dnam_age  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
LAB = ("Albumin 45 g/L\nCreatinine 80 umol/L\nGlucose 5.2 mmol/L\nCRP 1.2 mg/L\nWBC 6 10^9/L\nMCV 90 fL\nRDW 13 %\n"
       "ALP 70 U/L\nLymphocyte % 30 %")
LAB_ZH = ("白蛋白 45 g/L\n肌酐 80 umol/L\n葡萄糖 5.2 mmol/L\nC反应蛋白 1.2 mg/L\n白细胞计数 6 10^9/L\n平均红细胞体积 90 fL\n"
          "红细胞分布宽度 13 %\n碱性磷酸酶 70 U/L\n淋巴细胞百分比 30 %")

_PARAMS = {}


def params():
    if not _PARAMS:
        meta = dnam_age.load_meta(LIB)
        with gzip.open(ROOT / meta["parameters"]["file"], "rt") as fh:
            next(fh)
            for line in fh:
                c, _, rest = line.partition(",")
                _PARAMS[c] = [float(x) for x in rest.split(",")]
    return _PARAMS


def top():
    p = params()
    return sorted(p, key=lambda c: -p[c][-1])


def sample(cpgs, age, rng, noise=0.5):
    """Beta values drawn from the reference curve of each CpG at `age` (noise in residual SDs)."""
    meta = dnam_age.load_meta(LIB)
    k = len(meta["knots"]) + 2
    out = {}
    for c in cpgs:
        v = params()[c]
        m = sum(x * y for x, y in zip(v[:k], dnam_age.basis(age, meta["knots"]))) + rng.gauss(0, v[k] * noise)
        out[c] = 2 ** m / (1 + 2 ** m)
    return out


def young_old():
    """The review's pair: 150 of the 5000 most informative CpGs (random.Random(2)), a 30- and a 70-year-old."""
    rng = random.Random(2)
    cp = rng.sample(top()[:5000], 150)
    young = sample(cp, 30, rng)
    old = sample(cp, 70, rng)
    return cp, young, old


def block(vals, fmt=lambda v: f"{v:.3f}"):
    return "\n".join(f"{c} {fmt(v)}" for c, v in vals.items())


def m_value(v):
    return math.log2(v / (1 - v))
