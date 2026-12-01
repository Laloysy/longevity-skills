"""Fit, calibrate and externally validate the partial-CpG blood methylation age posterior (dnam_age.py).

Steps (each writes into --work, which is outside the repository):
  prepare   read each public GEO series (beta values) into M values for autosomal cg probes, with chronological age
  fit       checks the exclusion list against every series it reads (always, cached or not); per-CpG reference
            curves on the training series; temperature, pair-fusion weights and the evidence thresholds chosen by
            leaving out one whole training series at a time; writes data/reference/dnam_partial_age_blood.csv.gz and
            the calibration (with the run parameters) into --work
  validate  the finished model on the external series (never used for fitting, calibration or any threshold): MAE,
            90% interval coverage, decade accuracy against "always guess the training median", accuracy by evidence
            level, with and without an age prior, and paired comparison accuracy; checks the exclusion list again
  card      writes data/reference/dnam_partial_age_blood.json (engine settings and the model card)

Model (must match tools/lk/dnam_age.py):
  F(age)  Horvath's transform: log(age+1) - log(21) below 20 years, (age - 20) / 21 above
  mean    mu_c(age) = b0 + b1 F + sum_k b_k max(0, F - F(knot_k)), knots at 1, 4, 10, 20, 35, 50, 65, 80 years
          (least squares with a small ridge on the hinge terms)
  sd      one residual SD per CpG (series-weighted root mean square of the residuals; constant over age), floored at 0.05
  factors residual z-scores z_c = (M_c - mu_c(age)) / sd_c are correlated (cell mixture, batch, shared biology): a
          12-factor model z ~ N(0, Lambda Lambda' + Psi) from the top principal components of the training residuals
  score   log L(age) = -0.5 [z' Psi^-1 z - u' (I + Lambda' Psi^-1 Lambda)^-1 u], u = Lambda' Psi^-1 z (Woodbury), values
          clipped to the reference range +- 4 SD; divided by a temperature T(n) chosen on left-out training series
          by the log score of the true age
Kept CpGs: --keep CpGs (120,000 in the shipped model) with the largest mean Fisher information per year,
mean over 0-100 years of (mu_c(age + 1) - mu_c(age))^2 / sd_c^2, among CpGs measured in a large adult series.
Evidence thresholds: a result is labelled `estimate` only when both the number of CpGs used and their summed
information score reach the thresholds chosen on the left-out training series (see choose_evidence); below either one
it is `corroborating_only`.
A first version scored CpGs independently (Student t, no factors); within one series that gave a mean error of
8-13 years against 3 years for the factor model, because shared deviations (cell mixture) were counted once per CpG.

Leakage rules: no series or sample on the exclusion list (a held-out test list read from outside the repository) is
used. `prepare` refuses such series and samples; `fit` and `validate` intersect every series they load (cached files
included) with the list again and stop on any hit, and record the check in their output. Re-submissions under other
series ids are checked by metadata in ~/longevity-bench-eval/dnam/scripts/leak_check.py; no derived table built from
excluded series is used.

Needs numpy and pandas.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

KNOTS = [1, 4, 10, 20, 35, 50, 65, 80]
GRID = np.arange(0, 111)
FLOOR = 0.05  # smallest residual SD (M units)
N_FACTORS = 12
PSI_FLOOR = 0.05
CLIP = 4.0  # values are clipped to the reference range +- 4 SD before scoring
RIDGE = 2.0
K_LIST = [20, 50, 100, 200, 500, 1000, 2000, 5000, 20000, 0]  # 0 = every CpG the sample has
PAIR_K = [50, 200, 1000]
ANCHORS = ["GSE40279", "GSE87571"]  # large adult series: every fitted CpG must be measured in the first one not left out
MAX_CPGS = 5000  # same cap as tools/lk/dnam_age.py

# training series: how to read each and where its chronological age is
TRAIN = {
    "GSE40279": {"files": ["GSE40279_series_matrix.txt.gz"], "kind": "series_matrix", "what": "Hannum 2013, whole blood, 656 adults 19-101"},
    "GSE87571": {"files": ["GSE87571_matrix1of2.prefix.txt.gz"], "kind": "pairs_title",
                 "what": "Johansson 2013 NSPHS, whole blood, 14-86 y in the part read"},
    "GSE42861": {"files": ["GSE42861_series_matrix.txt.gz"], "kind": "series_matrix", "what": "Liu 2013 EIRA, peripheral blood leukocytes, RA cases and controls 18-70 y"},
    "GSE36054": {"files": ["GSE36054_series_matrix.txt.gz"], "kind": "series_matrix", "what": "Alisch 2012, blood leukocytes, children 1-17 y"},
    "GSE83334": {"files": ["GSE83334_series_matrix.txt.gz"], "kind": "series_matrix", "what": "Perez 2019, cord blood at birth and blood at 5 y"},
    "GSE59592": {"files": ["GSE59592_series_matrix.txt.gz"], "kind": "series_matrix", "what": "Hernandez-Vargas 2015, Gambian infants' blood at 3-6 months"},
    "GSE69176": {"files": ["GSE69176_series_matrix.txt.gz"], "kind": "series_matrix", "what": "CCCEH birth cohort, umbilical cord blood"},
    "GSE62924": {"files": ["GSE62924_series_matrix.txt.gz"], "kind": "series_matrix", "what": "Rojas 2015, cord blood leukocytes"},
}
EXTERNAL = {"GSE246337": {"files": ["GSE246337_betas.prefix.csv.gz"], "kind": "csv_description",
                          "what": "Biomarkers of Aging Consortium cohort, blood, EPIC v2, 500 people"}}


# ------------------------------------------------------------------------------------------------ helpers

def F(age):
    age = np.asarray(age, dtype=float)
    return np.where(age <= 20, np.log(age + 1) - math.log(21), (age - 20) / 21)


def mean_basis(age):
    f = F(age)
    cols = [np.ones_like(f), f] + [np.maximum(0, f - F(k)) for k in KNOTS]
    return np.stack(cols, axis=-1)


def to_m(beta):
    b = np.clip(beta, 0.001, 0.999)
    return np.log2(b / (1 - b)).astype(np.float32)


def header_samples(path: Path):
    """GSM -> {title, description, characteristics...} from a series matrix header."""
    ids, rows = [], []
    for line in open(path, encoding="utf-8", errors="replace"):
        cells = [c.strip().strip('"') for c in line.rstrip("\n").split("\t")]
        if cells[0] == "!Sample_geo_accession":
            ids = cells[1:]
        elif cells[0].startswith("!Sample_"):
            rows.append((cells[0][8:], cells[1:]))
    out = {g: {"char": {}} for g in ids}
    for key, vals in rows:
        for g, v in zip(ids, vals):
            if key.startswith("characteristics") and ":" in v:
                k, _, val = v.partition(":")
                out[g]["char"][k.strip().lower()] = val.strip()
            elif key in ("title", "description", "source_name_ch1"):
                out[g].setdefault(key, v)
    return out


def ages_for(gse: str, samples):
    """GSM -> age in years (None = do not use)."""
    out = {}
    for g, s in samples.items():
        c, src, title = s["char"], s.get("source_name_ch1", ""), s.get("title", "")
        age = None
        if gse == "GSE40279":
            age = float(c["age (y)"])
        elif gse in ("GSE87571", "GSE42861", "GSE246337"):
            v = (c.get("age") or "").strip()
            if v.startswith(">"):  # top-coded ages (">89"): one year above the cap
                age = float(v[1:]) + 1
            else:
                age = float(v) if re.fullmatch(r"\d+(?:\.\d+)?", v) else None
        elif gse == "GSE36054":
            v = c.get("age at collection months")
            bad = re.search(r"Failed|dup", c.get("group", ""), re.I)
            age = float(v) / 12 if v and not bad else None
        elif gse == "GSE83334":
            age = 0.0 if "birth" in src else 5.0 if "5 year" in src else None
        elif gse == "GSE59592":
            age = None if "technical replicate" in s.get("description", "") else 0.375  # 3-6 months
        elif gse in ("GSE69176", "GSE62924"):
            age = 0.0  # cord blood (GSE62924's "age" field is the mother's)
        out[g] = age
    return out


def exclusion(path: Path):
    ex = json.loads(path.read_text())
    return set(ex["geo_series"]), set(ex["geo_gsm"])


def leak_check(exclusion_path: Path, loaded: dict) -> dict:
    """Intersect every loaded series (name and sample ids) with the exclusion list; stop on any hit. Runs on every
    fit and validate, whether the series came from a fresh read or a cached .npz."""
    ex_series, ex_gsm = exclusion(exclusion_path)
    report = {}
    for gse, s in loaded.items():
        if gse in ex_series:
            sys.exit(f"leak check: series {gse} is on the exclusion list")
        hits = len(set(map(str, s["samples"])) & ex_gsm)
        if hits:
            sys.exit(f"leak check: {hits} samples of {gse} are on the exclusion list")
        report[gse] = {"samples": int(len(s["samples"])), "on_exclusion_list": 0}
    # re-submission check by metadata: required. Without the report the check cannot be done, so stop instead of
    # running without it (a missing report used to be skipped silently).
    meta = exclusion_path.parent.parent / "dnam" / "leak_check_report.json"
    if not meta.is_file():
        sys.exit(f"leak check: metadata report {meta} is missing; run ~/longevity-bench-eval/dnam/scripts/leak_check.py "
                 "first (re-submissions under other series ids cannot be checked without it)")
    try:
        rep = json.loads(meta.read_text())
    except (OSError, ValueError) as e:
        sys.exit(f"leak check: metadata report {meta} cannot be read ({e})")
    if not isinstance(rep, dict):
        sys.exit(f"leak check: metadata report {meta} is not a table keyed by series id")
    for gse in loaded:
        r = rep.get(gse)
        if r and (r.get("gsm_in_exclusion") or r.get("title_matches") or r.get("description_matches") or r.get("series_excluded")):
            sys.exit(f"leak check: metadata report flags {gse}")
        report[gse]["metadata_report"] = "clean" if r else "not in report"
    return {"exclusion_series": len(ex_series), "exclusion_samples": len(ex_gsm), "series": report}


def autosomal_cg(nsphs_table: Path):
    """cg probes on autosomes (chromosome from Johansson 2013 Table S1, which lists every 450K probe)."""
    text = nsphs_table.read_bytes().decode("latin-1").replace("\r\n", "\n").replace("\r", "\n")
    keep = set()
    for r in csv.DictReader(text.splitlines()):
        if r["IlmnID"].startswith("cg") and r["Chromosome"] not in ("X", "Y", "23", "24"):
            keep.add(r["IlmnID"])
    return keep


def read_matrix(path: Path, kind: str, keep_rows: set):
    """DataFrame cpg x column (beta values)."""
    parts = []
    prefix = ".prefix." in path.name  # the first bytes of a large file: readable up to the cut
    size = 5000 if prefix or os.environ.get("DNAM_ALLOW_TRUNCATED") else 40000
    if kind == "csv_description":
        it = pd.read_csv(path, index_col=0, chunksize=size, engine="c", na_values=["NA", ""])
    else:
        it = pd.read_csv(path, sep="\t", index_col=0, comment="!", chunksize=size, engine="c", na_values=["NA", "null", ""],
                         quotechar='"', low_memory=False)
    try:
        for chunk in it:
            chunk.index = chunk.index.astype(str).str.split("_").str[0]
            chunk = chunk[chunk.index.isin(keep_rows)]
            chunk = chunk.apply(pd.to_numeric, errors="coerce").astype(np.float32)
            parts.append(chunk)
    except (EOFError, OSError, pd.errors.ParserError) as exc:
        if not prefix and not os.environ.get("DNAM_ALLOW_TRUNCATED"):
            raise
        print(f"  {path.name}: read up to the cut ({exc.__class__.__name__})", flush=True)
    df = pd.concat(parts)
    return df.groupby(level=0).mean() if df.index.duplicated().any() else df


def prepare(a):
    ex_series, ex_gsm = exclusion(a.exclusion)
    keep = autosomal_cg(a.nsphs)
    a.work.mkdir(parents=True, exist_ok=True)
    for gse, spec in {**TRAIN, **EXTERNAL}.items():
        out = a.work / f"{gse}.npz"
        if out.exists() and not a.force:
            continue
        if gse in ex_series:
            sys.exit(f"{gse} is on the exclusion list")
        def ready(f):  # downloaded completely (a partial download leaves a control file and no .complete marker)
            q = a.raw / gse / f
            if Path(str(q) + ".complete").exists():
                return True
            busy = Path(str(q) + ".aria2").exists() or Path(str(q) + ".pget.json").exists()
            fresh = q.is_file() and time.time() - q.stat().st_mtime < 300  # still being written
            return q.is_file() and q.stat().st_size > 0 and not busy and not fresh
        if not all(ready(f) for f in spec["files"]):
            print(f"{gse}: not downloaded, skipped", flush=True)
            continue
        hdr = next(a.headers.glob(f"{gse}*.header.txt"))
        samples = header_samples(hdr)
        ages = ages_for(gse, samples)
        t0 = time.time()
        frames = [read_matrix(a.raw / gse / f, spec["kind"], keep) for f in spec["files"]]
        df = pd.concat(frames, axis=1) if len(frames) > 1 else frames[0]
        if spec["kind"] == "pairs_title":  # columns X1, X1.1: one is beta, the other the detection P (order varies)
            by_title = {s["title"].split()[0]: g for g, s in samples.items()}
            cols, names = [], []
            for name in [c for c in df.columns if not str(c).endswith(".1")]:
                pair = [df[name], df.get(f"{name}.1")]
                pair = [p for p in pair if p is not None and p.notna().mean() > 0.5]
                if not pair:
                    continue
                beta = max(pair, key=lambda p: float(((p > 0.2) & (p < 0.8)).mean()))  # detection P is almost all ~0
                cols.append(beta.values)
                names.append(by_title.get(name))
            df = pd.DataFrame(np.stack(cols, axis=1), index=df.index, columns=names)
            df = df.loc[:, [c is not None for c in df.columns]]
        elif spec["kind"] == "csv_description":
            by_desc = {s.get("description"): g for g, s in samples.items()}
            df.columns = [by_desc.get(c) for c in df.columns]
            df = df.loc[:, [c is not None for c in df.columns]]
        cols = [c for c in df.columns if c in ages and ages[c] is not None and c not in ex_gsm]
        dropped_ex = [c for c in df.columns if c in ex_gsm]
        if dropped_ex:
            sys.exit(f"{gse}: {len(dropped_ex)} samples are on the exclusion list")
        df = df[cols]
        df = df.loc[df.notna().mean(axis=1) >= 0.9]
        np.savez(out, cpgs=np.array(df.index, dtype="U16"), samples=np.array(cols, dtype="U16"),
                 ages=np.array([ages[c] for c in cols], dtype=np.float32), m=to_m(df.values.T))  # samples x cpgs
        print(f"{gse}: {len(cols)} samples, {len(df)} CpGs, {time.time() - t0:.0f}s", flush=True)


# ------------------------------------------------------------------------------------------------ fitting

def load_series(work: Path, gse: str):
    z = np.load(work / f"{gse}.npz")
    return {"cpgs": z["cpgs"], "samples": z["samples"], "ages": z["ages"].astype(float), "m": z["m"]}


def pooled(series: dict, names, cpgs):
    """samples x cpgs on one CpG list; a series' scattered missing values are filled with its CpG median; `have`
    says which CpGs each series measured at all (a CpG is fitted only on the series that have it)."""
    blocks, ages, groups, have = [], [], [], {}
    for g in names:
        s = series[g]
        pos = pd.Index(s["cpgs"]).get_indexer(cpgs)
        ok = pos >= 0
        m = np.zeros((len(s["ages"]), len(cpgs)), dtype=np.float32)
        m[:, ok] = s["m"][:, pos[ok]]
        sub = m[:, ok]
        if np.isnan(sub).any():
            med = np.nanmedian(sub, axis=0)
            med = np.where(np.isnan(med), 0, med)
            idx = np.where(np.isnan(sub))
            sub[idx] = np.take(med, idx[1])
            m[:, ok] = sub
        blocks.append(m)
        ages.append(s["ages"])
        groups += [g] * len(s["ages"])
        have[g] = ok
    return np.concatenate(blocks), np.concatenate(ages), np.array(groups), have


def _fit_block(Y, ages, groups):
    n_by = pd.Series(groups).value_counts()
    w = np.array([1.0 / math.sqrt(n_by[g]) for g in groups])
    w = w / w.mean()
    X = mean_basis(ages)
    pen = np.diag([0, 0] + [RIDGE] * len(KNOTS))
    B = np.linalg.solve((X * w[:, None]).T @ X + pen, (X * w[:, None]).T @ Y)
    R = Y - X @ B
    sd = np.sqrt(np.average(R * R, axis=0, weights=w))
    return B, np.maximum(sd, FLOOR)


def fit_curves(Y, ages, groups, have, exclude=None):
    """Mean curve and residual SD for every column of Y, plus a factor model of the residual correlation.
    Each series' weight grows only with the square root of its size, so the large adult series do not swamp the small
    child and cord-blood series. CpGs are fitted on the series that measured them (grouped by availability pattern);
    `exclude` leaves one series out."""
    names = [g for g in have if g != exclude]
    C = Y.shape[1]
    B = np.full((len(KNOTS) + 2, C), np.nan)
    sd = np.full(C, np.nan)
    pattern = np.zeros(C, dtype=np.int64)
    for i, g in enumerate(names):
        pattern |= have[g].astype(np.int64) << i
    anchor = next((g for g in ANCHORS if g != exclude), None)
    for pat in np.unique(pattern):
        members = [g for i, g in enumerate(names) if pat >> i & 1]
        if anchor is None or anchor not in members:
            continue  # a CpG needs a large adult series
        rows = np.isin(groups, members)
        cols = np.where(pattern == pat)[0]
        B[:, cols], sd[cols] = _fit_block(Y[np.ix_(rows, cols)], ages[rows], groups[rows])
    g = np.arange(0, 101)
    mu = mean_basis(g) @ np.nan_to_num(B)
    info = (np.diff(mu, axis=0) ** 2).mean(axis=0) / np.nan_to_num(sd, nan=1.0) ** 2  # mean Fisher information per year, 0-100
    info[np.isnan(B).any(axis=0)] = -1
    return B, sd, info


def factors(Y, ages, groups, have, B, sd, cols, exclude=None, k=None):
    """Loadings of the residual z-scores on the top K principal components (series that did not measure a CpG count
    as 0 there), and the unique variances psi = max(1 - sum lambda^2, PSI_FLOOR)."""
    k = k or N_FACTORS
    rows = groups != exclude if exclude else np.ones(len(groups), bool)
    Z = (Y[np.ix_(rows, cols)] - mean_basis(ages[rows]) @ B[:, cols]) / sd[cols]
    for gname in have:
        if gname == exclude:
            continue
        miss = ~have[gname][cols]
        if miss.any():
            Z[np.ix_(groups[rows] == gname, miss)] = 0.0
    Z = Z - Z.mean(axis=0)
    _U, S, Vt = np.linalg.svd(Z, full_matrices=False)
    lam = (Vt[:k].T * S[:k] / math.sqrt(Z.shape[0]))
    psi = np.maximum(1 - (lam ** 2).sum(axis=1), PSI_FLOOR)
    return lam, psi


def select(info, keep):
    order = np.argsort(-info)
    order = order[info[order] > 0]
    return np.sort(order[:keep])


class Model:
    """Gaussian factor model on residual z-scores: z_c(a) = (M_c - mu_c(a)) / sd_c, z ~ N(0, Lambda Lambda' + Psi).
    log L(a) = -0.5 [z' Psi^-1 z - u' (I + Lambda' Psi^-1 Lambda)^-1 u], u = Lambda' Psi^-1 z (Woodbury)."""

    def __init__(self, cpgs, B, sd, lam, psi, info):
        self.cpgs = np.asarray(cpgs)
        self.index = pd.Index(self.cpgs)
        self.mu = (mean_basis(GRID) @ B).T.astype(np.float64)  # C x 111
        self.sd, self.lam, self.psi, self.info = sd.astype(float), lam.astype(float), psi.astype(float), info
        self.B = B
        self.lo = self.mu.min(axis=1) - CLIP * self.sd
        self.hi = self.mu.max(axis=1) + CLIP * self.sd

    def loglik(self, cpgs, m):
        """cpgs: array of ids; m: values. Returns (loglik over grid, n used)."""
        pos = self.index.get_indexer(cpgs)
        m = np.asarray(m, dtype=float)
        ok = (pos >= 0) & ~np.isnan(m)
        pos, m = pos[ok], m[ok]
        if len(pos) > MAX_CPGS:
            top = np.argsort(-self.info[pos], kind="stable")[:MAX_CPGS]
            pos, m = pos[top], m[top]
        self.last_info = float(self.info[pos].sum())  # summed information score of the CpGs used
        m = np.clip(m, self.lo[pos], self.hi[pos])
        z = (m[:, None] - self.mu[pos]) / self.sd[pos][:, None]  # n x 111
        pi = 1 / self.psi[pos]
        lam = self.lam[pos]
        u = (z * pi[:, None]).T @ lam  # 111 x K
        M = np.eye(lam.shape[1]) + (lam.T * pi) @ lam
        q = (z * z * pi[:, None]).sum(axis=0) - np.einsum("ak,kl,al->a", u, np.linalg.inv(M), u)
        return -0.5 * q, len(pos)


def post_from(ll, T, logprior=None):
    lp = ll / T + (0 if logprior is None else logprior)
    p = np.exp(lp - lp.max())
    return p / p.sum()


def summary(p):
    c = np.cumsum(p)
    q = lambda x: int(GRID[np.searchsorted(c, x)])  # noqa: E731
    return q(0.5), q(0.05), q(0.95)


def temperature(table, n):
    ns = np.log([t[0] for t in table])
    ts = np.log([t[1] for t in table])
    return float(np.exp(np.interp(math.log(max(n, 1)), ns, ts)))


def simulate(model, s, rng, k_list, max_people=300):
    """held-out loglik curves for random CpG draws of each person in series s."""
    people = np.arange(len(s["ages"]))
    if len(people) > max_people:
        people = rng.choice(people, max_people, replace=False)
    rows = []
    for j in people:
        for k in k_list:
            if k == 0 or k >= s["m"].shape[1]:
                pick = np.arange(s["m"].shape[1])
            else:
                pick = rng.choice(s["m"].shape[1], k, replace=False)
            ll, n = model.loglik(s["cpgs"][pick], s["m"][j, pick])
            if n >= 3:
                rows.append({"k": k, "n": n, "info": model.last_info, "age": float(s["ages"][j]), "ll": ll})
    return rows


def calibrate_T(rows, weights):
    """per k: the T that minimises the mean log score -log P(true age +-1 year) of people in left-out series (each
    series weighted equally). A proper scoring rule: it balances sharpness against between-series bias, which no
    single coverage target does when a left-out series sits at the edge of the age range. Coverage is reported."""
    table = []
    cands = np.exp(np.linspace(0, math.log(3000), 160))
    for k in sorted({r["k"] for r in rows}, key=lambda x: (x == 0, x)):
        rk = [r for r in rows if r["k"] == k]
        w = np.array([weights[r["series"]] for r in rk])
        L = np.stack([r["ll"] for r in rk])
        idx = np.clip(np.rint([r["age"] for r in rk]).astype(int), 0, 110)
        age = np.array([r["age"] for r in rk])
        best, best_score, best_cov = None, np.inf, None
        for T in cands:
            P = np.exp(L / T - (L / T).max(axis=1, keepdims=True))
            P = P / P.sum(axis=1, keepdims=True)
            Pp = np.pad(P, ((0, 0), (1, 1)))
            near = Pp[np.arange(len(idx)), idx] + Pp[np.arange(len(idx)), idx + 1] + Pp[np.arange(len(idx)), idx + 2]
            score = np.average(-np.log(np.maximum(near, 1e-12)), weights=w)
            if score < best_score:
                C = np.cumsum(P, axis=1)
                lo, hi = GRID[(C < 0.05).sum(axis=1)], GRID[np.minimum((C < 0.95).sum(axis=1), 110)]
                best, best_score = T, score
                best_cov = float(np.average((lo - 0.5 <= age) & (age <= hi + 0.5), weights=w))
        table.append([int(np.median([r["n"] for r in rk])), round(float(best), 3), k, round(float(best_score), 3), round(best_cov, 3)])
    table.sort()
    for i in range(1, len(table)):  # T must not fall as n grows
        table[i][1] = max(table[i][1], table[i - 1][1])
    merged = []
    for n, t, *_ in table:
        if merged and n <= merged[-1][0]:
            merged[-1][1] = max(merged[-1][1], t)
        else:
            merged.append([n, t])
    return merged, table


def vote_share(ref: dict, cpgs, a, b):
    """compare.compare_age for methylation: share of |z| pointing to A being older."""
    z = np.array([ref.get(c, 0.0) for c in cpgs])
    ok = (z != 0) & (a != b)
    if ok.sum() < 5:
        return None
    up = (a > b) == (z > 0)
    tot = np.abs(z[ok]).sum()
    return float(np.abs(z[ok & up]).sum() / tot) if tot else 0.5


def load_direction(path: Path):
    with gzip.open(path, "rt") as fh:
        return {r["cpg"]: float(r["z"]) for r in csv.DictReader(fh)}


def logit(x):
    x = np.clip(np.asarray(x, float), 1e-4, 1 - 1e-4)
    return np.log(x / (1 - x))


def p_older(pa, pb):
    cb = np.cumsum(pb) - pb
    return float((pa * (cb + 0.5 * pb)).sum())


def make_pairs(s, rng, n_pairs, k_list):
    idx = np.arange(len(s["ages"]))
    out = []
    for _ in range(n_pairs * 3):
        i, j = rng.choice(idx, 2, replace=False)
        if abs(s["ages"][i] - s["ages"][j]) < 1:
            continue
        for k in k_list:
            pick = rng.choice(s["m"].shape[1], min(k, s["m"].shape[1]), replace=False)
            out.append((i, j, k, pick))
        if len(out) >= n_pairs * len(k_list):
            break
    return out


def pair_rows(model, T_table, s, pairs, refs):
    rows = []
    for i, j, k, pick in pairs:
        cp, a, b = s["cpgs"][pick], s["m"][i, pick], s["m"][j, pick]
        la, na = model.loglik(cp, a)
        lb, nb = model.loglik(cp, b)
        if na < 3:
            continue
        pa, pb = post_from(la, temperature(T_table, na)), post_from(lb, temperature(T_table, nb))
        r = {"k": k, "truth": float(s["ages"][i] > s["ages"][j]), "p_post": p_older(pa, pb), "n": na}
        for name, ref in refs.items():
            r[f"vote_{name}"] = vote_share(ref, cp, a, b)
        rows.append(r)
    return rows


def fit_fusion(rows, vote_key):
    """logistic regression without intercept on [logit(vote share), logit(posterior P)] (Newton steps)."""
    use = [r for r in rows if r[vote_key] is not None]
    X = np.stack([logit([r[vote_key] for r in use]), logit([r["p_post"] for r in use])], axis=1)
    y = np.array([r["truth"] for r in use])
    w = np.zeros(2)
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (y - p) - 1e-3 * w
        H = (X * (p * (1 - p))[:, None]).T @ X + 1e-3 * np.eye(2)
        w = w + np.linalg.solve(H, g)
    return w


def pair_accuracy(rows, vote_key, w=None):
    out = {}
    for k in sorted({r["k"] for r in rows}):
        rk = [r for r in rows if r["k"] == k and r[vote_key] is not None]
        if not rk:
            continue
        v = np.mean([(r[vote_key] > 0.5) == r["truth"] for r in rk])
        p = np.mean([(r["p_post"] > 0.5) == r["truth"] for r in rk])
        res = {"pairs": len(rk), "vote": round(float(v), 3), "posterior": round(float(p), 3)}
        if w is not None:
            f = [(w[0] * logit(r[vote_key]) + w[1] * logit(r["p_post"]) > 0) == r["truth"] for r in rk]
            res["fused"] = round(float(np.mean(f)), 3)
        out[str(k)] = res
    return out


def fit(a):
    t0 = time.time()
    rng = np.random.default_rng(20261130)
    series = {g: load_series(a.work, g) for g in TRAIN if (a.work / f"{g}.npz").exists()}
    leak = leak_check(a.exclusion, series)
    print("leak check passed:", json.dumps(leak), flush=True)
    names = list(series)
    global ANCHORS
    ANCHORS = [g for g in ANCHORS if g in series]
    cpgs = np.array(sorted(series[ANCHORS[0]]["cpgs"]))  # the complete adult series anchors the CpG list
    print(f"training series {names}; {len(cpgs)} CpGs", flush=True)
    Y, ages, groups, have = pooled(series, names, cpgs)
    print(f"pooled {Y.shape} in {time.time() - t0:.0f}s", flush=True)
    refs = {"gs": load_direction(a.direction_current), **{Path(p).name.split(".")[0]: load_direction(Path(p)) for p in a.direction_variants}}
    # leave one series out: temperature and fusion
    rows, prow, models = [], [], {}
    for g in names:
        model = models[g] = build_model(Y, ages, groups, have, cpgs, a.keep, exclude=g)
        got = simulate(model, series[g], rng, K_LIST)
        for r in got:
            r["series"] = g
        rows += got
        print(f"  held out {g}: {len(got)} draws ({time.time() - t0:.0f}s)", flush=True)
    weights = {g: 1.0 / max(1, sum(1 for r in rows if r["series"] == g)) for g in names}
    T_table, T_detail = calibrate_T(rows, weights)  # detail rows: n, T, k, log score, coverage
    print("temperature", T_table, flush=True)
    loso = loso_metrics(rows, T_table)
    np.savez_compressed(a.work / "loso_rows.npz", series=np.array([r["series"] for r in rows]), k=np.array([r["k"] for r in rows]),
                        n=np.array([r["n"] for r in rows]), info=np.array([r["info"] for r in rows]),
                        age=np.array([r["age"] for r in rows]), ll=np.stack([r["ll"] for r in rows]))
    evidence = choose_evidence(rows, T_table, ages, groups)
    print("evidence thresholds", json.dumps({k: v for k, v in evidence.items() if k != "by_series"}), flush=True)
    for g in names:
        if len(np.unique(series[g]["ages"])) < 5:
            continue  # pairs need an age spread
        model = models[g]
        pr = pair_rows(model, T_table, series[g], make_pairs(series[g], rng, a.pairs, PAIR_K), refs)
        for r in pr:
            r["series"] = g
        prow += pr
        print(f"  pairs {g}: {len(pr)} ({time.time() - t0:.0f}s)", flush=True)
    # direction table: choose on pairs from series that are not a source of any table (GSE87571 is the NSPHS cohort)
    clean = [r for r in prow if r["series"] != "GSE87571"]
    vote_acc = {name: pair_accuracy(clean, f"vote_{name}") for name in refs}
    chosen = a.direction_choice or max(refs, key=lambda nm: np.mean([v["vote"] for v in vote_acc[nm].values()]))
    w = fit_fusion(prow, f"vote_{chosen}")
    fus = pair_accuracy(prow, f"vote_{chosen}", w)
    use_fusion = bool(fus) and all(v["fused"] >= v["vote"] for v in fus.values())
    print("vote accuracy by table", json.dumps(vote_acc), "\nfusion", w, fus, flush=True)
    # final model on every training series
    model = build_model(Y, ages, groups, have, cpgs, a.keep)
    write_params(a.out_params, model)
    keep = model.cpgs
    calib = {"temperature_table": T_table, "temperature_detail": T_detail, "loso": loso, "evidence": evidence,
             "leak_check": leak, "run": run_parameters(a),
             "pairs_loso": {"vote_accuracy_by_table": vote_acc, "chosen_table": chosen, "fusion_weights": w.tolist(),
                            "fusion_accuracy": fus, "use_fusion": bool(use_fusion)},
             "training": {g: {"n": int(len(series[g]["ages"])), "age_min": float(series[g]["ages"].min()),
                              "age_max": float(series[g]["ages"].max()), "what": TRAIN[g]["what"]} for g in names},
             "candidate_cpgs": int(len(cpgs)), "kept": int(len(keep)), "training_median_age": float(np.median(ages)),
             "fit_seconds": round(time.time() - t0)}
    (a.work / "calibration.json").write_text(json.dumps(calib, indent=1))
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def run_parameters(a) -> dict:
    return {"keep": a.keep, "pairs": a.pairs, "seed_fit": 20261130, "seed_validate": 7, "k_list": K_LIST, "pair_k": PAIR_K,
            "direction_current": Path(a.direction_current).name, "direction_variants": [Path(p).name for p in a.direction_variants],
            "direction_choice": a.direction_choice, "factors": N_FACTORS, "knots": KNOTS, "max_cpgs": MAX_CPGS}


def choose_evidence(rows, T_table, ages, groups, gap=2.0, min_spread=5.0, info_bins=8):
    """Evidence thresholds from the left-out training series only (no external data).
    Baseline for a left-out series: always guessing that series' own median age (the best constant guess for that
    series, so a threshold cannot pass merely because the left-out series sits far from the other series' ages; rule
    fixed before the run, 2026-11-30 third round). Only series with an age spread (SD >= min_spread years) can test
    anything; a series of newborns only is beaten by any estimate.
      min_cpgs  the median CpGs used at the smallest draw size from which, at every larger draw size, the mean error
                in every such series is at least `gap` years below its baseline;
      min_info  the same rule on the summed information score: rows of each series in `info_bins` equal-count bins of
                that score; the lowest bin edge from which every higher bin passes, the largest over the series."""
    spread = [g for g in sorted(set(r["series"] for r in rows)) if np.std(ages[groups == g]) >= min_spread]
    base = {g: float(np.median(ages[groups == g])) for g in spread}  # the left-out series' own median age
    err = []
    for r in rows:
        if r["series"] in base:
            med, _lo, _hi = summary(post_from(r["ll"], temperature(T_table, r["n"])))
            err.append((r["series"], r["k"], r["n"], r["info"], abs(med - r["age"]), abs(base[r["series"]] - r["age"])))
    by_k = {}
    for g in spread:
        for k in sorted({e[1] for e in err if e[0] == g}, key=lambda x: (x == 0, x)):
            ek = [e for e in err if e[0] == g and e[1] == k]
            by_k.setdefault(str(k), {})[g] = {"median_cpgs": int(np.median([e[2] for e in ek])),
                                              "mae": round(float(np.mean([e[4] for e in ek])), 2),
                                              "baseline_mae": round(float(np.mean([e[5] for e in ek])), 2)}
    ks = sorted(by_k, key=lambda k: max(v["median_cpgs"] for v in by_k[k].values()))
    ok = [all(v["mae"] <= v["baseline_mae"] - gap for v in by_k[k].values()) for k in ks]
    min_cpgs = None
    for i, k in enumerate(ks):
        if all(ok[i:]):
            min_cpgs = max(5, max(v["median_cpgs"] for v in by_k[k].values()))
            break
    info_edges, by_info = {}, {}
    for g in spread:
        eg = sorted((e for e in err if e[0] == g), key=lambda e: e[3])
        bins = [eg[i * len(eg) // info_bins:(i + 1) * len(eg) // info_bins] for i in range(info_bins)]
        res = [(b[0][3], float(np.mean([e[4] for e in b])), float(np.mean([e[5] for e in b]))) for b in bins if b]
        by_info[g] = [{"info_from": round(lo, 3), "mae": round(m, 2), "baseline_mae": round(bm, 2)} for lo, m, bm in res]
        edge = None
        for i in range(len(res)):
            if all(m <= bm - gap for _, m, bm in res[i:]):
                edge = res[i][0]
                break
        info_edges[g] = edge
    min_info = None if any(v is None for v in info_edges.values()) else round(max(info_edges.values()), 3)
    return {"min_cpgs_for_estimate": min_cpgs, "min_info_for_estimate": min_info, "series_used": spread,
            "baseline": "always guessing the left-out series' own median age", "gap_years": gap,
            "by_draw_size": by_k, "by_info_bin": by_info, "info_edge_by_series": info_edges}


def loso_metrics(rows, T_table):
    out = {}
    for k in sorted({r["k"] for r in rows}, key=lambda x: (x == 0, x)):
        res = []
        for r in (x for x in rows if x["k"] == k):
            med, lo, hi = summary(post_from(r["ll"], temperature(T_table, r["n"])))
            res.append((abs(med - r["age"]), lo - 0.5 <= r["age"] <= hi + 0.5, r["n"], r["series"]))
        out[str(k)] = {"people": len(res), "mae": round(float(np.mean([x[0] for x in res])), 2),
                       "coverage_90": round(float(np.mean([x[1] for x in res])), 3),
                       "median_cpgs_used": int(np.median([x[2] for x in res]))}
    return out


def build_model(Y, ages, groups, have, cpgs, keep_n, exclude=None):
    B, sd, info = fit_curves(Y, ages, groups, have, exclude=exclude)
    keep = select(info, keep_n)
    lam, psi = factors(Y, ages, groups, have, B, sd, keep, exclude=exclude)
    return Model(cpgs[keep], B[:, keep], sd[keep], lam, psi, info[keep])


def write_params(path: Path, model):
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as fh:
        fh.write("cpg," + ",".join(f"b{i}" for i in range(model.B.shape[0])) + ",sd,psi,"
                 + ",".join(f"l{i}" for i in range(model.lam.shape[1])) + ",info\n")
        for j, c in enumerate(model.cpgs):
            vals = [f"{x:.4g}" for x in model.B[:, j]] + [f"{model.sd[j]:.4g}", f"{model.psi[j]:.4g}"] \
                + [f"{x:.3g}" for x in model.lam[j]] + [f"{model.info[j]:.3g}"]
            fh.write(c + "," + ",".join(vals) + "\n")


def read_params(path: Path):
    df = pd.read_csv(path, index_col=0)
    k = len(KNOTS) + 2
    lam = df[[c for c in df.columns if re.fullmatch(r"l\d+", c)]].values
    return Model(df.index.values, df.iloc[:, :k].values.T, df["sd"].values, lam, df["psi"].values, df["info"].values)


def decade(x):
    return min(int(x // 10), 9)


def log_prior(lo, hi, soft=3.0):
    """the engine's prior: flat inside [lo, hi], Gaussian shoulders (sd `soft` years) outside (tools/lk/dnam_age.log_prior)."""
    d = np.where(GRID < lo, lo - GRID, np.where(GRID > hi, GRID - hi, 0.0))
    return -0.5 * (d / soft) ** 2


def validate(a):
    t0 = time.time()
    rng = np.random.default_rng(7)
    calib = json.loads((a.work / "calibration.json").read_text())
    T_table = calib["temperature_table"]
    ev = calib.get("evidence") or {}
    model = read_params(a.out_params)
    s = load_series(a.work, "GSE246337")
    leak = leak_check(a.exclusion, {"GSE246337": s})
    median_guess = calib["training_median_age"]
    own_median = float(np.median(s["ages"]))  # reported beside the training-median baseline; chooses nothing
    schemes = {f"random_{k}": k for k in (50, 100, 200, 500, 2000)}
    # priors the host may give from population facts: none, the cohort's own population (adults), and a wrong one
    priors = {"none": None, "adults_18_plus": (18, 110), "wrong_children_0_17": (0, 17)}
    res, by_level, prior_res = {}, {"estimate": [], "corroborating_only": []}, {}
    for name, k in list(schemes.items()) + [("extreme_100_high_100_low", None)]:
        errs, cov, dec, ns, base, base_dec, unin, est = [], [], [], [], [], [], [], []
        pr_rows = {pn: [] for pn in priors}
        for j in range(len(s["ages"])):
            if k is None:
                order = np.argsort(s["m"][j])
                pick = np.concatenate([order[:100], order[-100:]])
            else:
                pick = rng.choice(s["m"].shape[1], k, replace=False)
            ll, n = model.loglik(s["cpgs"][pick], s["m"][j, pick])
            info = model.last_info
            age = float(s["ages"][j])
            level = "corroborating_only"
            if n < 3:
                med, lo, hi = int(round(median_guess)), 5, 105
            else:
                med, lo, hi = summary(post_from(ll, temperature(T_table, n)))
                level = "estimate" if (ev.get("min_cpgs_for_estimate") is not None and n >= ev["min_cpgs_for_estimate"]
                                       and (ev.get("min_info_for_estimate") is None or info >= ev["min_info_for_estimate"])) \
                    else "corroborating_only"
                if k is not None:
                    by_level[level].append((abs(med - age), abs(median_guess - age), abs(own_median - age)))
                if name in ("random_100", "random_500"):
                    for pn, pv in priors.items():
                        lp = None if pv is None else log_prior(*pv)
                        pm, plo, phi = summary(post_from(ll, temperature(T_table, n), lp))
                        # the engine's rule (dnam_age.PRIOR_CONFLICT_P): >= 90% of the no-prior posterior outside the prior
                        conflict = pv is not None and float(post_from(ll, temperature(T_table, n))[(GRID < pv[0]) | (GRID > pv[1])].sum()) >= 0.9
                        pr_rows[pn].append((abs(pm - age), plo - 0.5 <= age <= phi + 0.5, conflict))
            est.append(level == "estimate")
            errs.append(abs(med - age))
            cov.append(lo - 0.5 <= age <= hi + 0.5)
            dec.append(decade(med) == decade(age))
            ns.append(n)
            unin.append((hi - lo) >= 0.9 * 99)
            base.append(abs(median_guess - age))
            base_dec.append(decade(median_guess) == decade(age))
        res[name] = {"people": len(errs), "median_cpgs_matched": int(np.median(ns)), "mae": round(float(np.mean(errs)), 2),
                     "median_ae": round(float(np.median(errs)), 2), "coverage_90": round(float(np.mean(cov)), 3),
                     "decade_accuracy": round(float(np.mean(dec)), 3), "uninformative_share": round(float(np.mean(unin)), 3),
                     "estimate_share": round(float(np.mean(est)), 3), "baseline_mae": round(float(np.mean(base)), 2), "baseline_decade_accuracy": round(float(np.mean(base_dec)), 3)}
        if any(pr_rows.values()):
            prior_res[name] = {pn: {"mae": round(float(np.mean([x[0] for x in v])), 2), "coverage_90": round(float(np.mean([x[1] for x in v])), 3),
                                    "conflict_flagged": round(float(np.mean([x[2] for x in v])), 3)} for pn, v in pr_rows.items() if v}
        print(name, res[name], prior_res.get(name, ""), flush=True)
    levels = {lv: {"people_draws": len(v), "mae": round(float(np.mean([x[0] for x in v])), 2) if v else None,
                   "baseline_mae": round(float(np.mean([x[1] for x in v])), 2) if v else None,
                   "own_median_baseline_mae": round(float(np.mean([x[2] for x in v])), 2) if v else None} for lv, v in by_level.items()}
    refs = {"gs": load_direction(a.direction_current), **{Path(p).name.split(".")[0]: load_direction(Path(p)) for p in a.direction_variants}}
    pr = pair_rows(model, T_table, s, make_pairs(s, rng, a.pairs, PAIR_K), refs)
    w = np.array(calib["pairs_loso"]["fusion_weights"])
    chosen = calib["pairs_loso"]["chosen_table"]
    pairs = {"chosen_table": chosen, "by_table": {nm: pair_accuracy(pr, f"vote_{nm}") for nm in refs},
             "fusion": pair_accuracy(pr, f"vote_{chosen}", w), "fusion_weights": w.tolist()}
    print(json.dumps(pairs), json.dumps(levels), flush=True)
    out = {"series": "GSE246337", "people": int(len(s["ages"])), "age_range": [float(s["ages"].min()), float(s["ages"].max())],
           "cpgs_on_array_after_qc": int(s["m"].shape[1]), "training_median_age": median_guess, "single": res,
           "by_evidence_level": levels, "prior": prior_res, "pairs": pairs, "leak_check": leak,
           "run": {"seed": 7, "pairs": a.pairs}, "seconds": round(time.time() - t0)}
    (a.work / "validation.json").write_text(json.dumps(out, indent=1))


def card(a):
    """data/reference/dnam_partial_age_blood.json: what the engine needs, plus the model card."""
    calib = json.loads((a.work / "calibration.json").read_text())
    val = json.loads((a.work / "validation.json").read_text())
    single = val["single"]
    ev = calib["evidence"]  # chosen on the left-out training series; the external series plays no part
    pl = calib["pairs_loso"]
    size = a.out_params.stat().st_size
    rnd = {k: v for k, v in single.items()}
    picks = [k for k in ("random_100", "random_500", "random_2000") if k in rnd]
    lv = val.get("by_evidence_level") or {}
    est = lv.get("estimate") or {}
    # the summary cites the results at the thresholds actually shipped: what share of each draw size is labelled
    # `estimate`, and the error of the results labelled `estimate` (reported after the thresholds were chosen)
    summary = (f"{val['series']} (EPIC v2, {val['people']} people): mean error "
               + " / ".join(str(rnd[k]["mae"]) for k in picks) + " years with "
               + " / ".join(str(rnd[k]["median_cpgs_matched"]) for k in picks) + " CpGs used (100 / 500 / 2000 drawn at random), "
               f"against {rnd[picks[0]]['baseline_mae']} for always guessing the training median; 90% intervals covered "
               + " / ".join(str(rnd[k]["coverage_90"]) for k in picks)
               + (f"; at the shipped evidence thresholds ({ev['min_cpgs_for_estimate']} CpGs, information {ev['min_info_for_estimate']}) "
                  "the share labelled estimate is " + " / ".join(str(rnd[k].get("estimate_share")) for k in picks)
                  + f", and the {est.get('people_draws')} result(s) labelled estimate have mean error {est.get('mae')} years against {est.get('baseline_mae')} "
                  f"(training median) and {est.get('own_median_baseline_mae')} (the series' own median)"
                  if est.get("mae") is not None else ""))
    meta = {
        "schema": "longevity-dnam-partial-age/1",
        "knots": KNOTS, "factors": N_FACTORS, "clip_sd": CLIP, "sd_floor": FLOOR, "min_cpgs": 5, "prior_soft_years": 3.0,
        "uninformative_ratio": 0.9, "misfit_warn": 2.5,
        "temperature": {"table": calib["temperature_table"],
                        "how": "per CpG draw size, the divisor of the summed log likelihood that minimises the mean log score "
                               "-log P(true age +- 1 year) of people in training series left out of the fit (each series weighted "
                               "equally; 160 candidates on a log grid from 1 to 3000), interpolated on log CpG count and kept "
                               "non-decreasing; the 90% coverage reported beside it comes from the same left-out results"},
        "fusion": {"use": pl["use_fusion"], "w_vote": round(pl["fusion_weights"][0], 4), "w_posterior": round(pl["fusion_weights"][1], 4),
                   "how": "logistic regression without intercept on logit(vote share) and logit(posterior P(A older)), fitted on "
                          "pairs within left-out training series; used only if it was at least as accurate as the vote at every CpG count"},
        "evidence": {"min_cpgs_for_estimate": ev["min_cpgs_for_estimate"], "min_info_for_estimate": ev["min_info_for_estimate"],
                     "rule": "chosen on training series left out in turn (no external data): below this many CpGs used, or below "
                             "this summed information score, the left-out mean error was not 2 years better than always guessing "
                             "that left-out series' own median age in every left-out series with an age spread, so results "
                             "are labelled corroborating only",
                     "series_used": ev["series_used"]},
        "parameters": {"file": str(a.out_params), "cpgs": calib["kept"], "bytes": size,
                       "columns": "cpg, mean spline coefficients b0..b9, residual SD, unique variance psi, factor loadings l0..l"
                                  f"{N_FACTORS - 1}, information score"},
        "model_card": {
            "tier": "library_reference",
            "what": "age posterior from any subset of whole-blood CpG values (Illumina 27K/450K/EPIC probe ids)",
            "training_series": {g: v for g, v in calib["training"].items()},
            "training_median_age": calib["training_median_age"],
            "exclusion": "every series and sample on an exclusion list of individuals kept out of this library's training (16 GEO "
                         "series, 869 samples) excluded by series id and sample id, checked again on every fit and validation run; training series checked for re-submitted "
                         "samples by title, description, contributor and super-series; no derived table built from those "
                         "series is used",
            "leak_check": {"fit": calib.get("leak_check"), "validate": val.get("leak_check")},
            "run_parameters": calib.get("run"),
            "notes": ["The fusion weights and the choice of direction table both use pairs from the left-out training series, "
                      "GSE87571 (NSPHS) included; the NSPHS cohort is also a source of one direction table, so the two "
                      "choices share that series.",
                      "Temperature and the reported left-out coverage come from the same left-out results; that coverage is "
                      "likely optimistic.",
                      "The external check is one series of adult whole blood (18-90 years); children, newborns and other "
                      "tissues have only the left-out training results."],
            "evidence_selection_leave_one_series_out": {k: v for k, v in ev.items() if k in ("by_draw_size", "info_edge_by_series")},
            "calibration_leave_one_series_out": calib["loso"],
            "external_validation": {"series": val["series"], "people": val["people"], "age_range": val["age_range"],
                                    "platform": "Illumina EPIC v2 (GPL33022); probes from the first part of the deposited "
                                                "matrix in probe-id order",
                                    "cpgs_after_qc": val["cpgs_on_array_after_qc"], "single": single,
                                    "by_evidence_level": val.get("by_evidence_level"), "prior": val.get("prior"),
                                    "pairs": val["pairs"], "summary": summary},
        },
    }
    es = a.work / "end_sites_check.json"   # written by tools/reference/check_dnam_end_sites.py
    if es.is_file():
        meta["model_card"]["end_sites_check"] = {k: v for k, v in json.loads(es.read_text()).items() if k != "seconds"}
    a.out_meta.write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(meta["evidence"]), meta["fusion"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare", "fit", "validate", "card"])
    root = Path.home() / "longevity-bench-eval"
    ap.add_argument("--raw", type=Path, default=root / "dnam" / "raw")
    ap.add_argument("--headers", type=Path, default=root / "dnam" / "headers")
    ap.add_argument("--work", type=Path, default=root / "dnam" / "work")
    ap.add_argument("--exclusion", type=Path, default=root / "splits" / "longevitybench_test_individuals.json")
    ap.add_argument("--nsphs", type=Path, default=root / "atlas" / "raw" / "dnam_johansson2013_nsphs" / "extracted" / "Supporting_tableS1_rev.csv")
    ap.add_argument("--out-params", type=Path, default=Path("data/reference/dnam_partial_age_blood.csv.gz"))
    ap.add_argument("--out-meta", type=Path, default=Path("data/reference/dnam_partial_age_blood.json"))
    ap.add_argument("--direction-current", type=Path, default=root / "dnam" / "work" / "dnam_age_direction_gs.csv.gz",
                    help="the earlier Generation-Scotland-only table (git show <commit before this one>:data/reference/dnam_age_direction_gs.csv.gz)")
    ap.add_argument("--direction-variants", nargs="*", default=[])
    ap.add_argument("--direction-choice")
    ap.add_argument("--keep", type=int, default=100000)
    ap.add_argument("--pairs", type=int, default=300)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    {"prepare": prepare, "fit": fit, "validate": validate, "card": card}[a.step](a)


if __name__ == "__main__":
    main()
