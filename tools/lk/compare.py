"""Which of two omics profiles looks older, from published per-feature age directions (a method of this library).

Transcriptomes: genes x tissue age effects from studies that did not use GTEx (data/reference/tx_age_direction_nongtex.csv.gz,
built by tools/reference/build_tx_direction.py); tissues without their own table use the across-tissue table and are
flagged low confidence. The GTEx-trained age-band model (transcriptome.py) is reported alongside as a second,
same-source estimate.

For each protein (Olink NPX) or CpG (methylation beta or M value) that both profiles have, the profile with the higher
value gets a vote towards "older" when the feature rises with age in the reference cohort, towards "younger" when it
falls; each vote is weighted by the strength of that feature's age association (|z|). No reference means are needed,
so values from any study or lab can be compared as long as both profiles were measured the same way.

References (all CC BY or CC0):
  proteins  Iona et al., Eur J Epidemiol 2025 (doi 10.1007/s10654-025-01311-z), eTable 5: China Kadoorie Biobank,
            n=2,006, Olink Explore 3072, SD change per year of age (sex, area, fasting time, temperature, plate adjusted)
  CpGs      McCartney et al., Genome Med 2020 (Generation Scotland EPIC age EWAS), Johansson et al., PLoS One 2013 (NSPHS
            450K) and Bernabeu et al., Genome Med 2023 (Generation Scotland EPIC, n=18,413), combined by inverse variance
            on the correlation scale (tools/reference/build_dnam_direction.py --with-gs23); kept: pooled P < 1e-5 and no
            source significant in the other direction. For methylation the vote is also fused with the two samples' age
            posteriors (dnam_age.py) when that was validated to help.

Standard library only.
"""

from __future__ import annotations

import csv
import gzip
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from . import store
from .library import Library, LKError

REFS = {
    "proteomics": {"file": "data/reference/olink_age_effects_merged.csv.gz",
                   "source": "inverse-variance merge of Iona et al., Eur J Epidemiol 2025 (China Kadoorie Biobank, n=2,006) and UK Biobank "
                             "Pharma Proteomics (Sun et al., Nature 2023 ST5; Eldjarn et al., Nature 2023 ST14 where Sun has no row), all CC BY",
                   "check": "constructed pairs on a public Olink cohort (MGH COVID-19, Olink Explore 1536): see docs/omics-v1.md"},
    "transcriptomics": {"file": "data/reference/tx_age_direction_nongtex.csv.gz",
                        "source": "non-GTEx age effects: Peters 2015 blood meta-analysis, Li 2026 LLFS/ILO blood, An 2025 Korean blood, Glass 2013 "
                                  "TwinsUK skin/adipose/LCL, Xu 2024 AAGMEx adipose/muscle, Su 2015, Zahn 2006, Tumasian 2021 muscle, Rodwell "
                                  "2004 kidney, Reynolds 2015 MESA monocytes/T cells (all CC BY or CC0)",
                        "check": "GTEx v10 donors outside a held-out donor list, pairs of different age bands: see docs/omics-v1.md"},
    "methylation": {"file": "data/reference/dnam_age_direction.csv.gz",
                    "source": "three blood age EWAS combined by inverse variance: McCartney et al., Genome Med 2020 (Generation Scotland, "
                              "doi 10.1186/s13073-019-0693-z; data doi 10.7488/ds/2709), Johansson et al., PLoS One 2013 (NSPHS, "
                              "doi 10.1371/journal.pone.0067378), Bernabeu et al., Genome Med 2023 (Generation Scotland, "
                              "doi 10.1186/s13073-023-01161-y; data doi 10.7488/ds/3792); all CC BY",
                    "check": "external GSE246337 (EPIC v2, 500 people; pairs within the series, random CpGs): vote 68% / 65% / 69% "
                             "with 50 / 200 / 1000 CpGs drawn; fused with the age posterior 71% / 76% / 86%"},
}
# What each vote achieved in the library's own checks (docs/omics-v1.md 2.3 and 3.5, docs/dnam-partial-age.md), shown next
# to every vote so a host can weigh it; the share's distance from 0.5 is not calibrated against these.
VOTE_CHECK = {
    "proteomics": "checked on constructed pairs of a public Olink cohort (MGH COVID-19, 600 pairs): right 76% of the time, 83% "
                  "when the two are two or more age groups apart",
    "transcriptomics": "checked on GTEx donors (pairs of different age bands): right 55% of the time with whole profiles "
                       "(46-64% by tissue) and 54% with top-400 gene lists (42-65%), against 50% by chance, i.e. close to a coin "
                       "flip; weigh your own knowledge of these genes more",
    "methylation": "checked on an external series (GSE246337, pairs, random CpGs): vote right 65-69%, fused with the age "
                   "posteriors 71-86% (more CpGs, higher)",
}
# The methylation pair readout end to end (scale judging, gates, vote, posteriors, fusion) by its confidence label, on
# the external GSE246337 with two people's betas side by side for k random CpGs (tools/reference/check_dnam_pair_scale.py
# -> dnam_pair_scale_check.json; evaluation only): share right per label (chance 0.5) and over all answered pairs.
METHYLATION_PAIR_CHECK = {20: {"low": 0.463, "medium": 0.624, "high": 0.755, "all": 0.627},
                          55: {"low": 0.519, "medium": 0.642, "high": 0.831, "all": 0.666}}


def methylation_pair_check(features_given: Any, label: Any) -> Optional[str]:
    """One sentence: how often a methylation pair call with this confidence label was right at the nearest input size."""
    if label not in ("low", "medium", "high") or not isinstance(features_given, (int, float)):
        return None
    k = min(METHYLATION_PAIR_CHECK, key=lambda x: abs(x - float(features_given)))
    row = METHYLATION_PAIR_CHECK[k]
    text = (f"end-to-end check at this input size (GSE246337, two people's betas side by side, {k} random CpGs): calls "
            f"labelled {label} were right {round(row[label] * 100)}% of the time (all calls {round(row['all'] * 100)}%, chance 50%)")
    if row[label] <= 0.55:
        text += "; close to a coin flip, so do not let it override your own reading of the sites"
    return text


