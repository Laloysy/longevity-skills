"""Age band from one bulk RNA-seq profile, and which of two profiles looks older (a reference model of this library).

Model: data/reference/gtex_tx_age_models.json.gz, fitted by tools/reference/fit_gtex_age.py on GTEx v10 public gene
TPM with every sample of a held-out donor list removed (the list is kept outside the repository). Same source,
different individuals: the model card says so (`same_source_different_individuals`).

Inputs (structure only; nothing is read from the wording around the data):
  values   gene -> expression (TPM, log TPM or any monotone scale; only the order within the sample is used when the
           profile covers most of the tissue's expressed genes)
  bins     genes grouped into expression bins, ordered from highest to lowest
  ranked   an ordered list of genes by expression (first = highest)
There is one model per tissue, fitted on complete profiles. Any input becomes a percentile interval per given gene
(a point for complete values, a rank interval, a group's span when group sizes are stated: `counted_intervals`); the
model predicts age from whatever subset of its genes is given (`fg_read`), and a head-of-order list, where absence is
informative, is read by tempered per-gene likelihoods (`nb_read`). There are no models made for an input shape.
The tissue is given by the caller; the engine never guesses it. Standard library only.
"""

from __future__ import annotations

import bisect
import gzip
import json
import math
import operator
import re
from typing import Any, Dict, List, Optional, Tuple

from . import reference, store
from .library import Library, LKError

MODEL_FILE = "data/reference/gtex_tx_age_models.json.gz"
VALID_FILE = "data/reference/gtex_tx_age_validation.json"
MIX_FILE = "data/reference/gtex_tx_band_mix_check.json"   # cross-validation of band probabilities with the real band mix
ALIAS_FILE = "data/reference/gene_aliases.json.gz"
GTEX_BANDS = [("20-29", 20, 30), ("30-39", 30, 40), ("40-49", 40, 50), ("50-59", 50, 60), ("60-69", 60, 70), ("70-79", 70, 80)]
_CACHE: Dict[str, Any] = {}
NO_SKILL = 0.55  # a partial input form whose donor-grouped CV pairwise accuracy is below this gives no age (chance is 0.5)
# A partial gene set is checked in the cross-validation only with half of the genes missing at random: with fewer than
# half of the model genes present there is no validated accuracy (the missing ones enter at their training mean and pull
# the reading to the middle), so no age is given.
MIN_MODEL_GENE_SHARE = 0.5
# A profile in which this share of the given genes or more carry one and the same value (all zero, all 1, a constant
# filled in) has no within-sample order to read.
FLAT_SHARE = 0.9
# A complete profile whose genes do not co-vary like the tissue's GTEx samples (z' Sigma^-1 z per gene, about 1 for such a
# sample) gives no age above this: ten times the expected value (a random or wrong-tissue profile is far above it).
MISFIT_MAX = 10.0
TRAIN_AGE = (20, 80)  # GTEx donors: 20-79 years
_NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
_SYM = r"[A-Za-z][A-Za-z0-9]*(?:[-.][A-Za-z0-9]+)*"

# Names a caller may use for a tissue -> model key. Broad GTEx tissue types map to the pooled model of their sites.
TISSUE_NAMES = {
    "blood": "whole_blood", "whole blood": "whole_blood", "peripheral blood": "whole_blood",
    "muscle": "muscle_skeletal", "skeletal muscle": "muscle_skeletal", "muscle - skeletal": "muscle_skeletal",
    "adipose tissue": "adipose", "fat": "adipose", "blood vessel": "artery", "arteries": "artery",
    "skin": "skin", "brain": "brain", "colon": "colon", "esophagus": "esophagus", "heart": "heart", "kidney": "kidney",
    "cervix uteri": "cervix", "cervix": "cervix", "salivary gland": "minor_salivary_gland",
    "small intestine": "small_intestine_terminal_ileum", "breast": "breast_mammary_tissue",
    "nerve": "nerve_tibial", "lcl": "cells_ebv-transformed_lymphocytes", "lymphoblastoid cell line": "cells_ebv-transformed_lymphocytes",
    "ebv-transformed lymphocytes": "cells_ebv-transformed_lymphocytes", "fibroblasts": "cells_cultured_fibroblasts",
    "cultured fibroblasts": "cells_cultured_fibroblasts", "adrenal": "adrenal_gland",
}


def _load(lib: Library, rel: str) -> Any:
    key = f"{lib.root}:{rel}"
    if key not in _CACHE:
        path = lib.root / rel
        if not path.is_file():
            raise LKError(f"reference {rel} is missing from this library", "library_broken")
        opener = gzip.open if rel.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8") as fh:
            _CACHE[key] = json.load(fh)
    return _CACHE[key]


def models(lib: Library) -> Dict[str, Any]:
    return _load(lib, MODEL_FILE)


def validation(lib: Library) -> Dict[str, Any]:
    return _load(lib, VALID_FILE)


def _fold(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).casefold()).strip()


def resolve_tissue(lib: Library, tissue: Optional[str]) -> Tuple[Optional[str], List[str]]:
    """model key for a caller's tissue name, and the list of keys this library has."""
    keys = sorted(models(lib)["models"])
    if not tissue:
        return None, keys
    f = _fold(tissue)
    by_fold = {_fold(k): k for k in keys}
    if f in by_fold:
        return by_fold[f], keys
    named = TISSUE_NAMES.get(f) or TISSUE_NAMES.get(f.replace(" tissue", ""))
    if named in keys:
        return named, keys
    for k in keys:  # GTEx site names, e.g. "Skin - Sun Exposed (Lower leg)" -> skin_sun_exposed_lower_leg
        if _fold(k) == f.replace("  ", " "):
            return k, keys
    return None, keys


class Genes:
    """Recognise gene symbols: approved symbols the references use, HGNC aliases, MT- spellings."""

    def __init__(self, lib: Library):
        doc = _load(lib, ALIAS_FILE)
        self.symbols = {s.upper(): s for s in doc["symbols"]}
        self.aliases = doc["aliases"]

    def norm(self, token: str) -> Optional[str]:
        u = token.strip().upper()
        if u in self.symbols:
            return self.symbols[u]
        return self.aliases.get(u)

    def in_context(self, tokens: Any) -> "Genes":
        """The same normaliser, plus the mitochondrial short names that are ambiguous on their own (COX1, COX2, ND1, ...)
        when the profile already spells at least two other mitochondrial genes the short way (ND4, ATP6, CYTB, ...)."""
        toks = re.findall(r"[A-Za-z][A-Za-z0-9]*", tokens) if isinstance(tokens, str) else [str(t) for t in tokens]
        short = {t.upper() for t in toks if not t.upper().startswith("MT") and str(self.norm(t) or "").startswith("MT-")}
        if len(short) < 2:
            return self
        ctx = _MtGenes.__new__(_MtGenes)
        ctx.symbols, ctx.aliases = self.symbols, self.aliases
        return ctx


MT_SHORT_AMBIGUOUS = {"COX1": "MT-CO1", "COX2": "MT-CO2", "CO1": "MT-CO1", "ND1": "MT-ND1", "RNR1": "MT-RNR1", "RNR2": "MT-RNR2"}


class _MtGenes(Genes):
    def norm(self, token: str) -> Optional[str]:
        got = Genes.norm(self, token)
        return got if got else MT_SHORT_AMBIGUOUS.get(token.strip().upper())


def genes(lib: Library) -> Genes:
    key = f"{lib.root}:genes"
    if key not in _CACHE:
        _CACHE[key] = Genes(lib)
    return _CACHE[key]


# ---------------------------------------------------------------- parsing (structure only)

_BIN_WORDS = [(r"\b(?:highest|very high|top|most)\b|最高|最多", 3.0), (r"\bhigh(?:er|ly)?\b|高", 2.0),
              (r"\b(?:medium|moderate|mid(?:dle)?|intermediate)\b|中", 1.0),
              (r"\b(?:lowest|very low|bottom|least)\b|最低|最少", -1.0), (r"\blow(?:er)?\b|低", 0.0)]
_LEVEL_UNITS = re.compile(r"\b(?:tpm|fpkm|rpkm|cpm|counts?|expression|log2?|nTPM)\b|表达量", re.I)


def _bin_word(label: str) -> Optional[float]:
    for pat, v in _BIN_WORDS:
        if re.search(pat, label, re.I):
            return v
    return None


_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|–|—|to|~)\s*(\d+(?:\.\d+)?)")  # unsigned: '1-100' is a range, not 1 and -100
_DECIMAL_RANGE = re.compile(r"\d+\.\d+\s*(?:-|–|—|to|~)\s*\d+\.\d+")


def _bin_number(label: str) -> Optional[float]:
    """The number a bin label stands for: the midpoint of a range when the label has one ('1046 genes (5.70-6.49)' is
    6.1: a count of genes in front of the range is not the level), otherwise the first one or two numbers."""
    r = _RANGE.search(label)
    if r:
        return (float(r.group(1)) + float(r.group(2))) / 2
    m = re.findall(r"\d+(?:\.\d+)?", label)
    if not m:
        return None
    nums = [float(x) for x in m[:2]]
    return sum(nums) / len(nums)


