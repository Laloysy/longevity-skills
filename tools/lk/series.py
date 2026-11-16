"""Clock readouts for every sample of a methylation data set (research use), with the library's bundled clocks.

`series_clocks` reads a beta-value matrix (first column CpG id, one column per sample; csv or tsv, optionally .gz),
runs the requested clocks from the `epiage` tool on every sample and writes one table: a row per sample, a column
per clock. That table is what `longevity contrast` compares between groups.

GrimAge needs each sample's age and sex; samples without both get no GrimAge value. GrimAge and DunedinPACE are
distributed for research use only (see THIRD_PARTY_NOTICES.md), so their columns are marked `research_only`.

Needs the scientific runtime (numpy, pandas), like the `epiage` tool itself.
"""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .library import Library, LKError

# column name (as public clock atlases write it) -> epiage clock key
CLOCKS = {"Horvathv1": "horvath", "Horvathv2": "horvath2", "Hannum": "hannum", "PhenoAge": "phenoage", "Lin": "lin",
          "DunedinPACE": "dunedinpace", "GrimAgeV1": "grimagev1", "GrimAgeV2": "grimagev2",
          "YingCausAge": "yingcausage", "YingDamAge": "yingdamage", "YingAdaptAge": "yingadaptage", "Zhang_10": "zhang"}
RESEARCH_ONLY = {"GrimAgeV1", "GrimAgeV2", "DunedinPACE"}
DEFAULT = ["Horvathv1", "Horvathv2", "Hannum", "PhenoAge", "Lin"]
_FOLD = {k.lower(): k for k in CLOCKS} | {v: k for k, v in CLOCKS.items()}


def _engine(lib: Library) -> Any:
    script = lib.skill_dir("epiage") / "scripts" / "compute_clocks.py"
    if not script.is_file():
        raise LKError("the epiage tool is missing from this library", "library_broken")
    try:
        spec = importlib.util.spec_from_file_location("lk_epiage_compute_clocks", script)
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
    except ImportError as exc:
        raise LKError(f"clock computation needs numpy and pandas ({exc}); install them or use `uv run --with numpy --with pandas`",
                      "missing_dependency", 5) from exc
    return module


def clock_names(names: Optional[Sequence[str]]) -> List[str]:
    out = []
    for n in names or DEFAULT:
        key = _FOLD.get(str(n).strip().lower().replace("-", "").replace("_", "")) or _FOLD.get(str(n).strip().lower())
        if not key:
            raise LKError(f"unknown clock {n!r}; available: {', '.join(CLOCKS)}", "bad_input", 3)
        if key not in out:
            out.append(key)
    return out


def needed_cpgs(lib: Library, names: Optional[Sequence[str]] = None) -> List[str]:
    """Every CpG the requested clocks read (DunedinPACE also needs its normalisation probes)."""
    cc = _engine(lib)
    import pandas as pd  # the engine import above proved it is there
    want: Dict[str, None] = {}
    for name in clock_names(names):
        spec = cc.CLOCKS[CLOCKS[name]]
        if spec["kind"] == "dunedin":
            for cpg in pd.read_csv(Path(cc.DATA) / "DunedinPACE_Gold_Means.csv", index_col=0).index:
                want[str(cpg)] = None
        for cpg in cc.model_cpgs(spec):
            if str(cpg).startswith(("cg", "ch.")):
                want[str(cpg)] = None
    return list(want)


def series_clocks(lib: Library, betas: str, out: str, names: Optional[Sequence[str]] = None,
                  ages: Optional[Dict[str, Any]] = None, sexes: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    cc = _engine(lib)
    import numpy as np
    wanted = clock_names(names)
    try:
        dnam = cc.load_betas(betas)
    except (ValueError, OSError) as exc:
        raise LKError(f"could not read the beta matrix: {exc}", "bad_input", 3) from exc
    samples = [str(s) for s in dnam.columns]
    ref = cc.ImputeRef()
    table: Dict[str, Dict[str, Any]] = {s: {} for s in samples}
    report: Dict[str, Any] = {}
    for name in wanted:
        key = CLOCKS[name]
        spec = cc.CLOCKS[key]
        if key in getattr(cc, "MODEL_BLOCKERS", {}):
            report[name] = {"status": "unavailable", "reason": cc.MODEL_BLOCKERS[key]}
            continue
        note = None
        if spec["kind"] == "dunedin":
            vals, n_feat, missing = cc.predict_dunedin(dnam)
            cover = {s: (n_feat - int(missing[s])) / n_feat if n_feat else 1.0 for s in dnam.columns}
        else:
            feats = cc.model_cpgs(spec)
            d2, missing, _ = cc.impute_missing(dnam, feats, ref)
            cover = {s: (len(feats) - len(missing[s])) / len(feats) if feats else 1.0 for s in dnam.columns}
            if spec["kind"] == "grim":
                vals, skipped = {}, 0
                for s in dnam.columns:
                    age, sex = (ages or {}).get(str(s)), str((sexes or {}).get(str(s), "")).strip().lower()
                    code = 0 if sex in ("f", "female", "女") else 1 if sex in ("m", "male", "男") else None
                    try:
                        age = float(age)
                    except (TypeError, ValueError):
                        age = None
                    if age is None or code is None:
                        skipped += 1
                        continue
                    vals[s] = float(cc.predict_grim(d2[[s]], spec, age, code)[s])
                note = f"{skipped} sample(s) without age and sex have no value" if skipped else None
            else:
                vals = cc.predict_linear(d2, spec)
        done = 0
        for s in dnam.columns:
            v = vals.get(s) if isinstance(vals, dict) else vals[s]
            if v is not None and np.isfinite(float(v)):
                table[str(s)][name] = float(v)
                done += 1
        covs = sorted(cover.values())
        report[name] = {"status": "ok" if done else "no_values", "samples_with_value": done, "unit": spec["unit"],
                        "tier": "research_only" if name in RESEARCH_ONLY else "published",
                        "median_cpg_coverage": round(covs[len(covs) // 2], 3) if covs else None}
        if note:
            report[name]["note"] = note
        if covs and covs[len(covs) // 2] < 0.8:
            report[name]["warning"] = "more than a fifth of this clock's CpGs are missing from the data and were imputed"
    columns = [n for n in wanted if report.get(n, {}).get("status") == "ok"]
    path = Path(out).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["gsm_id"] + columns)
        for s in samples:
            w.writerow([s] + [("" if table[s].get(c) is None else repr(table[s][c])) for c in columns])
    return {"method": "series clocks (epiage)", "label_zh": "队列的时钟读数：对数据集里每个样本运行本库自带的甲基化时钟（研究用途）",
            "status": "ok" if columns else "not_computed", "samples": len(samples), "cpgs_in_data": int(dnam.shape[0]),
            "values_file": str(path), "clocks": report, **lib.stamp(),
            "caveats_zh": ["时钟按全血数据训练和补缺；其他组织的读数只适合组间比较，不能当作年龄。",
                           "标 research_only 的时钟（GrimAge、DunedinPACE）许可限于研究用途。"]}