# The expression vote's GTEx check per direction table and input form (docs/omics-v1.md 2.3: mean of the tissues checked
# with that table; whole profiles / top-400 lists). Below the no-skill bar (transcriptome.NO_SKILL) the vote names no
# side: its share is shown with "close to a coin flip", so it cannot pull a host towards a side it would not pick itself.
TX_VOTE_SKILL = {"blood": (0.518, 0.423), "skin": (0.583, 0.544), "adipose": (0.592, 0.603), "muscle": (0.598, 0.542),
                 "kidney": (0.605, 0.565), "brain": (0.492, 0.553), "lcl": (0.557, 0.527), "any": (0.528, 0.525)}
_CACHE: Dict[Tuple[str, str], Dict[str, Tuple[float, float, float]]] = {}
_PROTEIN_SIG_P = 2.305e-6  # the paper's Bonferroni threshold over principal components
_HAS_AB = re.compile(r"[:=：]\s*-?\.?\d[^\n]{0,40}?[,;，；]\s*[^\s:：,;()]{1,24}\s*[:=：]\s*-?\.?\d")
_NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def _p_from_z(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2))


def _load(lib: Library, modality: str) -> Dict[str, Any]:
    """proteomics / methylation: feature -> (signed weight z, raw slope, p); transcriptomics: tissue -> gene -> (z, z, p)."""
    key = (str(lib.root), modality)
    if key in _CACHE:
        return _CACHE[key]
    path = lib.root / REFS[modality]["file"]
    if not path.is_file():
        raise LKError(f"reference {REFS[modality]['file']} is missing from this library", "library_broken")
    table: Dict[str, Any] = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if modality == "proteomics":
                z = float(r["z"])
                p = _p_from_z(z)
                if p < 0.05:
                    table[r["assay"]] = (z, float(r["sd_per_year"]), p)
            elif modality == "transcriptomics":
                z = float(r["z"])
                table.setdefault(r["tissue"], {})[r["gene"]] = (z, z, _p_from_z(z))
            else:
                slope = r.get("m_per_year")
                table[r["cpg"]] = (float(r["z"]), float(slope) if slope else 0.0, 0.0)
    _CACHE[key] = table
    return table


TX_TABLE_TISSUE = [("whole_blood", "blood"), ("blood", "blood"), ("skin", "skin"), ("adipose", "adipose"), ("muscle", "muscle"),
                   ("kidney", "kidney"), ("brain", "brain"), ("cells_ebv", "lcl"), ("lcl", "lcl"), ("monocyte", "monocyte"),
                   ("t_cell", "t_cell"), ("t cell", "t_cell")]


def tx_table_for(lib: Library, tissue: Optional[str]) -> Tuple[str, bool]:
    """(table tissue, has its own table) for a caller's tissue; 'any' = across-tissue fallback."""
    from . import transcriptome
    key, _ = transcriptome.resolve_tissue(lib, tissue) if tissue else (None, [])
    name = key or re.sub(r"[^a-z0-9]+", "_", str(tissue or "").casefold())
    for prefix, t in TX_TABLE_TISSUE:
        if name.startswith(prefix.replace(" ", "_")):
            return t, True
    return "any", False


_LAB = (r"(?:(?:sample|participant|person|subject|donor|individual|patient|profile)[ _-]?)?(?:[A-Za-z]|\d{1,2})|[甲乙]|"
        r"(?:样本|患者|受试者)?[甲乙AB12]")
_INLINE = re.compile(rf"(?<![A-Za-z0-9_.\-])([A-Za-z][A-Za-z0-9_.\-]*)\s*\(\s*({_LAB})\s*[:=：]\s*({_NUM})\s*[,;，；]\s*({_LAB})\s*[:=：]\s*({_NUM})", re.I)
_CG_INLINE = re.compile(rf"\b(cg\d{{8}})(?:_[A-Za-z]{{2}}\d+)?\b[^\n]{{0,300}}?(?<![A-Za-z0-9_])({_LAB})\s*[:=：]\s*({_NUM})\s*[,;，；]\s*({_LAB})\s*[:=：]\s*({_NUM})", re.I)  # one line only
_CG_ID = re.compile(r"cg\d{8}", re.I)
_ENSEMBL = re.compile(r"ENS[A-Z]*G\d+(?:\.\d+)?", re.I)


def feature_key(name: str) -> str:
    """Comparison key of a feature name: CpG ids as 'cg' + digits whatever the case, other names in upper case."""
    s = str(name).strip()
    m = _CG_ID.match(s)
    if m and re.fullmatch(r"cg\d{8}(?:_[A-Za-z]{2}\d+)?", s, re.I):
        return "cg" + s[2:10]
    return s.upper()


def _short_label(label: str) -> str:
    from .panel import short_label  # the engine's one label rule: keyword dropped, case kept
    return short_label(label)


def _ordered(la: str, lb: str, a: float, b: float) -> Tuple[str, str, float, float]:
    from .omics_labels import order_labelled_pair
    la, lb = _short_label(la), _short_label(lb)
    return (lb, la, b, a) if order_labelled_pair(la, lb) else (la, lb, a, b)


def read_inline(text: str) -> Optional[Dict[str, Any]]:
    """Labelled pairs on one line: 'ELN (A: 0.31, B: -0.12)', 'cg16867657 ... A: 0.73, B: 0.54', in any label order."""
    if not _HAS_AB.search(text):  # the lazy scans below are slow on long text without any labelled value
        return None
    pairs: Dict[str, Tuple[float, float]] = {}
    labels: Dict[Tuple[str, str], int] = {}
    for rx in (_CG_INLINE, _INLINE):
        for m in rx.finditer(text):
            name = feature_key(m.group(1))
            if rx is _INLINE and name.startswith("cg"):
                continue
            la, lb, a, b = _ordered(m.group(2), m.group(4), float(m.group(3)), float(m.group(5)))
            if la == lb:
                continue
            pairs.setdefault(name, (a, b))
            labels[(la, lb)] = labels.get((la, lb), 0) + 1
    if len(pairs) < 2:
        return None
    (la, lb), _ = max(labels.items(), key=lambda kv: kv[1])
    return {"layout": "inline", "labels": [la, lb], "pairs": pairs,
            "where": {"A": f"value labelled '{la}' in each 'name (label: value, label: value)'",
                      "B": f"value labelled '{lb}' in each 'name (label: value, label: value)'"}}