def order_bins(labels: List[str]) -> Optional[List[float]]:
    """A level per bin label (higher = more expressed), or None when the order cannot be told.

    Words decide (highest / top / high / medium / low / lowest / bottom and Chinese equivalents). Labels with only
    numbers are ordered by the bins that carry a word ('Bin 1 (highest)' ... 'Bin 5 (lowest)': smaller number = higher),
    or, when the labels name an expression unit (TPM, FPKM, counts ...), by the number itself. Numbers alone ('Rank
    1-100', 'Group 2') could run either way and are left unordered; ranges with decimals ('0.69-4.69') are value
    ranges and are ordered by their midpoints."""
    words = [_bin_word(x) for x in labels]
    nums = [_bin_number(x) for x in labels]
    if all(w is not None for w in words) and len(set(words)) == len(words):
        return words
    if all(n is not None for n in nums) and len(set(nums)) == len(nums):
        anchors = [(n, w) for n, w in zip(nums, words) if w is not None]
        if anchors:
            hi = max(anchors, key=lambda x: x[1])
            lo = min(anchors, key=lambda x: x[1])
            if hi[1] != lo[1] and hi[0] != lo[0]:
                sign = 1.0 if hi[0] > lo[0] else -1.0
            elif hi[1] >= 2.0 and hi[0] in (min(nums), max(nums)):  # one anchor at the top
                sign = 1.0 if hi[0] == max(nums) else -1.0
            elif lo[1] <= 0.0 and lo[0] in (min(nums), max(nums)):  # one anchor at the bottom
                sign = 1.0 if lo[0] == min(nums) else -1.0
            else:
                return None
            levels = [sign * n for n in nums]
            # every word must agree with the order the numbers give
            if all((wa - wb) * (la - lb) >= 0 for (wa, la) in zip(words, levels) for (wb, lb) in zip(words, levels)
                   if wa is not None and wb is not None):
                return levels
            return None
        # an expression unit in every label, or value ranges with decimals in every label ('(5.70-6.49)'): ranks, group
        # numbers and counts are whole numbers, so decimal ranges are levels and a larger number is a higher level
        if all(_LEVEL_UNITS.search(x) for x in labels) or all(_DECIMAL_RANGE.search(x) for x in labels):
            return nums
    return None


_NOT_DETECTED = re.compile(r"(?:not detected|undetected|not expressed|no expression|zero|absent|未检出|未检测到)", re.I)