def _cells(line: str) -> List[str]:
    line = line.strip().strip("|")
    parts = re.split(r"\t|\s*[|,;]\s*", line) if re.search(r"[\t|,;]", line) else line.split()
    return [c.strip() for c in parts if c.strip()]


def read_columns(text: str) -> Optional[Dict[str, Any]]:
    """A table with a name column and two numeric columns ('gene<TAB>A<TAB>B', 'gene_id gene A B', 'cg... 0.5 0.6').
    The header row, when present, gives the labels; otherwise the columns are A and B in order."""
    if len(text) > 4_000_000:
        return None
    header: Optional[List[str]] = None
    rows: List[Tuple[List[str], List[float]]] = []
    tails: Dict[int, int] = {}
    for line in text.splitlines():
        cells = _cells(line)
        if not cells:
            continue
        k = 0
        while k < len(cells) and re.fullmatch(_NUM, cells[-1 - k]):
            k += 1
        if 2 <= k < len(cells):
            rows.append((cells[:-k], [float(x) for x in cells[-k:]]))
            tails[k] = tails.get(k, 0) + 1
        elif k == 0 and not rows and len(cells) >= 3:
            header = cells
    if len(rows) < 5:
        return None
    k, n = max(tails.items(), key=lambda kv: kv[1])
    if n < 0.8 * len(rows):
        return None
    if k != 2:
        names = [next((c for c in reversed(n) if not _ENSEMBL.fullmatch(c)), n[-1]) for n, _ in rows]
        return {"layout": "columns", "status": "too_many_columns", "columns": k, "names": names}
    pairs: Dict[str, Tuple[float, float]] = {}
    for names, vals in rows:
        if len(vals) != 2:
            continue
        name = next((c for c in reversed(names) if not _ENSEMBL.fullmatch(c)), names[-1])
        pairs.setdefault(feature_key(name), (vals[0], vals[1]))
    labels = [_short_label(h) for h in header[-2:]] if header and len(header) >= 3 else ["A", "B"]
    where = {"A": f"column '{header[-2]}'" if header and len(header) >= 3 else "first numeric column",
             "B": f"column '{header[-1]}'" if header and len(header) >= 3 else "second numeric column"}
    from .omics_labels import order_labelled_pair
    if order_labelled_pair(labels[0], labels[1]):
        pairs = {f: (b, a) for f, (a, b) in pairs.items()}
        labels, where = [labels[1], labels[0]], {"A": where["B"], "B": where["A"]}
    return {"layout": "columns", "labels": labels, "pairs": pairs, "where": where}


def read_two(text: Any, people: Any = None) -> Optional[Dict[str, Any]]:
    """Two profiles in a text, whatever the layout: inline labelled pairs, a two-column table, or two labelled sections
    ({'layout': 'blocks', 'texts': [a, b]}). A and B follow the real labels, not the order of appearance."""
    from .omics_labels import two_people
    if people is not None:
        got = two_people("", people)
        return {"layout": "blocks", **got} if got else None
    if not isinstance(text, str):
        return None
    for reader in (read_inline, read_columns):
        got = reader(text)
        if got:
            return got
    got = two_people(text)
    return {"layout": "blocks", **got} if got else None


def parse_pairs(text: str, people: Any = None) -> Dict[str, Tuple[float, float]]:
    """Feature -> (value A, value B) from any two-profile layout read_two understands."""
    got = read_two(text, people)
    if not got or got.get("status"):
        return {}
    if got["layout"] != "blocks":
        return got["pairs"]
    a, b = (_single(x) for x in got["texts"])
    return {k: (a[k], b[k]) for k in a if k in b}


def _single(text: str) -> Dict[str, float]:
    """Feature -> value in one profile: 'NAME (0.3)', 'NAME: 0.3', 'NAME = 0.3', 'NAME<TAB>0.3', 'NAME 0.3'; CpG ids in
    any case and any arrangement the methylation reader understands."""
    from .dnam_age import parse_values, looks_like_methylation
    if looks_like_methylation(text):
        return {feature_key(k): v for k, v in parse_values(text).items()}
    out: Dict[str, float] = {}
    for m in re.finditer(rf"(?<![A-Za-z0-9_.\-])([A-Za-z][A-Za-z0-9_.\-]*)\s*(?:\(\s*|[:=：\t]\s*|[ ]+)({_NUM})(?![\d.])", text):
        out.setdefault(feature_key(m.group(1)), float(m.group(2)))
    return out


def _methylation_on_m(lib: Library, pairs: Dict[str, Tuple[float, float]], scales: Optional[List[Optional[str]]] = None,
                      full: Optional[List[Dict[str, float]]] = None
                      ) -> Tuple[Optional[Dict[str, Tuple[float, float]]], Dict[str, Any]]:
    """Both samples on the M scale, each judged on its own (one may be percent and the other beta); a CpG dropped from
    either side (out of its scale, NaN) leaves the vote. Before any vote both samples pass the same gates as a single
    sample's age posterior (dnam_age.gate: scale, values off their scale, degenerate values, misfit to blood); when
    either fails, None (the whole comparison abstains) and the reasons in info["gate"]."""
    from . import dnam_age
    scales = scales or [None, None]
    raw = [{k: v[i] for k, v in pairs.items() if k.startswith("cg")} for i in (0, 1)]
    # the gates judge each sample on all of its own CpGs, not only on the CpGs the two share: the shared subset of two
    # differently selected profiles can sit on one side of the range and look degenerate when neither sample is
    if full and len(full) == 2 and all(full):
        whole = [{k: v for k, v in full[i].items() if k.startswith("cg")} or raw[i] for i in (0, 1)]
    else:
        whole = raw
    gates = [dnam_age.gate(lib, whole[i], scales[i]) for i in (0, 1)]
    shared, shared_why, shared_name = None, "", None
    if (not any(scales) and all(g["status"] != "failed" for g in gates)
            and not (gates[0]["status"] == gates[1]["status"] == "ok" and gates[0]["scale"] == gates[1]["scale"])):
        shared, shared_why = _shared_scale(lib, whole)
        if shared not in (None, "ambiguous"):
            on_shared = [dnam_age.gate(lib, whole[i], shared) for i in (0, 1)]
            if any(g["status"] == "failed" for g in on_shared):
                # on the one scale the pair can be on, a sample does not fit the age reference: no age posterior, but
                # the direction vote (which passed the gates before) still compares the two on that one scale
                shared_why += f"；按 {shared} 读时有一份与血液参考对不上，不给年龄后验，只比较方向"
                shared_name, shared = shared, "ambiguous"
            else:
                gates = on_shared
    info: Dict[str, Any] = {"A": {"judged": gates[0]["scale"], "reason_zh": shared_why or gates[0]["scale_reason_zh"]},
                            "B": {"judged": gates[1]["scale"], "reason_zh": shared_why or gates[1]["scale_reason_zh"]},
                            "gate": {"A": gates[0]["status"], "B": gates[1]["status"]}}
    info["_posteriors"] = [g.get("posterior") for g in gates]
    if shared not in (None, "ambiguous"):
        info["_scales"] = [shared, shared]
    failed = [(side, g) for side, g in zip("AB", gates) if g["status"] == "failed"]
    if failed:
        info["failed_zh"] = "；".join(f"{side}：{g['message_zh']}" for side, g in failed)
        return None, info
    if shared == "ambiguous":
        # the two allow the same readings and even together cannot tell which: compare them on one reading (the
        # direction of each CpG's difference is the same on any one monotone scale); no age posterior, which needs the scale
        name = shared_name if shared_name else sorted(dnam_age._readings(whole[0]))[0]
        ma, mb = (dnam_age._convert({k: v[i] for k, v in pairs.items() if k.startswith("cg")}, name) for i in (0, 1))
        info["assumed_same_scale"] = True
        info["assumed_scale"] = name
        info["A"]["judged"] = info["B"]["judged"] = name
        info["_posteriors"] = [None, None]
        info["_no_posterior"] = True
        return {k: (ma[k], mb[k]) for k in ma if k in mb}, info
    if all(g["status"] == "ok" for g in gates):
        ma, mb = gates[0]["m"], gates[1]["m"]
        return {k: (ma[k], mb[k]) for k in ma if k in mb}, info
    # one sample's scale is known and the other's range allows that same scale (too few CpGs in the age model to decide
    # between readings): read the second on the first's scale, and say so
    kinds = [g["status"] for g in gates]
    if sorted(kinds) == ["ok", "scale_unknown"]:
        known = gates[kinds.index("ok")]
        other_i = kinds.index("scale_unknown")
        if known["scale"] in (gates[other_i].get("readings") or []):
            other_vals = {k: v[other_i] for k, v in pairs.items() if k.startswith("cg")}
            m_other = dnam_age._convert(other_vals, known["scale"])
            m_known = known["m"]
            info["assumed_same_scale"] = True
            info["assumed_scale"] = known["scale"]
            ma, mb = (m_known, m_other) if other_i == 1 else (m_other, m_known)
            return {k: (ma[k], mb[k]) for k in ma if k in mb}, info
    # the reference cannot tell the scale of either sample (e.g. none of the CpGs is in the age model): only when
    # both samples allow exactly the same readings, were stated the same way and are not degenerate are they taken
    # to share one scale; the vote then only compares them, and the output says so
    if (all(g["status"] == "scale_unknown" for g in gates) and gates[0]["readings"] == gates[1]["readings"]
            and scales[0] == scales[1]):
        info["assumed_same_scale"] = True
        return {k: v for k, v in pairs.items() if k.startswith("cg")}, info
    info["failed_zh"] = "；".join(f"{side}：{g['scale_reason_zh']}" for side, g in zip("AB", gates) if g["status"] != "ok")
    return None, info


def _shared_scale(lib: Library, whole: List[Dict[str, float]]) -> Tuple[Optional[str], str]:
    """One scale for two samples given side by side whose numbers allow exactly the same readings (for example both
    all within 0-1: beta or M): (scale, reason), ("ambiguous", reason) or (None, "") when the ranges differ (each is
    then read on its own, e.g. one in percent and one in beta). Two columns of one table are one assay's numbers; read
    one sample as beta and the other as M and every comparison between them is between scales, not ages. Judged on
    both samples' CpGs together (the sum of each sample's misfit to the blood reference under a reading), by the
    single-sample rule: the better reading must fit clearly better (dnam_age.judge_scale's 0.6 ratio)."""
    from . import dnam_age
    ra, rb = dnam_age._readings(whole[0]), dnam_age._readings(whole[1])
    if not ra or set(ra) != set(rb):
        return None, ""
    if len(ra) == 1:
        name = next(iter(ra))
        return name, f"两份数值范围相同，只能读作 {name}"
    dnam_age._CACHE_KNOTS[0] = dnam_age.load_meta(lib)["knots"]
    params = dnam_age.load_params(lib, set(whole[0]) | set(whole[1]))
    fit = {name: dnam_age._misfit(ra[name], params) + dnam_age._misfit(rb[name], params) for name in ra}
    ranked = sorted(fit.items(), key=lambda kv: kv[1])
    best, second = ranked[0], ranked[1]
    if best[1] < 0.6 * second[1]:
        return best[0], (f"两份数值范围相同（{'/'.join(sorted(ra))}），同一张表的两列按同一量纲读；两份合起来按哪种读法更贴合血液参考判断为 "
                         f"{best[0]}（偏离合计 {best[1]:.2f} 对 {second[1]:.2f}）")
    return "ambiguous", (f"两份数值范围相同（{'/'.join(sorted(ra))}），合起来也判断不了量纲（偏离合计 {best[1]:.2f} 对 {second[1]:.2f}）："
                         "按同一量纲只比较方向，不给年龄后验")