def _group_levels(bins: List[Tuple[str, List[str], Optional[int], Optional[Dict[str, float]]]]) -> Optional[List[float]]:
    """A level per group from its content when every group has one on a common scale: the median of its values, or the
    midpoint of a decimal value range in its label ('(5.70-6.49)'). None otherwise (labels decide, `order_bins`)."""
    lv: List[float] = []
    for label, _genes, _count, vals in bins:
        if vals:
            xs = sorted(vals.values())
            lv.append(xs[len(xs) // 2])
        elif _DECIMAL_RANGE.search(label):
            r = _RANGE.search(label)
            lv.append((float(r.group(1)) + float(r.group(2))) / 2)
        else:
            return None
    return lv if len(set(lv)) == len(lv) and any(b[3] for b in bins) else None


def parse_profile(lib: Library, text: str) -> Dict[str, Any]:
    """One profile from text: {'kind': 'values'|'bins'|'ranked'|None, ...}."""
    g = genes(lib).in_context(text)
    # bins: "<label>: GENE, GENE, GENE ..." lines with at least 3 genes and no number after each gene, or a group of
    # "GENE (value)" items. A label may state the group's size ("1046 genes ..."), a list may end in "(+846 more)", and a
    # line "N genes: not detected" gives the number of genes below every group.
    bins: List[Tuple[str, List[str], Optional[int], Optional[Dict[str, float]]]] = []
    below: Optional[int] = None
    for line in re.split(r"[\n;|]+", text):
        m = re.match(r"^\s*([^:：]{1,60})[:：]\s*(.+)$", line)
        if not m:
            continue
        label, body = m.group(1).strip(), m.group(2).strip()
        cm = re.search(r"(\d[\d,]*)\s*genes?\b", label, re.I)
        count = int(cm.group(1).replace(",", "")) if cm else None
        if count is not None and _NOT_DETECTED.fullmatch(body.strip(" .")):
            below = count
            continue
        more = re.search(r"\(\s*\+\s*(\d[\d,]*)\s*more\s*\)\s*$", body, re.I)
        if more:
            body = body[:more.start()]
        valued = re.findall(rf"({_SYM})\s*\(\s*({_NUM})\s*\)", body)
        toks = [t for t in re.split(r"[,，\s]+", body) if t]
        if len(valued) >= 3 and len(valued) >= 0.6 * len(re.split(r"[,，]+", body)):
            vals = {}
            for sym, num in valued:
                n = g.norm(sym)
                if n and n not in vals:
                    vals[n] = float(num)
            if len(vals) >= 3:
                bins.append((label, list(vals), len(vals) if count is None and not more else count, vals))
            continue
        names = [g.norm(t.strip("()[]{}.")) for t in toks]
        if len(toks) >= 3 and sum(1 for n in names if n) >= max(3, 0.6 * len(toks)) and not any(re.fullmatch(_NUM, t) for t in toks):
            listed = [n for n in names if n]
            if more and count is None:
                count = len(toks) + int(more.group(1).replace(",", ""))
            bins.append((label, listed, count, None))
    if len(bins) >= 2:
        levels = _group_levels(bins)
        if levels is None:
            levels = order_bins([b[0] for b in bins])
        if levels is not None:
            srt = [b for _, b in sorted(zip(levels, bins), key=lambda x: -x[0])]
            out: Dict[str, Any] = {"kind": "bins", "bins": [b[1] for b in srt], "bin_labels": [b[0] for b in srt]}
            if all(b[2] is not None for b in srt):
                out["counts"] = [b[2] for b in srt]
                if below is not None:
                    out["below_count"] = below
            bv = {k: x for b in srt if b[3] for k, x in b[3].items()}
            if bv:
                out["bin_values"] = bv
            return out
        return {"kind": "bins_unordered", "bin_labels": [b[0] for b in bins], "bins": [b[1] for b in bins]}
    # values: GENE <sep> number
    vals: Dict[str, float] = {}
    for m in re.finditer(rf"(?<![A-Za-z0-9_\-.])({_SYM})\s*(?:[:=\t,]|\(|\s)\s*({_NUM})(?![\d.])\)?", text):
        n = g.norm(m.group(1))
        if n and n not in vals:
            vals[n] = float(m.group(2))
    if len(vals) >= 50:  # fewer would be a lab panel whose names happen to be gene symbols
        return {"kind": "values", "values": vals}
    # ranked: a run of gene symbols separated by commas, spaces, '>' or new lines
    toks = [t.strip("()[]{}.\"'") for t in re.split(r"[,，;>\s]+", text) if t.strip()]
    best: List[str] = []
    run: List[str] = []
    misses = 0
    for t in toks:
        n = g.norm(t) if re.fullmatch(_SYM, t or "") else None
        if n:
            run.append(n)
            misses = 0
        elif run and misses < 2 and re.fullmatch(_SYM, t or "") and not re.fullmatch(_NUM, t):
            run.append("")  # an unrecognised symbol keeps its place in the order
            misses += 1
        else:
            if sum(1 for x in run if x) > sum(1 for x in best if x):
                best = run
            run, misses = [], 0
    if sum(1 for x in run if x) > sum(1 for x in best if x):
        best = run
    while best and not best[-1]:
        best.pop()
    if sum(1 for x in best if x) >= 50:  # as for values: a shorter run is a list of named genes (partners, a pathway), not a profile
        return {"kind": "ranked", "ranked": best}
    return {"kind": None, "values": vals}


def split_two(text: str, people: Any = None) -> Optional[Tuple[str, str]]:
    """The texts of exactly two labelled people, in A, B order of their labels (omics_labels.two_people)."""
    from .omics_labels import two_people
    got = two_people(text, people)
    return (got["texts"][0], got["texts"][1]) if got else None


def profile_from_payload(lib: Library, p: Any) -> Dict[str, Any]:
    """Structured profile from a caller: {gene: value} | {"values": {...}} | {"ranked": [...]} | {"bins": [[...], ...]}."""
    g = genes(lib)
    if isinstance(p, dict):
        inner = p.get("ranked") or p.get("bins") or p.get("values") or p
        flat = [x for b in inner for x in b] if isinstance(inner, list) and inner and isinstance(inner[0], list) else inner
        g = g.in_context([str(x) for x in flat])
    elif isinstance(p, list):
        g = g.in_context([str(x) for x in p])
    if isinstance(p, dict) and ("ranked" in p or "bins" in p or "values" in p):
        if "ranked" in p:
            return {"kind": "ranked", "ranked": [g.norm(str(x)) or "" for x in p["ranked"]]}
        if "bins" in p:
            return {"kind": "bins", "bins": [[n for n in (g.norm(str(x)) for x in b) if n] for b in p["bins"]]}
        p = p["values"]
    if isinstance(p, dict):
        vals = {}
        for k, v in p.items():
            n = g.norm(str(k))
            try:
                if n:
                    vals[n] = float(v)
            except (TypeError, ValueError):
                continue
        return {"kind": "values", "values": vals}
    if isinstance(p, list):
        return {"kind": "ranked", "ranked": [g.norm(str(x)) or "" for x in p]}
    raise LKError("expression profile must be {gene: value}, {'ranked': [...]} or {'bins': [[...], ...]}", "bad_input", 3)


# ---------------------------------------------------------------- inference

def _phi(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def _apply(sub: Dict[str, Any], feats: Dict[str, float]) -> Tuple[float, int]:
    total, present = sub["c0"], 0
    for gname, mu, w in zip(sub["genes"], sub["mean"], sub["w"]):
        v = feats.get(gname)
        if v is not None:
            total += w * (v - mu)
            present += 1
    return total, present


def _ranks(levels: Dict[str, float]) -> Dict[str, float]:
    """(rank - 0.5) / n within the given genes, ties sharing their average rank."""
    order = sorted(levels, key=lambda k: levels[k])
    n, out, i = len(order), {}, 0
    while i < n:
        j = i
        while j + 1 < n and levels[order[j + 1]] == levels[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            out[k] = ((i + j) / 2 + 0.5) / n
        i = j + 1
    return out


def rank_bounds(levels: Dict[str, float]) -> Dict[str, Tuple[float, float]]:
    """(lowest, highest) rank fraction each gene can have among the genes given: a gene tied with others (one bin)
    can sit anywhere in its group's span; an untied gene spans one step."""
    order = sorted(levels, key=lambda k: levels[k])
    n, out, i = len(order), {}, 0
    while i < n:
        j = i
        while j + 1 < n and levels[order[j + 1]] == levels[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            out[k] = (i / n, (j + 1) / n)
        i = j + 1
    return out


def censored(intervals: Dict[str, Tuple[float, float]], sub: Dict[str, Any]) -> Dict[str, float]:
    """Feature of each model gene known only to lie in a percentile interval: its expected value under the gene's own
    training distribution (normal with the training mean and SD of its percentile) cut to that interval. A narrow
    interval gives the value itself; a wide one (a coarse bin, a long list) gives back little more than the training
    mean, so a coarse input is not read as if it were exact. General for any interval-valued input; no input-specific
    model."""
    mean = dict(zip(sub["genes"], sub["mean"]))
    sd = dict(zip(sub["genes"], sub.get("sd") or [0.0] * len(sub["genes"])))
    out = {}
    for g, (lo, hi) in intervals.items():
        if g not in mean:
            continue
        lo, hi = max(0.0, min(lo, hi)), min(1.0, max(lo, hi))
        mu, s = mean[g], sd[g]
        if s <= 1e-9 or hi - lo < 1e-9:
            out[g] = min(hi, max(lo, (lo + hi) / 2 if s <= 1e-9 else mu)) if hi - lo >= 1e-9 else lo
            continue
        a, b = (lo - mu) / s, (hi - mu) / s
        z = _phi(b) - _phi(a)
        if z < 1e-12:  # the interval is far in a tail of the training distribution: its nearer edge
            out[g] = lo if a > 0 else hi
            continue
        pdf = lambda x: math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)  # noqa: E731
        out[g] = min(hi, max(lo, mu + s * (pdf(a) - pdf(b)) / z))
    return out


def rank_matched(levels: Dict[str, float], sub: Dict[str, Any], bounds: bool = False) -> Dict[str, Any]:
    """Features for a partial gene set ("partial rank"). The rank of a gene among the genes given is not its
    percentile in the whole sample unless the given genes are a random draw: a top-500 list puts its last gene at
    rank 0 although it is among the most expressed. So the ranks are mapped onto the percentile scale with a monotone
    curve fitted on the model genes present: their rank among the given genes against their training-mean percentile
    (equal-count groups, pooled where they would break monotonicity, linear in between). A random subset gets a
    curve close to the identity and keeps each gene's own deviation; a top-N list is compressed to the top."""
    mean = dict(zip(sub["genes"], sub["mean"]))
    r = _ranks(levels)
    present = sorted((g for g in r if g in mean), key=lambda g: r[g])
    if not present:
        return {}
    k = max(2, min(12, len(present) // 20))
    xs, ys, ws = [], [], []
    for gi in range(k):
        grp = present[gi * len(present) // k:(gi + 1) * len(present) // k]
        if grp:
            xs.append(sum(r[g] for g in grp) / len(grp))
            ys.append(sum(mean[g] for g in grp) / len(grp))
            ws.append(len(grp))
    blocks = []  # pool adjacent violators: non-decreasing fitted means
    for x, y, w in zip(xs, ys, ws):
        blocks.append([x * w, y * w, w])
        while len(blocks) > 1 and blocks[-2][1] / blocks[-2][2] > blocks[-1][1] / blocks[-1][2]:
            x2, y2, w2 = blocks.pop()
            blocks[-1] = [blocks[-1][0] + x2, blocks[-1][1] + y2, blocks[-1][2] + w2]
    px = [bx / bw for bx, _, bw in blocks]
    py = [by / bw for _, by, bw in blocks]

    def curve(x: float) -> float:
        if len(px) == 1:
            return py[0] + (x - px[0])
        i = min(max(bisect.bisect_left(px, x), 1), len(px) - 1)
        x0, x1, y0, y1 = px[i - 1], px[i], py[i - 1], py[i]
        return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 > x0 else y0

    if bounds:
        rb = rank_bounds(levels)
        return {g: (min(0.9999, max(0.0001, curve(rb[g][0]))), min(0.9999, max(0.0001, curve(rb[g][1])))) for g in r if g in mean}
    return {g: min(0.9999, max(0.0001, curve(r[g]))) for g in r if g in mean}


TOP_SHARE = 0.75  # an ordering whose model genes mostly sit in the top quarter of the tissue's typical order is a top list
# ...or one whose entries are mostly (more than half) genes that this tissue's GTEx samples carry in their own top-N lists
# (the list reader's vocabulary: genes in at least 1% of GTEx top-N lists; for top-400 lists 4-9% of a tissue's expressed
# genes). A real head of an order has nearly all its entries there; a chosen gene set ordered by expression has few. Counted over every
# listed gene, this does not hinge on the handful of model genes a top list holds (often 10-20)
HEAD_VOCAB_SHARE = 0.5


def list_vocab(lists: Optional[Dict[str, Any]], n: int) -> Optional[set]:
    """Vocabulary of the largest fitted top-N list reader with N <= n (the same N `list_read` would use), or None."""
    usable = [int(k) for k in (lists or {}) if int(k) <= n]
    return set(lists[str(max(usable))]["genes"]) if usable else None


def _is_head(levels: Dict[str, float], sub: Dict[str, Any], universe: set, vocab: Optional[set]) -> bool:
    """An ordering by expression over some genes is the head of the sample's own order (see `partial_features`)."""
    given = [g for g in levels if g in universe]
    if not given or len(given) >= 0.5 * len(universe):
        return False
    mean = dict(zip(sub["genes"], sub["mean"]))
    means = sorted(mean[g] for g in given if g in mean)
    if means and means[len(means) // 2] >= TOP_SHARE:
        return True
    if vocab:
        return sum(1 for g in levels if g in vocab) > HEAD_VOCAB_SHARE * len(levels)
    return False


def partial_features(levels: Dict[str, float], sub: Dict[str, Any], complete: bool,
                     universe: Optional[set] = None, vocab: Optional[set] = None) -> Dict[str, float]:
    """Model-gene features from an order over some genes (values, bins with ties, a ranked list): the rank interval
    of each gene on the percentile scale, then its expected value inside that interval (`censored`).

    complete      the genes cover the tissue's expressed genes: rank intervals are percentile intervals.
    otherwise     the partial-rank curve (`rank_matched`) puts the rank intervals on the percentile scale.
    universe      given only for an ordering by expression (a ranked list or bins), not for values of a chosen gene
                  subset. When the model genes in it typically sit in the top of the tissue's order (median training
                  percentile >= TOP_SHARE), it is the head of the sample's own ordering: the k-th listed expressed gene
                  is at percentile 1 - k/|universe| and a gene not listed lies below the list. Mapping such a list
                  through the curve fitted on training means would read genes that only just made the list as average
                  (they made it because they are high in this sample), which reverses their direction.
    vocab         the top-N list vocabulary (`list_vocab`): a list whose entries are mostly in it is a head as well."""
    if universe and not complete:
        given = [g for g in levels if g in universe]
        if _is_head(levels, sub, universe, vocab):
            n_u = len(universe)
            iv = {g: (1.0 - hi_, 1.0 - lo_) for g, (lo_, hi_) in
                  ((g, (lo * len(given) / n_u, hi * len(given) / n_u)) for g, (lo, hi) in
                   rank_bounds({g: -levels[g] for g in given}).items())}
            below = 1.0 - len(given) / n_u
            for g in sub["genes"]:
                if g not in iv:
                    iv[g] = (0.0, below)
            return censored(iv, sub)
    iv = rank_bounds(levels) if complete else rank_matched(levels, sub, bounds=True)
    return censored(iv, sub)


def partial_intervals(levels: Dict[str, float], sub: Dict[str, Any], complete: bool, universe: Optional[set] = None,
                      vocab: Optional[set] = None) -> Tuple[Dict[str, Tuple[float, float]], Optional[Tuple[float, float]]]:
    """Percentile interval of each given gene from an order over some genes, and the interval of a gene NOT given when
    absence itself is informative (None otherwise).

    The same rules as `partial_features`, returning the intervals instead of their expectations: complete orders give
    rank intervals; a head of the sample's own order (an ordered list or bins whose model genes typically sit in the
    top of the tissue's order, see `partial_features`) gives 1 - k/|universe| for the k-th listed expressed gene and
    [0, bottom of the list] for every gene not listed; any other partial order goes through the partial-rank curve."""
    if universe and not complete:
        given = [g for g in levels if g in universe]
        if _is_head(levels, sub, universe, vocab):
            n_u = len(universe)
            iv = {g: (1.0 - hi_ * len(given) / n_u, 1.0 - lo_ * len(given) / n_u)
                  for g, (lo_, hi_) in rank_bounds({g: -levels[g] for g in given}).items()}
            return iv, (0.0, 1.0 - len(given) / n_u)
    if complete:
        return rank_bounds(levels), None
    return rank_matched(levels, sub, bounds=True), None


def counted_intervals(groups: List[Dict[str, Any]], universe: set) -> Optional[Dict[str, Tuple[float, float]]]:
    """Percentile intervals (among the tissue's expressed genes) from expression groups whose sizes are stated.

    groups: highest first, each {'count': genes in the group, 'genes': the genes listed (all or some of them),
    'values': {gene: value} or None}; a trailing group may list no genes (e.g. 'N genes not detected'). When every group
    states its size, the groups pin down where each listed gene sits in the WHOLE sample, however few of its members
    are listed: group i spans the expressed genes below it up to those plus its own. How many of a group's genes are
    expressed genes of the tissue is estimated from the listed ones (count x expressed share of the listed); a group
    that lists none counts as holding none (genes not detected are rarely expressed genes of the tissue). Inside a group
    that carries values the genes are ordered by value; otherwise a listed gene can sit anywhere in its group's span.
    None when a group with listed genes does not state its size."""
    est = []
    for gr in groups:
        listed = [g for g in gr.get("genes") or [] if g]
        cnt = gr.get("count")
        if listed and (not isinstance(cnt, (int, float)) or cnt < len(listed)):
            return None
        est.append(float(cnt) * sum(1 for g in listed if g in universe) / len(listed) if listed else 0.0)
    total = sum(est)
    if total <= 0:
        return None
    out: Dict[str, Tuple[float, float]] = {}
    top = total
    for gr, e in zip(groups, est):
        bottom = top - e
        inu = [g for g in (gr.get("genes") or []) if g in universe and g not in out]
        vals = gr.get("values") or {}
        if inu and all(g in vals for g in inu):
            srt = sorted(inu, key=lambda g: -vals[g])
            step = e / len(srt)
            for k, g in enumerate(srt):
                out[g] = (max(0.0, (top - (k + 1) * step) / total), min(1.0, (top - k * step) / total))
        else:
            for g in inu:
                out[g] = (max(0.0, bottom / total), min(1.0, top / total))
        top = bottom
    return out


def value_intervals(vals: Dict[str, float], m: Dict[str, Any], scale: Optional[str]) -> Tuple[Dict[str, Tuple[float, float]], str, bool]:
    """Percentile intervals of genes given with values: (intervals, how, complete). Most of the tissue's expressed genes
    given: their rank among the given genes; fewer, with a stated scale: the value placed on the tissue's typical
    distribution; fewer without a scale: the partial-rank curve (rank intervals)."""
    uni = set(m["universe"])
    inu = {k: v for k, v in vals.items() if k in uni}
    if len(inu) >= 0.5 * len(m["universe"]):
        pct, how = _percentiles(inu, m["universe"], m["ref_cdf_log1p_tpm"], None)
        return {g: (p, p) for g, p in pct.items()}, how, True
    if scale in ("tpm", "log1p_tpm", "log2_tpm1"):
        pct, how = _percentiles(inu, m["universe"], m["ref_cdf_log1p_tpm"], scale)
        return {g: (p, p) for g, p in pct.items()}, how, False
    return rank_matched(inu, m["full"], bounds=True), ("partial rank: rank among the given genes, mapped to the percentile scale by a "
                                                       "monotone curve fitted on the model genes present (fewer than half of the "
                                                       "tissue's expressed genes were given and no value scale)"), False


def _tn(lo: float, hi: float, mu: float, s: float) -> Tuple[float, float]:
    """Mean and variance of N(mu, s^2) cut to [lo, hi]; a point interval is the value itself (variance 0)."""
    if hi - lo < 1e-9:
        return lo, 0.0
    if s <= 1e-9:
        return min(hi, max(lo, mu)), 0.0
    a, b = (lo - mu) / s, (hi - mu) / s
    z = _phi(b) - _phi(a)
    if z < 1e-10:  # far in a tail of the training distribution: its nearer edge
        return (lo if a > 0 else hi), 0.0
    pa, pb = math.exp(-0.5 * a * a) / math.sqrt(2 * math.pi), math.exp(-0.5 * b * b) / math.sqrt(2 * math.pi)
    m = mu + s * (pa - pb) / z
    # a and b may be infinite-like but are finite here; guard products of 0 * large
    v = s * s * (1 + ((a * pa) - (b * pb)) / z - ((pa - pb) / z) ** 2)
    return min(hi, max(lo, m)), min(max(v, 0.0), (hi - lo) ** 2 / 4)


def _solve(A: List[List[float]], rhs: List[List[float]]) -> List[List[float]]:
    """A x = each of rhs (A symmetric positive definite, small): Gaussian elimination with partial pivoting."""
    n = len(A)
    M = [row[:] + [r[i] for r in rhs] for i, row in enumerate(A)]
    k = len(rhs)
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        if abs(piv) < 1e-12:
            continue
        inv = 1.0 / piv
        rowc = M[c]
        for r in range(n):
            if r != c and M[r][c] != 0.0:
                f = M[r][c] * inv
                rowr = M[r]
                for j in range(c, n + k):
                    rowr[j] -= f * rowc[j]
    return [[M[i][n + j] / M[i][i] if abs(M[i][i]) > 1e-12 else 0.0 for i in range(n)] for j in range(k)]


def fg_read(sub: Dict[str, Any], iv: Dict[str, Tuple[float, float]], extra: float = 0.0) -> Optional[Dict[str, float]]:
    """The full model on any subset of its genes, each known exactly or only to lie in a percentile interval.

    The model is the age regression on the K model genes, written as a joint Gaussian of the standardised gene
    features (covariance = low-rank factors W W' + diagonal D, fitted on GTEx training samples) and age (covariances
    c). For the genes given, the best linear prediction of age is beta' z with beta = (W_o W_o' + D_o + E_o + lam)^-1 c_o:
    missing genes are not filled in with a mean but predicted from the genes given through the factors, and a gene known
    only to lie in an interval enters at its expected value with its own error variance E (variance of its training
    distribution cut to the interval), so coarse genes weigh less. Returns the raw prediction and q, the share of the
    full model's explained variance that this input keeps (1 = every model gene exact)."""
    genes, mean, sd, W, D, c = sub["genes"], sub["mean"], sub["sd"], sub["W"], sub["D"], sub["c"]
    lam = sub.get("lam", 1.0)
    rows, cols_c, cols_z = [], [], []
    for i, g in enumerate(genes):
        got = iv.get(g)
        if got is None:
            continue
        x, e = _tn(got[0], got[1], mean[i], sd[i])
        s = sd[i] if sd[i] > 1e-9 else 1e-9
        di = 1.0 / (D[i] + e / (s * s) + lam + extra)
        rows.append((W[i], di))
        cols_c.append(c[i])
        cols_z.append((x - mean[i]) / s)
    if not rows:
        return None
    r = len(W[0]) if W else 0
    dcz = sum(di * ci * zi for (_, di), ci, zi in zip(rows, cols_c, cols_z))
    dzz = sum(di * zi * zi for (_, di), zi in zip(rows, cols_z))
    dcc = sum(di * ci * ci for (_, di), ci in zip(rows, cols_c))
    if r == 0:
        bz, bc, mz = dcz, dcc, dzz
    else:
        wcols = [[w[a] for w, _ in rows] for a in range(r)]
        dws = [[w[a] * di for w, di in rows] for a in range(r)]
        A = [[0.0] * r for _ in range(r)]
        for a in range(r):
            da = dws[a]
            for b in range(a, r):
                v = sum(map(operator.mul, da, wcols[b]))
                A[a][b] = v
                A[b][a] = v
            A[a][a] += 1.0
        u = [sum(map(operator.mul, dws[a], cols_c)) for a in range(r)]
        t = [sum(map(operator.mul, dws[a], cols_z)) for a in range(r)]
        xu, xt = _solve(A, [u, t])
        bz = dcz - sum(p * q for p, q in zip(u, xt))
        mz = dzz - sum(p * q for p, q in zip(t, xt))
        bc = dcc - sum(p * q for p, q in zip(u, xu))
    full = sub.get("full_explained") or 1.0
    # z' (W W' + D + E + lam)^-1 z per gene: about 1 or less for a sample like the training ones (less with lam and
    # coarse genes); far above it the genes given do not co-vary like this tissue's GTEx samples
    return {"yhat": sub["c0"] + bz, "q": min(1.0, max(0.0, bc / full)), "genes_used": len(rows),
            "misfit": mz / len(rows)}


def deflate_extra(sub: Dict[str, Any], iv: Dict[str, Tuple[float, float]], target: float) -> float:
    """Smallest extra noise variance (standardised units, added to every given gene) bringing fg_read's misfit down to
    `target` (bisection; the misfit falls as the noise grows). Mirrors tools/reference/check_gtex_band_mix.deflate."""
    lo, hi = 0.0, 1.0
    while (fg_read(sub, iv, hi) or {}).get("misfit", 0.0) > target and hi < 1e4:
        hi *= 4
    for _ in range(25):
        mid = (lo + hi) / 2
        if (fg_read(sub, iv, mid) or {}).get("misfit", 0.0) > target:
            lo = mid
        else:
            hi = mid
    return hi


def fg_latent(sub: Dict[str, Any], read: Dict[str, float]) -> Tuple[float, float]:
    """Calibrated latent age (mean, sd) of an `fg_read`: mean a + b * yhat from the interval-censored calibration on
    out-of-fold predictions of complete profiles; the spread grows from the calibration's s (q = 1) towards the
    spread of age itself (q = 0) in proportion to the explained variance the input lacks."""
    cal = sub["calibration"]
    m = cal["a"] + cal["b"] * read["yhat"]
    vy = sub.get("age_var") or cal["s"] ** 2
    s2 = cal["s"] ** 2 + (1.0 - read["q"]) * max(vy - cal["s"] ** 2, 0.0)
    return m, math.sqrt(s2)


NB_AGES = [20.5 + i for i in range(60)]  # 1-year grid over the GTEx range 20-79


def nb_read(nb: Dict[str, Any], iv: Dict[str, Tuple[float, float]], absent: Optional[Tuple[float, float]],
            flat: bool = False) -> List[float]:
    """Posterior over NB_AGES from per-gene age likelihoods: each gene's percentile is N(a + b * age, s^2) in the
    training data; a gene known to lie in [lo, hi] contributes P(lo <= x <= hi | age), so a gene NOT in a head-of-order
    list (`absent` interval) contributes too. The genes are not independent, so the summed log-likelihood is tempered by
    tau (fitted on held-out training donors, see the model card) before the GTEx age prior is applied."""
    ll = [0.0] * len(NB_AGES)
    for g, a, b, s in zip(nb["genes"], nb["a"], nb["b"], nb["s"]):
        got = iv.get(g, absent)
        if got is None:
            continue
        lo, hi = got
        exact = hi - lo < 1e-9
        for j, age in enumerate(NB_AGES):
            mu = a + b * age
            if exact:
                zz = (lo - mu) / s
                ll[j] += -0.5 * zz * zz - math.log(s)
            else:
                p = (_phi((hi - mu) / s) if hi < 1.0 else 1.0) - (_phi((lo - mu) / s) if lo > 0.0 else 0.0)
                ll[j] += math.log(max(p, 1e-300))
    tau = nb["tau"]
    prior = [1.0 / 6] * 6 if flat else nb["prior"]  # 6 bands of 10 years; flat: every band equally likely beforehand
    lp = [tau * v + math.log(max(prior[min(5, int((age - 20) // 10))], 1e-9)) for v, age in zip(ll, NB_AGES)]
    top = max(lp)
    p = [math.exp(v - top) for v in lp]
    z = sum(p)
    return [v / z for v in p]


def list_read(lists: Dict[str, Any], ranked: List[str]) -> Optional[Tuple[int, float, int]]:
    """Linear reader of a head-of-order list (the N most expressed genes, highest first): fitted per list size N on GTEx
    top-N lists by ridge regression of age on each vocabulary gene's presence and log rank score log(N / (rank - 0.5)).
    A list of n genes is read by the largest fitted N <= n, on its first N entries (a top-n list contains the top-N list).
    Unrecognised entries ('') keep their places. Returns (N, score, vocabulary genes listed) or None (list too short)."""
    n = len(ranked)
    usable = [int(k) for k in lists if int(k) <= n]
    if not usable:
        return None
    N = max(usable)
    lm = lists[str(N)]
    idx = lm.get("_idx")
    if idx is None:
        idx = lm["_idx"] = {g: j for j, g in enumerate(lm["genes"])}
    y = float(lm["c0"])
    hit = 0
    for k, g in enumerate(ranked[:N]):
        j = idx.get(g) if g else None
        if j is None:
            continue
        y += lm["wi"][j] + lm["wl"][j] * math.log(N / (k + 0.5))
        hit += 1
    return N, y, hit


TPM_CEILING_LOG1P = math.log1p(1e6)  # TPM sums to a million: a log1p value above this cannot be TPM
_COUNT_SCALES = {"counts", "count", "read_counts", "reads", "log1p_counts", "raw_counts"}
# TPM values of one sample sum to exactly 10^6; values printed with two decimals on a log scale are off by at most about
# 0.5% each, so a sum more than 2% above 10^6 cannot be TPM on the stated scale (the margin covers rounding only)
TPM_SUM_MAX = 1.02e6
_TPM_INVERSE = {"tpm": lambda x: x, "log1p_tpm": math.expm1, "log2_tpm1": lambda x: 2.0 ** x - 1.0,
                "log2_tpm": lambda x: 2.0 ** x - 1.0, "log_tpm": math.expm1, "ln_tpm": math.expm1, "log10_tpm1": lambda x: 10.0 ** x - 1.0}


def _tpm_total(values: List[float], scale: str) -> Optional[float]:
    """Sum of the given values turned back into TPM on the stated scale (None for a scale this check does not know or
    values a log scale cannot hold)."""
    inv = _TPM_INVERSE.get(scale)
    if inv is None or not values:
        return None
    try:
        cap = float("inf") if scale == "tpm" else 300.0  # a log value this large is not an expression value
        return float(sum(inv(float(x)) for x in values if x is not None and 0 < float(x) < cap))
    except (OverflowError, ValueError):
        return None


def _list_llr(m: Dict[str, Any], ranked: List[str]) -> Optional[float]:
    """log P(list | read-count heads) - log P(list | TPM heads) of a top-N list: each vocabulary gene's share of GTEx
    samples having it in the top N, under each scale (presence and absence both count; naive Bayes)."""
    if not (m.get("lists") and (m.get("counts") or {}).get("lists")):
        return None
    n = len(ranked)
    usable = [int(k) for k in m["lists"] if int(k) <= n and str(k) in m["counts"]["lists"]]
    if not usable:
        return None
    N = str(max(usable))
    ft = dict(zip(m["lists"][N]["genes"], m["lists"][N].get("freq") or []))
    fc = dict(zip(m["counts"]["lists"][N]["genes"], m["counts"]["lists"][N].get("freq") or []))
    if not ft or not fc:
        return None
    listed = {g for g in ranked[:int(N)] if g}
    llr = 0.0
    for g in set(ft) | set(fc):
        a = min(0.998, max(0.002, fc.get(g, 0.002)))
        b = min(0.998, max(0.002, ft.get(g, 0.002)))
        llr += math.log(a / b) if g in listed else math.log((1 - a) / (1 - b))
    return llr


def detect_scale(m: Dict[str, Any], profile: Dict[str, Any], value_scale: Optional[str]) -> Tuple[str, str, Optional[float]]:
    """Which GTEx scale the input's order follows: 'tpm' or 'counts' (read counts rank long genes higher, so the two give
    different orders). A stated scale is used as given; otherwise the values decide (a log1p value above log1p(10^6),
    or raw values above 10^6, cannot be TPM; whole numbers throughout are counts); a list without values is compared
    with both scales' GTEx top-N lists. Returns (scale, reason, list log-likelihood ratio)."""
    given = list((profile.get("values") or {}).values()) + list((profile.get("bin_values") or {}).values())
    if value_scale:
        vs = str(value_scale).strip().lower()
        if vs in _COUNT_SCALES:
            return "counts", f"scale given: {value_scale}", None
        total = _tpm_total(given, vs)
        if total is not None and total > TPM_SUM_MAX:
            # a stated label cannot outweigh arithmetic: TPM sums to a million within a sample
            return "counts", (f"scale given as {value_scale}, but read that way the listed values alone add up to "
                              f"{total:,.0f}, more than the 1,000,000 every TPM sample sums to: they are not TPM, read "
                              "counts"), None
        return "tpm", f"scale given: {value_scale}", None
    vals = list(given)
    for lab in profile.get("bin_labels") or []:
        vals += [float(x) for x in re.findall(r"\d+\.\d+", str(lab))]
    if vals:
        top = max(vals)
        if TPM_CEILING_LOG1P < top < 40:
            return "counts", f"values up to {top:.2f} on a log scale exceed log1p(10^6) = {TPM_CEILING_LOG1P:.2f}, the most TPM can reach: read counts", None
        if top > 1e6:
            return "counts", f"values up to {top:.0f} exceed 10^6, the most TPM can reach: read counts", None
        pos = [x for x in vals if x > 0]
        if len(pos) >= 50 and top >= 100 and sum(1 for x in pos if abs(x - round(x)) < 1e-9) >= 0.95 * len(pos):
            return "counts", "the values are whole numbers: read counts", None
        return "tpm", "values within the TPM range", None
    if profile.get("kind") == "ranked":
        llr = _list_llr(m, profile.get("ranked") or [])
        if llr is not None:
            return ("counts" if llr > 0 else "tpm"), ("the list matches GTEx top lists by read count better than by TPM" if llr > 0 else
                                                       "the list matches GTEx top lists by TPM better than by read count"), llr
    return "tpm", "no values to tell the scale: TPM assumed", None


def flat_latent(m: float, s: float, prior: Dict[str, float]) -> Tuple[float, float]:
    """A normal reading N(m, s^2) with the GTEx donors' age mix (normal, prior['mean'], prior['var']) divided out, so that
    every age in the range counts as equally likely beforehand. The GTEx mix (deceased donors, most aged 50-69) is not
    a person's prior, and keeping it pulls every reading to the middle bands. The width is capped at twice the age sd."""
    vy = prior["var"]
    prec = max(1.0 / (s * s) - 1.0 / vy, 1.0 / (4.0 * vy))
    v = 1.0 / prec
    return v * (m / (s * s) - prior["mean"] / vy), math.sqrt(v)


def _grid_summary(post: List[float], bands: Optional[List[Tuple[str, int, int]]]) -> Dict[str, Any]:
    mean = sum(p * a for p, a in zip(post, NB_AGES))
    sd = math.sqrt(max(sum(p * (a - mean) ** 2 for p, a in zip(post, NB_AGES)), 1e-6))
    probs = {lab: round(sum(p for p, a in zip(post, NB_AGES) if lo <= a < hi), 3) for lab, lo, hi in continuous_bands(bands)}

    def q(x: float) -> float:
        acc = 0.0
        for p, a in zip(post, NB_AGES):
            acc += p
            if acc >= x:
                return a
        return NB_AGES[-1]
    return {"probs": probs, "mean": mean, "sd": sd, "interval_90": [round(q(0.05) - 0.5, 1), round(q(0.95) + 0.5, 1)]}


def _percentiles(vals: Dict[str, float], universe: List[str], ref_cdf: List[float], scale: Optional[str]) -> Tuple[Dict[str, float], str]:
    uni = set(universe)
    inu = {k: v for k, v in vals.items() if k in uni}
    coverage = len(inu) / max(1, len(universe))
    if coverage >= 0.5 or scale not in ("tpm", "log1p_tpm", "log2_tpm1"):
        order = sorted(inu, key=lambda k: inu[k])
        n = len(order)
        out: Dict[str, float] = {}
        i = 0
        while i < n:  # average rank for ties
            j = i
            while j + 1 < n and inu[order[j + 1]] == inu[order[i]]:
                j += 1
            r = (i + j) / 2 + 0.5
            for k in order[i:j + 1]:
                out[k] = r / n
            i = j + 1
        return out, "rank among the given genes of the tissue's expressed-gene set"
    conv = {"tpm": math.log1p, "log1p_tpm": lambda x: x, "log2_tpm1": lambda x: x * math.log(2)}[scale]
    out = {}
    for k, v in inu.items():
        x = conv(max(v, 0.0)) if scale == "tpm" else conv(v)
        pos = bisect.bisect_left(ref_cdf, x)
        out[k] = min(0.9999, max(0.0001, pos / (len(ref_cdf) - 1)))
    return out, "value placed on the tissue's typical within-sample distribution of log1p TPM (partial gene set)"


def _nearest_check(v: Dict[str, Any], prefix: str, size: int) -> str:
    """The cross-validation entry of the partial-input check closest in size (bins5 / bins10, ranked_top100 / 400 / 1000):
    which validation figures to show, not which model to use (there is one model)."""
    sizes = [int(k[len(prefix):]) for k in v if k.startswith(prefix) and k[len(prefix):].isdigit()]
    if not sizes:
        return "full_half_of_genes_missing"
    return prefix + str(min(sizes, key=lambda k: abs(math.log(k) - math.log(max(size, 2)))))


def continuous_bands(bands: Optional[List[Tuple[str, int, int]]]) -> List[Tuple[str, float, float]]:
    """[(label, from, to)) on continuous age. Custom bands include their upper year; a year shared by two bands
    (45 in 30-45 and 45-60) goes to the higher band, as in the rest of the library."""
    if not bands:
        return [(lab, float(lo), float(hi)) for lab, lo, hi in GTEX_BANDS]
    srt = sorted(bands, key=lambda b: b[1])
    out = []
    for i, (lab, lo, hi) in enumerate(srt):
        up = hi + 1.0
        if i + 1 < len(srt) and srt[i + 1][1] <= hi + 1:
            up = float(srt[i + 1][1])
        out.append((lab, float(lo), up))
    order = {b[0]: i for i, b in enumerate(bands)}
    return sorted(out, key=lambda b: order[b[0]])


def _band_probs(cal: Dict[str, float], yhat: float, bands: Optional[List[Tuple[str, int, int]]]) -> Tuple[Dict[str, float], float, float]:
    m = min(95.0, max(5.0, cal["a"] + cal["b"] * yhat))  # far outside the training range: hold at the edge
    s = cal["s"]
    # latent age truncated to the GTEx range 20-79.99
    lo_t, hi_t = _phi((20 - m) / s), _phi((80 - m) / s)
    z = max(hi_t - lo_t, 1e-9)

    def mass(lo: float, hi: float) -> float:
        lo, hi = max(lo, 20), min(hi, 80)
        return 0.0 if hi <= lo else (_phi((hi - m) / s) - _phi((lo - m) / s)) / z

    probs = {}
    for lab, lo, hi in continuous_bands(bands):
        probs[lab] = round(mass(lo, hi), 3)
    # mean of the truncated normal
    a, b = (20 - m) / s, (80 - m) / s
    pdf = lambda x: math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)  # noqa: E731
    mean = m + s * (pdf(a) - pdf(b)) / z
    return probs, mean, s


def mix_weights(band_counts: Optional[Dict[str, Any]], prior: Optional[Dict[str, float]]) -> Optional[List[float]]:
    """Per GTEx decade: the donors' real band mix (add-one smoothed) over the share a normal with the donors' mean and
    variance gives it. A normal reading of age carries that normal as its prior; multiplying by these weights swaps it
    for the real mix (Bayes' rule; the reading's own information is unchanged). Checked by donor-grouped
    cross-validation before adoption (tools/reference/check_gtex_band_mix.py, docs/omics-v1.md v1.4)."""
    if not band_counts or not prior or not prior.get("var"):
        return None
    cnt = [float(band_counts.get(lab, 0) or 0) for lab, _lo, _hi in GTEX_BANDS]
    n = sum(cnt)
    if n <= 0:
        return None
    s = math.sqrt(prior["var"])
    edges = [20, 30, 40, 50, 60, 70, 80]
    c = [_phi((e - prior["mean"]) / s) for e in edges]
    z = max(c[-1] - c[0], 1e-9)
    out = []
    for i in range(6):
        normal = max((c[i + 1] - c[i]) / z, 1e-6)
        out.append(((cnt[i] + 1.0) / (n + 6.0)) / normal)
    return out


def mixed_grid(m: float, s: float, w: List[float]) -> List[float]:
    """1-year grid posterior over 20-79 of a normal reading N(m, s^2) with its normal prior swapped for the real band mix."""
    m = min(95.0, max(5.0, m))
    post = [math.exp(-0.5 * ((a - m) / s) ** 2) * w[min(5, int((a - 20) // 10))] for a in NB_AGES]
    tot = sum(post) or 1.0
    return [p / tot for p in post]


def _quantile(cal: Dict[str, float], yhat: float, q: float) -> float:
    m, s = min(95.0, max(5.0, cal["a"] + cal["b"] * yhat)), cal["s"]
    lo, hi = 20.0, 80.0
    flo, fhi = _phi((lo - m) / s), _phi((hi - m) / s)
    target = flo + q * (fhi - flo)
    for _ in range(60):
        mid = (lo + hi) / 2
        if _phi((mid - m) / s) < target:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 1)


def _present_share(text: Any) -> float:
    try:
        a, b = str(text).split("/")
        return int(a) / max(int(b), 1)
    except (ValueError, AttributeError):
        return -1.0


def estimate(lib: Library, profile: Dict[str, Any], tissue: Optional[str], bands: Any = None,
             value_scale: Optional[str] = None) -> Dict[str, Any]:
    meta = models(lib)
    key, keys = resolve_tissue(lib, tissue)
    head = {"method": "gtex-tx-age-reference", "tier": "library_reference",
            "label_zh": "本库的参考模型：GTEx v10 公开表达数据按组织训练的年龄段模型（不是已发表方法）",
            "provenance": meta.get("provenance"), **lib.stamp()}
    if not tissue:
        # the tissue is not guessed from the text; but when no tissue's model would give an age for this input (e.g. too
        # few model genes whatever the tissue), asking for the tissue only leads to an abstention: say so now
        tries: Dict[str, Any] = {}
        for k in meta["models"]:  # stops at the first tissue whose model would run
            tries[k] = estimate(lib, profile, k, bands, value_scale)
            if tries[k].get("status") in ("ok", "outside_training_range"):
                break
        if tries and not any(r.get("status") in ("ok", "outside_training_range") for r in tries.values()):
            best = max(tries.values(), key=lambda r: _present_share((r.get("input") or {}).get("model_genes_present")))
            why = best.get("reason_zh") or best.get("message_zh") or best.get("status")
            cover = (best.get("input") or {}).get("model_genes_present")
            return {**head, "status": "abstain", "reason": "no_tissue_model_applies",
                    "input": best.get("input") or {},
                    "reason_zh": f"不论是哪个组织，本库的模型对这份输入都不给年龄（试了全部 {len(tries)} 个组织模型"
                                 + (f"，模型基因覆盖最多 {cover}" if cover else "") + f"）：{why}"}
        return {**head, "status": "tissue_needed", "message_zh": "需要宿主给出组织（例如 whole_blood、skin、muscle_skeletal）；引擎不从文字里猜组织。",
                "tissues": keys}
    if key is None:
        return {**head, "status": "abstain", "reason_zh": f"没有组织「{tissue}」的模型。", "tissues": keys}
    m = meta["models"][key]
    v = (validation(lib).get("tissues") or {}).get(key, {})
    scale, scale_why, scale_llr = detect_scale(m, profile, value_scale)
    if scale == "counts" and m.get("counts"):  # the same models fitted on GTEx read counts (the per-gene likelihood stays TPM's)
        m = {**m, **m["counts"]}
        v = {**v, **(v.get("counts") or {})}
    elif scale == "counts":
        scale_why += "; this library has no read-count model for the tissue, read as TPM"
        scale = "tpm"
    if scale == "counts" or (value_scale and str(value_scale).strip().lower() in _COUNT_SCALES):
        value_scale = None  # counts: only the order within the sample is used for values
    kind = profile.get("kind")
    sub = m["full"]
    uni = set(m["universe"])
    absent: Optional[Tuple[float, float]] = None
    listed: Optional[Tuple[int, float, int]] = None  # (N, score, genes) from the top-N list reader
    used: Dict[str, Any]
    if kind == "bins_unordered":
        return {**head, "status": "input_problem", "tissue": key,
                "message_zh": "读到了分档的基因列表，但看不出哪一档表达最高；请按从高到低的顺序传 bins。", "bin_labels": profile.get("bin_labels")}
    if kind == "values":
        vals = profile["values"]
        flat = _flat_share([x for k, x in vals.items() if k in uni])
        if flat is not None and flat >= FLAT_SHARE:
            return {**head, "status": "abstain", "tissue": key, "reason": "degenerate_profile",
                    "input": {"kind": "values", "genes_given": len(vals), "same_value_share": round(flat, 3)},
                    "reason_zh": f"表达谱里 {flat:.0%} 的基因是同一个数值（例如全为 0 或全为同一个数）：读不出样本内的表达高低顺序，"
                                 "不像一份实测表达谱，不给年龄。"}
        n_in = sum(1 for k in vals if k in uni)
        if n_in < 50:
            return {**head, "status": "input_problem", "tissue": key,
                    "message_zh": f"表达谱里能对上这个组织表达基因的只有 {n_in} 个，至少要 50 个。", "genes_given": len(vals)}
        iv, how, complete = value_intervals(vals, m, value_scale)
        used = {"kind": "values", "genes_given": len(vals), "genes_in_tissue_set": n_in, "tissue_expressed_genes": len(uni),
                "feature": how, "value_scale": value_scale or "not given (only the order within the sample is used)"}
        val_key = "full" if complete else None
    elif kind == "bins":
        bins = [b for b in profile["bins"] if b]
        counts = profile.get("counts")
        levels: Dict[str, float] = {}
        repeated = []
        for i, b in enumerate(bins):
            for x in b:
                if x in uni:
                    if x in levels:
                        repeated.append(x)
                    else:
                        levels[x] = float(len(bins) - i)  # a gene listed in two bins keeps its first (higher) bin
        if len(set(levels.values())) < 2 and len(levels) >= 50:
            return {**head, "status": "abstain", "tissue": key, "reason": "degenerate_profile",
                    "input": {"kind": "bins", "bins_given": len(bins), "genes_in_tissue_set": len(levels)},
                    "reason_zh": "能对上的基因全在同一档里：读不出表达高低顺序，不给年龄。"}
        used = {"kind": "bins", "bins_given": len(bins), "genes_in_tissue_set": len(levels)}
        if repeated:
            used["repeated_genes"] = sorted(set(repeated))[:20]
            used["repeated_genes_zh"] = (f"有 {len(set(repeated))} 个基因在不止一档里出现（如 {'、'.join(sorted(set(repeated))[:5])}），"
                                         "按它第一次出现的那一档计。")
        if len(levels) < 50:
            return {**head, "status": "input_problem", "tissue": key, "message_zh": f"分档列表里能对上的基因只有 {len(levels)} 个，至少要 50 个。"}
        counted = None
        if counts and len(counts) == len(profile["bins"]) and all(isinstance(c, (int, float)) for c in counts):
            groups = [{"count": c, "genes": b, "values": profile.get("bin_values")} for b, c in zip(profile["bins"], counts)]
            if profile.get("below_count"):
                groups.append({"count": profile["below_count"], "genes": [], "values": None})
            counted = counted_intervals(groups, uni)
        if counted:
            iv, val_key = counted, "binned_counted"
            used["counts_stated"] = True
            used["feature"] = ("bins with stated sizes: each listed gene placed in its bin's span of the whole sample (the bins' "
                               "sizes give where each bin sits, however few of its genes are listed)")
        elif len(levels) >= 0.5 * len(uni):
            iv, _ = partial_intervals(levels, sub, complete=True)
            val_key = _nearest_check(v, "bins", len(bins))
            used["feature"] = ("bins in order (genes of a bin tied) read as within-sample rank intervals of the tissue's expressed "
                               "genes")
        else:
            iv, absent = partial_intervals(levels, sub, complete=False, universe=uni, vocab=list_vocab(m.get("lists"), len(levels)))
            val_key = _nearest_check(v, "ranked_top", len(levels)) if absent else None
            used["feature"] = ("partial rank: bins in order (genes of a bin tied), mapped to the percentile scale by a monotone "
                               "curve fitted on the model genes present" if absent is None else
                               "head of the sample's order: listed genes at the top, every gene not listed below them")
    elif kind == "ranked":
        ranked = profile["ranked"]
        seen_r, dup_r, dedup = set(), [], []
        for x in ranked:  # a gene listed twice keeps its first (higher) place
            if x and x in seen_r:
                dup_r.append(x)
                continue
            seen_r.add(x)
            dedup.append(x)
        ranked = dedup
        n = len(ranked)
        if n >= 0.5 * len(m["universe"]):  # a (nearly) complete ordering: use it as ranks
            known = [x for x in ranked if x in uni]
            iv = {x: (1 - (i + 0.5) / len(known),) * 2 for i, x in enumerate(known)}
            val_key = "full"
            used = {"kind": "ranked", "list_length": n, "recognised": len(known), "treated_as": "complete ordering"}
        else:
            if sum(1 for x in ranked if x) < 20:
                return {**head, "status": "input_problem", "tissue": key, "message_zh": "有序基因名单里能识别的基因少于 20 个。"}
            levels = {x: float(n - i) for i, x in enumerate(ranked) if x}
            iv, absent = partial_intervals(levels, sub, complete=False, universe=uni, vocab=list_vocab(m.get("lists"), n))
            val_key = _nearest_check(v, "ranked_top", n) if absent else None
            used = {"kind": "ranked", "list_length": n, "recognised": sum(1 for x in ranked if x),
                    "feature": ("head of the sample's order: each listed gene at its rank among the tissue's expressed genes, every "
                                "gene not listed below the list; read by the per-gene age likelihood" if absent else
                                "partial rank: list order, mapped to the percentile scale by a monotone curve fitted on the model genes present")}
            if absent is not None and m.get("lists"):
                listed = list_read(m["lists"], ranked)
            if listed:
                val_key = f"ranked_top{listed[0]}"
                used["feature"] = (f"head of the sample's order: the first {listed[0]} entries read by the linear reader fitted on "
                                   f"GTEx top-{listed[0]} lists (each gene's presence and log rank; a gene not listed counts as "
                                   "below the list)")
                used["list_reader_genes_listed"] = listed[2]
        if dup_r:
            used["repeated_genes"] = sorted(set(dup_r))[:20]
            used["repeated_genes_zh"] = (f"名单里有 {len(set(dup_r))} 个基因重复出现（如 {'、'.join(sorted(set(dup_r))[:5])}），"
                                         "按第一次出现的位置计。")
    else:
        return {**head, "status": "input_problem", "tissue": key,
                "message_zh": "没有读到表达谱：需要 基因→数值、按表达量分档的基因列表，或按表达量排好序的基因名单（基因+数值至少 50 个，名单至少 20 个基因）。"}
    model_genes = set(sub["genes"])
    present = sum(1 for g in iv if g in model_genes)
    share = present / max(1, len(sub["genes"]))
    if val_key is None:  # a partial set of genes read by the full model: the check with the nearest share of genes given
        kept = sorted(int(k[4:]) for k in v if k.startswith("kept") and k[4:].isdigit())
        if not kept or share < 0.5 * min(kept) / 100:
            return {**head, "status": "abstain", "tissue": key, "reason": "too_few_model_genes",
                    "input": {**used, "model_genes_present": f"{present}/{len(sub['genes'])}"},
                    "reason_zh": f"模型用到的 {len(sub['genes'])} 个基因里只有 {present} 个在输入中：交叉验证检查过的最少情形是给出 "
                                 f"{min(kept) if kept else 10}% 的表达基因，这么少的覆盖没有经过验证的准确度，不给年龄。"
                                 "给出更完整的表达谱（基因+数值）可以用完整模型。"}
        val_key = "kept" + str(min(kept, key=lambda k: abs(math.log(k / 100) - math.log(max(share, 1e-3)))))
    cv = v.get(val_key) or {}
    skill = cv.get("pairwise_accuracy")
    custom = reference.parse_bands(bands)
    prior = m.get("age_prior")
    flat_probs: Optional[Dict[str, float]] = None
    if listed:  # top-N list: the linear list reader, calibrated like the full model (normal reading)
        c = m["lists"][str(listed[0])]["calibration"]
        lat_m, lat_s = c["a"] + c["b"] * listed[1], c["s"]
        cal = {"a": lat_m, "b": 0.0, "s": lat_s}
        probs, mean_age, _ = _band_probs(cal, 0.0, custom)
        interval = [_quantile(cal, 0.0, 0.05), _quantile(cal, 0.0, 0.95)]
        reader = f"linear reader of top-{listed[0]} lists"
        if prior:
            fm, fs = flat_latent(lat_m, lat_s, prior)
            flat_probs = _band_probs({"a": fm, "b": 0.0, "s": fs}, 0.0, custom)[0]
    elif absent is not None:  # head of the order given as bins: the per-gene likelihood reader
        post = nb_read(m["nb"], iv, absent)
        gs = _grid_summary(post, custom)
        probs, mean_age, lat_m, lat_s, interval = gs["probs"], gs["mean"], gs["mean"], gs["sd"], gs["interval_90"]
        reader = "per-gene likelihood (head-of-order list)"
        nb_present = sum(1 for g in m["nb"]["genes"] if g in iv)
        used["likelihood_genes_listed"] = f"{nb_present}/{len(m['nb']['genes'])}"
        flat_probs = _grid_summary(nb_read(m["nb"], iv, absent, flat=True), custom)["probs"]
    else:
        rd = fg_read(sub, iv)
        if rd is None:
            return {**head, "status": "abstain", "tissue": key, "reason": "too_few_model_genes",
                    "input": {**used, "model_genes_present": f"0/{len(sub['genes'])}"}, "reason_zh": "输入里没有任何模型基因，不给年龄。"}
        lat_m, lat_s = fg_latent(sub, rd)
        unlike = val_key == "full" and rd["misfit"] > MISFIT_MAX
        if unlike or not 5.0 <= lat_m <= 95.0:
            return {**head, "status": "outside_training_range", "tissue": key, "reason": "reading_outside_training_range",
                    "input": {**used, "model_genes_present": f"{present}/{len(sub['genes'])}", "far_outside_training_range": True},
                    "model_used": "full", "validation_entry": val_key,
                    "misfit": round(rd["misfit"], 2),
                    "message_zh": ((f"基因之间的高低关系与这个组织的 GTEx 样本相差很远（失配度 {rd['misfit']:.1f}，同组织样本约 1，门槛 "
                                    f"{MISFIT_MAX:g}）" if unlike else f"模型读数（{lat_m:.0f}）远在训练范围（约 20–80 岁）之外")
                                   + "：这份输入不像 GTEx 的同组织样本（组织、平台或数据格式可能不对），不给年龄，也不给按边界截断的数。"
                                   "请核对组织、平台和数据格式。")}
        ref = (((_load(lib, MIX_FILE).get("tissues") or {}).get(key) or {}).get(scale) or {}).get(val_key) or {}
        if ref.get("misfit_p95") and rd["misfit"] > ref["misfit_p95"]:
            # the genes do not co-vary like this tissue's GTEx samples in this input form: extra noise the model does not
            # know about (another pipeline or gene models). Add the smallest per-gene noise that brings the misfit to the
            # GTEx median, so the reading shrinks and widens instead of being trusted as a GTEx sample's
            extra = deflate_extra(sub, iv, ref["misfit_median"])
            used["misfit"] = {"input": round(rd["misfit"], 3), "gtex_median": ref["misfit_median"], "gtex_p95": ref["misfit_p95"],
                              "extra_noise_variance": round(extra, 3)}
            used["misfit_zh"] = (f"这份谱的基因间关系与 GTEx 同组织样本差得多（失配度 {rd['misfit']:.2f}，GTEx 同类输入中位数 "
                                 f"{ref['misfit_median']:.2f}、95% 分位 {ref['misfit_p95']:.2f}），按每个基因多一份噪声读数，"
                                 "读数向平均收缩、区间变宽。")
            rd = fg_read(sub, iv, extra)
            lat_m, lat_s = fg_latent(sub, rd)
        cal = {"a": lat_m, "b": 0.0, "s": lat_s}
        probs, mean_age, _ = _band_probs(cal, 0.0, custom)
        interval = [_quantile(cal, 0.0, 0.05), _quantile(cal, 0.0, 0.95)]
        reader = "factor-Gaussian conditional regression"
        if prior:
            fm, fs = flat_latent(lat_m, lat_s, prior)
            flat_probs = _band_probs({"a": fm, "b": 0.0, "s": fs}, 0.0, custom)[0]
        used["information_kept"] = round(rd["q"], 3)
    band_prior = "GTEx donors' age mix"
    mix_cv: Dict[str, Any] = {}
    w = mix_weights(v.get("band_counts"), prior) if (listed or absent is None) else None
    if w:  # a normal reading: swap the normal approximation of the donors' age mix for the real band mix
        gs = _grid_summary(mixed_grid(lat_m, lat_s, w), custom)
        probs, mean_age, interval = gs["probs"], gs["mean"], gs["interval_90"]
        band_prior = "GTEx donors' real band mix"
        chk = ((_load(lib, MIX_FILE).get("tissues") or {}).get(key) or {}).get(scale) or {}
        mix_cv = (chk.get(val_key) or {}).get("real_mix") or {}
    if val_key != "full" and skill is not None and skill < NO_SKILL:
        return {**head, "status": "abstain", "tissue": key, "reason": "no_skill_for_this_input",
                "input": {**used, "model_genes_present": f"{present}/{len(sub['genes'])}"}, "validation_entry": val_key,
                "cv_" + val_key: {k: cv.get(k) for k in ("pairwise_accuracy", "band_accuracy", "majority_band_rate") if k in cv},
                "reason_zh": (f"这种输入（{used.get('kind')}）在这个组织上按供体分折的交叉验证里谁更老判对的比例只有 "
                              f"{skill:.2f}（随机为 0.5，门槛 {NO_SKILL}）：它与年龄几乎无关，不给年龄。"
                              "给出完整表达谱（基因+数值）可以用完整模型。")}
    order = [lab for lab, _lo, _hi in continuous_bands(custom)]
    # Shown: the reading with the GTEx donors' age mix as the prior. The flat-prior version (the mix divided out) scored
    # better per band on GTEx cross-validation, but it inverts the model's shrinkage (up to 5x) and so also inflates any
    # extra spread of readings on real uploads, which are wider than in cross-validation (docs/omics-v1.md, v1.3); it is
    # kept as a secondary field only.
    shown = probs
    out = {**head, "status": "ok", "tissue": key, "input": {**used, "model_genes_present": f"{present}/{len(sub['genes'])}",
                                                             "scale": scale, "scale_reason": scale_why},
           "model_used": "full", "reader": reader, "validation_entry": val_key,
           "outputs": {"band_probability": shown, "band_order": order,
                       "band_prior": band_prior,
                       "most_likely_band": max(shown, key=shown.get) if any(shown.values()) else None,
                       "age_estimate": round(mean_age, 1), "interval_90": interval,
                       "age_estimate_prior": band_prior + " (most donors 50-69)"},
           "latent": {"mean": round(min(95.0, max(5.0, lat_m)), 2), "sd": round(lat_s, 2)},
           "model_card": {"trained_on": meta.get("trained_on"), "gtex_files": m.get("gtex_files"),
                          "training_samples": v.get("samples_used"), "training_donors": v.get("donors_used"),
                          "excluded": "all samples of a held-out donor list (kept outside the repository)",
                          "samples_of_excluded_donors_dropped": v.get("samples_of_excluded_donors_dropped"),
                          "validation": "5-fold cross-validation grouped by donor (GTEx, test donors excluded); each held-out "
                                        "sample rebuilt in this input form and read by the same functions",
                          "cv_" + val_key: {k: cv.get(k) for k in ("band_accuracy", "majority_band_rate", "within_one_band",
                                                                   "mae_years_vs_band_midpoint", "spearman", "pairwise_accuracy",
                                                                   "band_log_loss", "flat_prior") if k in cv}
                                              | {k: mix_cv[k] for k in ("band_accuracy", "majority_band_rate", "within_one_band",
                                                                         "band_log_loss", "true_band_rank_shares") if k in mix_cv}
                                              | ({"band_figures": "measured with the real band mix (as shown)"} if mix_cv else
                                                 {"band_figures": "measured with the normal approximation of the age mix; with "
                                                                  "the real mix, complete and binned profiles gained 0.03-0.06 "
                                                                  "median band accuracy"} if w else {}),
                          "tier": "library_reference", "provenance": meta.get("provenance")},
           "caveats_zh": ["GTEx 是死后捐献者的组织，年龄只有 10 岁一档；20 岁以下、80 岁以上不在训练范围内。",
                          "同源不同人：模型训练用的是 GTEx 公开数据；一份留出供体名单的全部样本在训练前已剔除。",
                          "输出是“这份表达谱像哪个年龄段的人”，不是生物年龄；各档概率已按这种输入的信息量放宽，"
                          "答题时用概率最大的一档，并按模型卡里的交叉验证成绩掂量。"]}
    if flat_probs:
        out["outputs"]["band_probability_flat_prior"] = flat_probs
    note = bands_note(custom, shown)
    if note:
        out["outputs"]["bands_total_probability"] = round(sum(shown.values()), 3)
        out["outputs"]["bands_note_zh"] = note
        out["caveats_zh"].append(note)
    if used.get("repeated_genes_zh"):
        out["caveats_zh"].append(used["repeated_genes_zh"])
    if used.get("misfit_zh"):
        out["caveats_zh"].append(used["misfit_zh"])
    return out


def _flat_share(values: List[float]) -> Optional[float]:
    """Share of the values taken by the most common single value (None for an empty list)."""
    if not values:
        return None
    counts: Dict[float, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return max(counts.values()) / len(values)


def bands_note(custom: Optional[List[Tuple[str, int, int]]], probs: Dict[str, float]) -> Optional[str]:
    """What custom bands leave out of the model's 20-79 training range, or reach beyond it; None when they fit."""
    if not custom:
        return None
    spans = continuous_bands(custom)
    lo_t, hi_t = TRAIN_AGE
    covered = sorted((max(lo, lo_t), min(hi, hi_t)) for _l, lo, hi in spans if min(hi, hi_t) > max(lo, lo_t))
    gaps, at = [], float(lo_t)
    for a, b in covered:
        if a > at:
            gaps.append((at, a))
        at = max(at, b)
    if at < hi_t:
        gaps.append((at, float(hi_t)))
    outside = [lab for lab, lo, hi in spans if lo < lo_t or hi > hi_t]
    parts = []
    if gaps:
        parts.append(f"自定义分档没有覆盖训练年龄范围（{lo_t}–{hi_t - 1} 岁）的 "
                     + "、".join(f"{a:g}–{b - 1:g} 岁" for a, b in gaps)
                     + f"：模型的概率只在训练范围内分配，分档合计只有 {sum(probs.values()):.0%}，其余落在分档之外")
    if outside:
        parts.append(f"分档 {'、'.join(outside)} 部分或全部在训练范围（{lo_t}–{hi_t - 1} 岁）之外：GTEx 没有这些年龄的供体，"
                     "那一部分的概率按 0 计，这不表示不可能")
    return "；".join(parts) + "。" if parts else None


def compare_two(lib: Library, a: Dict[str, Any], b: Dict[str, Any], tissue: Optional[str], bands: Any = None,
                value_scale: Optional[str] = None) -> Dict[str, Any]:
    if not value_scale and a.get("kind") == "ranked" and b.get("kind") == "ranked":  # one scale for both lists
        key, _ = resolve_tissue(lib, tissue)
        if key:
            m = models(lib)["models"][key]
            la, lb = _list_llr(m, a.get("ranked") or []), _list_llr(m, b.get("ranked") or [])
            if la is not None and lb is not None:
                value_scale = "counts" if la + lb > 0 else "tpm"
    ea, eb = estimate(lib, a, tissue, bands, value_scale), estimate(lib, b, tissue, bands, value_scale)
    out: Dict[str, Any] = {"method": "gtex-tx-age-reference (two profiles)", "tier": "library_reference",
                           "provenance": models(lib).get("provenance"), "A": ea, "B": eb}
    if all(e.get("status") in ("ok", "outside_training_range") for e in (ea, eb)) and "outside_training_range" in (ea.get("status"), eb.get("status")):
        out["status"] = "outside_training_range"
        out["message_zh"] = "至少一份表达谱的模型读数远在训练范围之外，不据此比较。"
        return out
    if ea.get("status") == "ok" and eb.get("status") == "ok":
        la, lb = ea["latent"], eb["latent"]
        p = _phi((la["mean"] - lb["mean"]) / math.sqrt(la["sd"] ** 2 + lb["sd"] ** 2))
        out["status"] = "ok"
        out["p_a_older"] = round(p, 3)
        out["looks_older"] = "either" if abs(p - 0.5) < 0.01 else "A" if p > 0.5 else "B"
        out["confidence"] = "low" if abs(p - 0.5) < 0.1 else "medium" if abs(p - 0.5) < 0.25 else "high"
        checks = [(e["model_card"].get("cv_" + e["validation_entry"]) or {}).get("pairwise_accuracy") for e in (ea, eb)]
        checks = [c for c in checks if c is not None]
        out["pairwise_check"] = min(checks) if checks else None
        out["reader"] = ea.get("reader") if ea.get("reader") == eb.get("reader") else f"{ea.get('reader')} / {eb.get('reader')}"
    else:
        out["status"] = ea.get("status") if ea.get("status") != "ok" else eb.get("status")
    return out


def from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    tissue, bands, scale = payload.get("tissue"), payload.get("bands"), payload.get("value_scale")
    if payload.get("profile_a") is not None and payload.get("profile_b") is not None:
        got = compare_two(lib, profile_from_payload(lib, payload["profile_a"]), profile_from_payload(lib, payload["profile_b"]), tissue, bands, scale)
        if isinstance(got.get("p_a_older"), (int, float)):
            la, lb = str(payload.get("label_a") or "A"), str(payload.get("label_b") or "B")
            got["p_older_by_label"] = {la: got["p_a_older"], lb: round(1 - got["p_a_older"], 3)}
        return got
    if payload.get("expression") is not None:
        return estimate(lib, profile_from_payload(lib, payload["expression"]), tissue, bands, scale)
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    if not isinstance(text, str) and payload.get("people") is None:
        raise LKError("give expression, profile_a and profile_b, people, panel_text or panel_ref", "bad_input", 3)
    from . import compare
    from .omics_labels import relabel
    two = compare.read_two(text, payload.get("people"))
    if two and two.get("status") != "too_many_columns":
        pa, pb = compare.tx_profiles(lib, two)
        got = relabel(compare_two(lib, pa, pb, tissue, bands, scale), two["labels"], two.get("where"))
        if isinstance(got.get("p_a_older"), (int, float)):
            got["p_older_by_label"] = {two["labels"][0]: got["p_a_older"], two["labels"][1]: round(1 - got["p_a_older"], 3)}
        return got
    return estimate(lib, parse_profile(lib, text), tissue, bands, scale)


def looks_like_expression(lib: Library, text: str) -> bool:
    try:
        return parse_profile(lib, text[:3000000]).get("kind") in ("values", "bins", "ranked", "bins_unordered")
    except LKError:
        return False