def compare_age(lib: Library, pairs: Dict[str, Tuple[float, float]], modality: Optional[str] = None,
                tissue: Optional[str] = None, scales: Optional[List[Optional[str]]] = None,
                full: Optional[List[Dict[str, float]]] = None) -> Dict[str, Any]:
    if not pairs:
        return {"status": "input_problem", "message_zh": "没有读到两份可以逐项比较的数值（例如 ELN (A: 0.3, B: -0.1) 或两段 Participant A/B）。"}
    if modality is None:
        modality = "methylation" if sum(k.startswith("cg") for k in pairs) > len(pairs) / 2 else "proteomics"
    if modality not in REFS:
        raise LKError("modality must be proteomics, methylation or transcriptomics", "bad_input", 3)
    table_tissue, own_table = None, True
    raw_pairs, scale_info = pairs, None
    if modality == "methylation":  # vote on the M scale: each sample converted from its own scale first
        pairs, scale_info = _methylation_on_m(lib, pairs, scales, full)
        posteriors = scale_info.pop("_posteriors", None)
        no_posterior = scale_info.pop("_no_posterior", False)
        scales = scale_info.pop("_scales", None) or scales
        if pairs is None:
            return {"method": "age-direction vote (methylation)", "status": "abstained", "scale": scale_info, **lib.stamp(),
                    "message_zh": "两份甲基化数据至少有一份过不了单份估计的同一套检查（量纲、超出量纲的数值、数值几乎相同、"
                                  "与血液参考对不上），不投票、不给方向：" + scale_info.get("failed_zh", "")}
    if modality == "transcriptomics":
        table_tissue, own_table = tx_table_for(lib, tissue)
        ref = _load(lib, modality).get(table_tissue, {})
    else:
        ref = _load(lib, modality)
    present = [(k, a, b) for k, (a, b) in pairs.items() if k in ref and a == a and b == b and abs(a) != float("inf") and abs(b) != float("inf")]
    strict = {"proteomics": _PROTEIN_SIG_P, "transcriptomics": 2.7e-3}.get(modality, 1.0)  # transcripts: |z| >= 3
    used = [x for x in present if ref[x[0]][2] < strict]
    low_confidence = False
    if len(used) < 5 and len(present) >= 5:  # too few strongly age-related features: fall back to nominal ones, say so
        used, low_confidence = present, True
    if modality == "transcriptomics" and not own_table:
        low_confidence = True
    head = {"method": f"age-direction vote ({modality})",
            "label_zh": "本库的方法：按已发表队列里每项随年龄升降的方向投票（不是已发表时钟，只比较谁更“老”，不估年龄）",
            "reference": REFS[modality]["source"], "independent_check": REFS[modality]["check"], **lib.stamp()}
    if modality == "transcriptomics":
        head.update({"tissue": tissue, "reference_table": table_tissue, "tissue_specific_table": own_table,
                     "provenance": "different_cohorts (no GTEx)"})
    if len(used) < 5:
        return {**head, "status": "input_problem",
                "message_zh": f"两份数据里能在参考表中找到的只有 {len(used)} 项，至少要 5 项。", "features_given": len(pairs)}
    older_a = sum(abs(ref[k][0]) for k, a, b in used if (a > b) == (ref[k][0] > 0) and a != b)
    older_b = sum(abs(ref[k][0]) for k, a, b in used if (a < b) == (ref[k][0] > 0) and a != b)
    total = older_a + older_b
    share_a = older_a / total if total else 0.5
    top = sorted(used, key=lambda x: -abs(ref[x[0]][0]))[:8]
    age_post = None
    if modality == "methylation":
        age_post = ({"status": "not_computed", "message_zh": (scale_info or {}).get("A", {}).get("reason_zh") or "量纲不明，不给年龄后验"}
                    if no_posterior else _age_posterior(lib, raw_pairs, share_a, scales, posteriors))
    p_a = None
    if age_post and age_post.get("status") == "ok":
        p_a = age_post.get("p_A_older_fused", age_post.get("p_A_older_posterior"))
    score = p_a if age_post and age_post.get("p_A_older_fused") is not None else share_a
    looks = lean(score, [(abs(ref[k][0]), (a > b) == (ref[k][0] > 0)) for k, a, b in top if a != b])
    near = near_equal(score)
    if near:
        looks = "either"
    return {**head, "status": "ok",
            "outputs": {"looks_older": looks, "confidence": confidence(score),
                        **({"near_equal": True, "near_equal_zh": f"两份几乎相同，倾向任一方，把握很低（P={round(score, 3)}）"} if near else {}),
                        "weighted_share_for_A_older": round(share_a, 3),
                        **({"p_A_older": p_a} if p_a is not None else {}),
                        "features_used": len(used), "features_given": len(pairs), "low_confidence": low_confidence},
            **({"age_posterior": age_post} if age_post else {}),
            **({"scale": scale_info} if scale_info else {}),
            "strongest_features": [{"feature": k, "A": a, "B": b, "rises_with_age": ref[k][0] > 0,
                                    "points_to": ("A" if (a > b) == (ref[k][0] > 0) else "B") if a != b else "neither"}
                                   for k, a, b in top],
            "caveats_zh": (["这个组织没有专属的年龄方向表，改用跨组织合并表投票，把握较低。"] if modality == "transcriptomics" and not own_table else []) +
                          (["强年龄相关的项目不到 5 个，改用名义显著（P<0.05）的项目投票，把握较低。"] if low_confidence and own_table else []) +
                          (["两份甲基化数据的量纲各自判断不了，但数值范围相同，按同一量纲直接比较；若两份量纲其实不同，结果不可信。"]
                           if (scale_info or {}).get("assumed_same_scale") else []) + ["两份数据必须用同一平台、同样的标准化方法测得，否则差别可能来自批次而不是年龄。",
                           "looks_older 给出倾向的一方；得分离 0.5 越近把握越低（见 confidence），离 0.5 不到 0.01 时写 either（两份几乎相同，倾向任一方）。不给具体年龄，也不是生物年龄。",
                           f"独立核对（核对数据与参考队列不重叠）：{REFS[modality]['check']}。"]}


def lean(score: float, tiebreak: List[Tuple[float, bool]] = ()) -> str:
    """The side a score for A leans to; an exact 0.5 is broken by the strongest feature that points somewhere, then A."""
    if score > 0.5:
        return "A"
    if score < 0.5:
        return "B"
    for _w, to_a in sorted(tiebreak, key=lambda x: -x[0]):
        return "A" if to_a else "B"
    return "A"


def near_equal(score: Any) -> bool:
    """A score so close to 0.5 that no side is named (identical or constant profiles); same rule as assess._near_half."""
    return isinstance(score, (int, float)) and abs(float(score) - 0.5) < 0.01


def confidence(score: float) -> str:
    """How far a share or probability for A is from 0.5: low (< 0.1), medium (< 0.25), high."""
    d = abs(float(score) - 0.5)
    return "low" if d < 0.1 else "medium" if d < 0.25 else "high"


def _tx_levels(profile: Dict[str, Any]) -> Tuple[Dict[str, float], bool]:
    """gene -> comparable level from one parsed expression profile; True when an absent gene means 'lower than listed'."""
    kind = profile.get("kind")
    if kind == "values":
        return dict(profile["values"]), False
    if kind == "bins":
        bins = profile["bins"]
        return {g: float(len(bins) - i) for i, b in enumerate(bins) for g in b}, False
    if kind == "ranked":
        r = profile["ranked"]
        return {g: float(len(r) - i) for i, g in enumerate(r) if g}, True
    return {}, False


def compare_transcriptomes(lib: Library, pa: Dict[str, Any], pb: Dict[str, Any], tissue: Optional[str], bands: Any = None) -> Dict[str, Any]:
    from . import transcriptome
    la, ca = _tx_levels(pa)
    lb, cb = _tx_levels(pb)
    keys = set(la) | set(lb) if (ca and cb) else set(la) & set(lb)
    pairs = {k: (la.get(k, 0.0), lb.get(k, 0.0)) for k in keys}
    out = compare_age(lib, pairs, "transcriptomics", tissue)
    out["input"] = {"A": pa.get("kind"), "B": pb.get("kind"), "genes_compared": len(pairs)}
    from .transcriptome import NO_SKILL
    table = out.get("reference_table") or tx_table_for(lib, tissue)[0]
    checks = TX_VOTE_SKILL.get(table, TX_VOTE_SKILL["any"])
    check = checks[1] if "ranked" in (pa.get("kind"), pb.get("kind")) else checks[0]
    out["vote_check"] = {"pairwise_accuracy": check, "table": table, "no_skill_bar": NO_SKILL}
    if out.get("status") == "ok" and check < NO_SKILL and isinstance(out.get("outputs"), dict):
        o = dict(out["outputs"])
        o["vote_lean_withheld"] = o.get("looks_older")
        o["looks_older"] = "no_lean"
        o["confidence"] = "none"
        out["outputs"] = o
        out["vote_check"]["withheld_zh"] = (f"年龄方向投票在 GTEx 上对这种输入（表 {table}）判对 {check:.0%}，低于门槛 {NO_SKILL:.0%}"
                                            "（随机 50%）：接近抛硬币，不给倾向。")
    if tissue:
        model = transcriptome.compare_two(lib, pa, pb, tissue, bands)
        out["gtex_model"] = {k: model.get(k) for k in ("status", "p_a_older", "looks_older", "confidence", "pairwise_check", "reader", "provenance")
                             if model.get(k) is not None}
        if model.get("status") == "ok":
            out["gtex_model"]["A"] = {k: model["A"].get(k) for k in ("outputs", "model_used", "input")}
            out["gtex_model"]["B"] = {k: model["B"].get(k) for k in ("outputs", "model_used", "input")}
        else:  # why the second signal is missing (one profile abstained or is outside the training range)
            why = model.get("message_zh") or "；".join(
                f"{side}：{(model.get(side) or {}).get('reason_zh') or (model.get(side) or {}).get('message_zh')}"
                for side in ("A", "B") if (model.get(side) or {}).get("status") != "ok")
            out["gtex_model"]["message_zh"] = why or None
    else:
        out["gtex_model"] = {"status": "tissue_needed", "message_zh": "给出组织后还会附上 GTEx 训练的年龄段模型（同源不同人）。"}
    out["signals"] = tx_signals(out)
    if out["signals"].get("disagree_zh"):
        out.setdefault("caveats_zh", []).append(out["signals"]["disagree_zh"])
    return out


def tx_signals(out: Dict[str, Any]) -> Dict[str, Any]:
    """Both signals of a two-expression-profile comparison side by side: the age-direction vote (non-GTEx cohorts) and the
    GTEx-trained model. Each says which side it leans to; when they lean to opposite sides that is written out."""
    vote = {"status": out.get("status")}
    o = out.get("outputs") or {}
    if out.get("status") == "ok":
        vote.update({"looks_older": o.get("looks_older"), "weighted_share_for_A_older": o.get("weighted_share_for_A_older"),
                     "confidence": o.get("confidence")})
    gm = out.get("gtex_model") or {}
    gtex = {"status": gm.get("status")}
    if gm.get("status") == "ok":
        gtex.update({"looks_older": gm.get("looks_older"), "p_A_older": gm.get("p_a_older"), "confidence": gm.get("confidence")})
    res: Dict[str, Any] = {"vote": vote, "gtex_model": gtex}
    sides = [x.get("looks_older") for x in (vote, gtex) if x.get("looks_older") in ("A", "B")]
    if len(sides) == 2:
        res["agree"] = sides[0] == sides[1]
        if not res["agree"]:
            res["disagree_zh"] = (f"两个信号方向相反：年龄方向投票倾向 {vote['looks_older']} 更老（A 更老的加权占比 "
                                  f"{vote.get('weighted_share_for_A_older')}），GTEx 训练的模型倾向 {gtex['looks_older']} 更老"
                                  f"（P(A 更老) {gtex.get('p_A_older')}）。两个信号不一致：按 GTEx 训练模型的方向作答，把握很低。")
    return res


def tx_by_label(out: Dict[str, Any], labels: List[str]) -> Dict[str, Any]:
    """Real-label keys for both signals of an expression comparison (after relabel): the vote share and, when the
    GTEx model ran, its probability, as p_older_by_label."""
    la, lb = labels[0], labels[1]
    name = {"A": la, "B": lb, "either": None}
    o = out.get("outputs")
    if isinstance(o, dict) and isinstance(o.get("weighted_share_for_A_older"), (int, float)):
        o = dict(o)
        o["weighted_share_for_older_by_label"] = {la: o["weighted_share_for_A_older"], lb: round(1 - o["weighted_share_for_A_older"], 3)}
        out["outputs"] = o
    gm = out.get("gtex_model")
    if isinstance(gm, dict) and isinstance(gm.get("p_a_older"), (int, float)):
        gm = dict(gm)
        gm["p_older_by_label"] = {la: gm["p_a_older"], lb: round(1 - gm["p_a_older"], 3)}
        if gm.get("looks_older") in name:
            gm["looks_older_label"] = name[gm["looks_older"]]
        out["gtex_model"] = gm
        if isinstance(out.get("outputs"), dict):  # the only probability of the pair: from the GTEx model
            out["outputs"] = {**out["outputs"], "p_older_by_label": gm["p_older_by_label"], "p_older_source": "gtex_model"}
    sig = out.get("signals")
    if isinstance(sig, dict):
        sig = {k: (dict(v) if isinstance(v, dict) else v) for k, v in sig.items()}
        for k in ("vote", "gtex_model"):
            if isinstance(sig.get(k), dict) and sig[k].get("looks_older") in name:
                sig[k]["looks_older_label"] = name[sig[k]["looks_older"]]
        if sig.get("disagree_zh"):
            sig["disagree_zh"] = (f"两个信号方向相反：年龄方向投票倾向 {sig['vote'].get('looks_older_label')} 更老，GTEx 训练的模型倾向 "
                                  f"{sig['gtex_model'].get('looks_older_label')} 更老（P({sig['gtex_model'].get('looks_older_label')} 更老) "
                                  f"{gm['p_older_by_label'][sig['gtex_model'].get('looks_older_label')] if isinstance(gm, dict) and gm.get('p_older_by_label') else '?'}）。"
                                  "两个信号不一致：按 GTEx 训练模型的方向作答，把握很低。")
            out["caveats_zh"] = [c for c in (out.get("caveats_zh") or []) if not c.startswith("两个信号方向相反")] + [sig["disagree_zh"]]
        out["signals"] = sig
    return out


def _age_posterior(lib: Library, pairs: Dict[str, Tuple[float, float]], share_a: float,
                   scales: Optional[List[Optional[str]]] = None, posteriors: Optional[List[Any]] = None) -> Optional[Dict[str, Any]]:
    """Both samples' age posteriors (dnam_age, each sample on its own scale) and P(A older), fused with the vote when
    that was validated to help."""
    from . import dnam_age
    try:
        a = {k: v[0] for k, v in pairs.items() if k.startswith("cg")}
        b = {k: v[1] for k, v in pairs.items() if k.startswith("cg")}
        got = dnam_age.compare_pair(lib, a, b, share_a, scales=scales, posteriors=posteriors)
    except LKError as exc:
        return {"status": "not_computed", "message_zh": str(exc)}
    if got and got.get("status") == "ok":
        got["label_zh"] = ("两份样本各自的年龄后验（本库参考模型）及 A 更老的概率；"
                           + ("与方向投票按外部标定的权重融合后决定 looks_older。" if got.get("p_A_older_fused") is not None
                              else "融合在标定中没有比投票更好，looks_older 仍按投票。"))
    return got


def omics_share(lib: Library, names: List[str]) -> float:
    """Share of feature names that are CpG ids, gene symbols or Olink assays (a lab table scores near 0)."""
    from . import proteome, transcriptome
    names = list(dict.fromkeys(str(n) for n in names))
    if not names:
        return 0.0
    g = transcriptome.genes(lib)
    hit = sum(1 for n in names if _CG_ID.fullmatch(n[:10]) or g.norm(n) or proteome.norm_name(lib, n))
    return hit / len(names)


def decide_modality(lib: Library, two: Dict[str, Any], modality: Optional[str], tissue: Optional[str]) -> str:
    """methylation | transcriptomics | proteomics for two profiles: the caller's word first, then CpG ids, then a tissue
    (only expression has one), then whether nearly every named feature is an Olink assay."""
    if modality:
        return modality
    from . import proteome, transcriptome
    if two["layout"] == "blocks":
        names = [k for t in two["texts"] for k in _single(t)]
    else:
        names = list(two["pairs"])
    if names and sum(1 for k in names if k.startswith("cg")) > len(names) / 2:
        return "methylation"
    if tissue:
        return "transcriptomics"
    if two["layout"] == "blocks":
        kinds = [transcriptome.parse_profile(lib, t).get("kind") for t in two["texts"]]
        if all(k in ("bins", "ranked", "bins_unordered") for k in kinds):
            return "transcriptomics"
    g = transcriptome.genes(lib)
    n_gene = sum(1 for k in set(names) if g.norm(k))
    n_prot = sum(1 for k in set(names) if proteome.norm_name(lib, k))
    return "proteomics" if n_prot >= 0.6 * max(n_gene, 1) else "transcriptomics"


def tx_profiles(lib: Library, two: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Two expression profiles (values, bins or ranked) from what read_two found."""
    from . import transcriptome
    if two["layout"] == "blocks":
        return transcriptome.parse_profile(lib, two["texts"][0]), transcriptome.parse_profile(lib, two["texts"][1])
    g = transcriptome.genes(lib)
    va: Dict[str, float] = {}
    vb: Dict[str, float] = {}
    for k, (a, b) in two["pairs"].items():
        n = g.norm(k)
        if n and n not in va:
            va[n], vb[n] = a, b
    kind = "values" if len(va) >= 1 else None
    return {"kind": kind, "values": va}, {"kind": kind, "values": vb}


def pairs_of(lib: Library, two: Dict[str, Any], modality: str) -> Dict[str, Tuple[float, float]]:
    """Feature -> (A, B) for a vote; protein names normalised to the reference's assay names."""
    if two["layout"] == "blocks":
        a, b = (_single(x) for x in two["texts"])
        pairs = {k: (a[k], b[k]) for k in a if k in b}
    else:
        pairs = dict(two["pairs"])
    if modality == "proteomics":
        from . import proteome
        named: Dict[str, Tuple[float, float]] = {}
        for k, v in pairs.items():
            named.setdefault(proteome.norm_name(lib, k) or k, v)
        pairs = named
    return pairs


def compare_two_profiles(lib: Library, two: Dict[str, Any], modality: Optional[str], tissue: Optional[str],
                         bands: Any = None) -> Dict[str, Any]:
    """Which of two profiles looks older, with the real labels: the vote, plus the GTEx model (expression), the
    OrganAge difference (Olink) or both age posteriors (methylation)."""
    from . import proteome
    from .omics_labels import relabel
    if two.get("status") == "too_many_columns":
        return {"status": "input_problem", "message_zh": f"表格里每行有 {two['columns']} 列数值；一次只比较两份，请用 people 分别传入。"}
    modality = decide_modality(lib, two, modality, tissue)
    if modality == "transcriptomics":
        pa, pb = tx_profiles(lib, two)
        out = compare_transcriptomes(lib, pa, pb, tissue, bands)
    else:
        pairs = pairs_of(lib, two, modality)
        scales, full = None, None
        if modality == "methylation" and two["layout"] == "blocks":
            from .dnam_age import percent_marked
            scales = ["percent" if percent_marked(t) else None for t in two["texts"]]
            full = [_single(t) for t in two["texts"]]
        out = compare_age(lib, pairs, modality, scales=scales, full=full)
        if modality == "proteomics" and out.get("status") == "ok":
            rel = proteome.relative_pair(lib, {k: v[0] for k, v in pairs.items()}, {k: v[1] for k, v in pairs.items()})
            if rel:
                out["organage_difference"] = rel
    out["modality"] = modality
    out["layout"] = two["layout"]
    out = relabel(out, two["labels"], two.get("where"))
    return tx_by_label(out, two["labels"]) if modality == "transcriptomics" else out


def compare_from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    out = _compare_from_payload(lib, payload)
    if payload.get("prior_age") not in (None, "", []):
        out = {**out, "prior_not_used_zh": "prior_age 只用于单份甲基化样本的年龄后验；两人比较不使用先验，本结果没有采用。"}
    return out


def _compare_from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    from . import transcriptome
    modality = payload.get("modality")
    if modality is not None and modality not in REFS:
        raise LKError("modality must be proteomics, methylation or transcriptomics", "bad_input", 3)
    tissue = payload.get("tissue")
    if payload.get("profile_a") is not None and payload.get("profile_b") is not None:
        a, b = payload["profile_a"], payload["profile_b"]
        labels = [str(payload.get("label_a") or "A"), str(payload.get("label_b") or "B")]
        if modality == "transcriptomics" or (tissue and modality is None):
            pa, pb = transcriptome.profile_from_payload(lib, a), transcriptome.profile_from_payload(lib, b)
            from .omics_labels import relabel
            return tx_by_label(relabel({**compare_transcriptomes(lib, pa, pb, tissue, payload.get("bands")), "modality": "transcriptomics"},
                                       labels), labels)
        if not isinstance(a, dict) or not isinstance(b, dict):
            raise LKError("profile_a and profile_b must be objects {feature: value}", "bad_input", 3)
        try:
            a = {feature_key(k): float(v) for k, v in a.items()}
            b = {feature_key(k): float(v) for k, v in b.items()}
        except (TypeError, ValueError) as exc:
            raise LKError(f"profile values must be numbers: {exc}", "bad_input", 3) from exc
        two = {"layout": "objects", "labels": labels, "pairs": {k: (a[k], b[k]) for k in a if k in b},
               "where": {"A": "profile_a", "B": "profile_b"}}
        return compare_two_profiles(lib, two, modality, tissue, payload.get("bands"))
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    if text is None and payload.get("people") is None:
        raise LKError("give panel_ref, panel_text, people, or profile_a and profile_b", "bad_input", 3)
    two = read_two(text, payload.get("people"))
    if not two:
        return {"status": "input_problem", "message_zh": _why_not_two(text, payload.get("people"))}
    return compare_two_profiles(lib, two, modality, tissue, payload.get("bands"))


def _why_not_two(text: Any, people: Any) -> str:
    """The specific reason no two profiles were found: one person, three or more, or no layout recognised."""
    from . import panel
    generic = ("没有读到两份可以逐项比较的数据：可以写成 名称 (A: 数值, B: 数值)、两列数值的表格、"
               "两段带标签的数据（Sample A / Sample B、甲/乙 等），或用 people 分别传入。")
    if isinstance(people, list):
        n = len(people)
        if n == 1:
            return "people 里只有 1 个人：比较需要恰好两个人。只看一个人的年龄请用 estimate_age（甲基化、化验）或 protein_age / expression_age。"
        if n > 2:
            return (f"people 里有 {n} 个人：一次只比较两个人，三人及以上不做两两比较。请只传入要比较的两个人"
                    f"（{', '.join(str(p.get('label')) for p in people[:6] if isinstance(p, dict))}）。")
        return generic
    if isinstance(text, str):
        found = panel.split_people(text) if len(text) <= 4_000_000 else []
        labels = [str(p["label"]) for p in found if p["label"] is not None]
        if len(labels) > 2:
            return (f"文本里标出了 {len(labels)} 个人（{', '.join(labels[:6])}）：一次只比较两个人，三人及以上不做两两比较。"
                    "请只传入要比较的两段，或用 people 传入两个人。")
        if not labels and (got := read_columns(text)) and got.get("status") == "too_many_columns":
            return f"表格里每行有 {got['columns']} 列数值；一次只比较两份，请用 people 分别传入。"
        if not labels:
            return ("文本里只读到 1 份数据（没有标出两个人）：比较需要两份。只看一个人的年龄请用 estimate_age 或 protein_age / "
                    "expression_age；要比较两个人，请写成 Sample A / Sample B 两段，或用 people 分别传入。")
    return generic


def looks_pairwise_omics(text: str) -> bool:
    """True when the text holds two omics profiles side by side (inline labelled pairs or a two-column table)."""
    if not isinstance(text, str):
        return False
    got = read_inline(text)
    if got and len(got["pairs"]) >= 10:
        return True
    got = read_columns(text)
    return bool(got) and len(got.get("pairs") or {}) >= 10
