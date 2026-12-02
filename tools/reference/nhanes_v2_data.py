"""NHANES 2001-2018 public files for the v2 clinical models: download, read and harmonise.

Shared by fit_lab_age_v2.py and fit_survival_v2.py. Third-party libraries (pandas, numpy) are fine here; the engine
never imports this file.

Files are fetched from the CDC once into RAW (default ~/longevity-bench-eval/nhanes/raw, outside the repository;
override with NHANES_RAW). Cycles:
  C 2003-2004  D 2005-2006  E 2007-2008  F 2009-2010  G 2011-2012  H 2013-2014  I 2015-2016  J 2017-2018   (training/hold-out)
  B 2001-2002                                                                                              (mortality comparison only)
1999-2000 (A) is never read. 2001-2002 (B) is read only by the mortality comparison and never by fitting, tuning or
feature choice; `load(cycles)` refuses B unless allow_test=True.

Unit harmonisation (all to the units of the 2005+ BIOPRO SI columns, see FEATURES):
  * everything is read from the conventional-unit columns and converted with fixed factors, so a cycle that lacks an
    SI column does not change the arithmetic;
  * serum creatinine 2005-2006: NHANES recommends recalibrating to the standardised (IDMS-traceable) method,
    Cr_std = -0.016 + 0.978 x Cr (BIOPRO_D documentation, "Analytic notes"); applied. 2003-2004 and 2007+ are used as
    published (2007+ are IDMS traceable; NHANES gives no correction for 2003-2004). 2001-2002: none needed per NHANES.
  * CRP: 2001-2010 LBXCRP (mg/dL, Dade Behring nephelometry, lower limit 0.01 mg/dL) and 2015-2018 LBXHSCRP (mg/L,
    high-sensitivity). Converted to mg/L and floored at 0.2 mg/L in both, so the low end is coded alike.
    2011-2014 have no CRP (left missing).
  * HDL and total cholesterol: 2003-2004 from L13_C (LBXHDD, LBXTC), later from HDL_x (LBDHDD) and TCHOL_x (LBXTC).
  * blood pressure: mean of the available readings 1-4 (diastolic 0 treated as missing).
  * age is top-coded at 85 in 2001-2006 and at 80 from 2007; every cycle is top-coded at 80 here.
  * serum glucose and triglycerides are the biochemistry-panel values (not fasting-subsample values).
  * vitamin A (retinol) and vitamin E (alpha-tocopherol), serum, umol/L: 2003-2004 L45VIT_C and 2005-2006 VITAEC_D only
    (SI columns; 2003-2004 vitamin E from LBXATC x 0.02322). Missing in every other cycle (the models treat it as not
    measured). Whole-blood cadmium, nmol/L (LBXBCD ug/L x 8.897): L06BMT_C 2003-2004, PBCD_D..PBCD_J (from 2011 a
    subsample). Added 2026-12-02 because inputs the engine received named them while no model used them; no
    threshold or setting was chosen by a benchmark score.
Cystatin C was measured only in 1999-2002 surplus sera, so it cannot be learned from 2003-2018 and is not a feature.
Ferritin is measured mainly in women 12-49 (its presence would itself reveal age), so it is not a feature.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

RAW = Path(os.environ.get("NHANES_RAW", str(Path.home() / "longevity-bench-eval" / "nhanes" / "raw")))
YEAR = {"B": 2001, "C": 2003, "D": 2005, "E": 2007, "F": 2009, "G": 2011, "H": 2013, "I": 2015, "J": 2017}
TRAIN_CYCLES = ["C", "D", "E", "F", "G", "H", "I", "J"]
EXCLUDE_LIST = Path.home() / "longevity-bench-eval" / "splits" / "longevitybench_test_individuals.json"

# table -> file name per cycle (None = not collected in that cycle)
TABLES: Dict[str, Dict[str, Optional[str]]] = {
    "DEMO": {c: f"DEMO_{c}" for c in YEAR},
    "BIO": {"B": "L40_B", "C": "L40_C", **{c: f"BIOPRO_{c}" for c in "DEFGHIJ"}},
    "CBC": {"B": "L25_B", "C": "L25_C", **{c: f"CBC_{c}" for c in "DEFGHIJ"}},
    "GHB": {"B": "L10_B", "C": "L10_C", **{c: f"GHB_{c}" for c in "DEFGHIJ"}},
    "HDL": {"B": "L13_B", "C": "L13_C", **{c: f"HDL_{c}" for c in "DEFGHIJ"}},
    "TCHOL": {"B": "L13_B", "C": "L13_C", **{c: f"TCHOL_{c}" for c in "DEFGHIJ"}},
    "CRP": {"B": "L11_B", "C": "L11_C", "D": "CRP_D", "E": "CRP_E", "F": "CRP_F", "G": None, "H": None, "I": "HSCRP_I", "J": "HSCRP_J"},
    "B12": {"B": "L06_B", "C": "L06NB_C", "D": "B12_D", "E": None, "F": None, "G": "VITB12_G", "H": "VITB12_H", "I": None, "J": None},
    "BMX": {c: f"BMX_{c}" for c in YEAR},
    "BPX": {c: f"BPX_{c}" for c in YEAR},
    "MCQ": {c: f"MCQ_{c}" for c in YEAR},
    "DIQ": {c: f"DIQ_{c}" for c in YEAR},
    "SMQ": {c: f"SMQ_{c}" for c in YEAR},
    "HUQ": {c: f"HUQ_{c}" for c in YEAR},
    "PFQ": {c: f"PFQ_{c}" for c in YEAR},
    "KIQ": {"B": "KIQ_U_B", "C": "KIQ_U_C", "D": "KIQ_U_D", "E": "KIQ_U_E", "F": "KIQ_U_F", "G": "KIQ_U_G", "H": "KIQ_U_H", "I": "KIQ_U_I", "J": "KIQ_U_J"},
    "BPQ": {c: f"BPQ_{c}" for c in YEAR},
    "RXQ": {c: f"RXQ_RX_{c}" for c in YEAR},
    # added 2026-12-02: serum vitamin A and E (2003-2006 only) and whole-blood cadmium (2003-2018)
    "VIT": {"C": "L45VIT_C", "D": "VITAEC_D"},
    "PBCD": {"C": "L06BMT_C", **{c: f"PBCD_{c}" for c in "DEFGHIJ"}},
}
MORT = "NHANES_{a}_{b}_MORT_2019_PUBLIC.dat"


def url(cycle: str, name: str) -> str:
    return f"https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{YEAR[cycle]}/DataFiles/{name}.xpt"


def fetch(cycles: List[str]) -> List[str]:
    """Download what is missing; returns the files that could not be fetched."""
    RAW.mkdir(parents=True, exist_ok=True)
    failed = []
    jobs = []
    for table, per in TABLES.items():
        for c in cycles:
            name = per.get(c)
            if name:
                jobs.append((RAW / f"{name}.XPT", url(c, name)))
    jobs.append((RAW / "RXQ_DRUG.XPT", "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/1988/DataFiles/RXQ_DRUG.xpt"))
    for c in cycles:
        y = YEAR[c]
        f = MORT.format(a=y, b=y + 1)
        jobs.append((RAW / f, f"https://ftp.cdc.gov/pub/Health_Statistics/NCHS/datalinkage/linked_mortality/{f}"))
    from concurrent.futures import ThreadPoolExecutor

    def one(job):
        path, u = job
        if path.is_file() and path.stat().st_size > 2000:
            return None
        tmp = path.with_suffix(path.suffix + ".part")
        cmd = ["curl", "-s", "-L", "-f", "--retry", "3", "-m", "900", "-o", str(tmp), u]
        try:
            import certifi   # ftp.cdc.gov sends a chain the system store may not complete
            cmd[1:1] = ["--cacert", certifi.where()]
        except ImportError:
            pass
        r = subprocess.run(cmd)
        if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 2000 and not tmp.read_bytes()[:15].lower().startswith(b"<!doctype"):
            tmp.rename(path)
            return None
        tmp.unlink(missing_ok=True)
        return u

    with ThreadPoolExecutor(8) as pool:
        failed = [u for u in pool.map(one, jobs) if u]
    return failed


def _read(name: Optional[str], cols: List[str]) -> Optional[pd.DataFrame]:
    if not name:
        return None
    path = RAW / f"{name}.XPT"
    if not path.is_file():
        return None
    t = pd.read_sas(path, format="xport")
    keep = ["SEQN"] + [c for c in cols if c in t.columns]
    t = t[keep].copy()
    t["SEQN"] = t["SEQN"].astype(int)
    num = t.select_dtypes("number").columns
    t[num] = t[num].mask(t[num].abs() < 1e-50, 0.0)   # SAS transport stores 0 as 5.4e-79
    return t.drop_duplicates("SEQN")


def _first(t: pd.DataFrame, names: List[str]) -> pd.Series:
    for n in names:
        if n in t.columns:
            return t[n]
    return pd.Series(np.nan, index=t.index)


def mortality(cycle: str) -> pd.DataFrame:
    y = YEAR[cycle]
    path = RAW / MORT.format(a=y, b=y + 1)
    m = pd.read_fwf(path, colspecs=[(0, 6), (14, 15), (15, 16), (16, 19), (42, 45), (45, 48)],
                    names=["SEQN", "ELIGSTAT", "MORTSTAT", "UCOD", "PERMTH_INT", "PERMTH_EXM"], na_values=["."], dtype=str)
    for c in m.columns:
        m[c] = pd.to_numeric(m[c].str.strip(), errors="coerce")
    m = m[m.ELIGSTAT == 1].dropna(subset=["MORTSTAT", "PERMTH_EXM"])
    m["SEQN"] = m["SEQN"].astype(int)
    return m[["SEQN", "MORTSTAT", "UCOD", "PERMTH_EXM"]]


def excluded_seqn() -> set:
    """SEQNs of a benchmark's test individuals: used only to drop them (all are 1999-2002, so none should match)."""
    import json
    if not EXCLUDE_LIST.is_file():
        return set()
    try:
        d = json.loads(EXCLUDE_LIST.read_text())
    except (OSError, ValueError):
        return set()
    vals = d.get("nhanes_seqn") if isinstance(d, dict) else None
    return {int(float(v)) for v in (vals or [])}


MG_DL = {"creatinine": 88.4, "glucose": 0.0555, "total_bilirubin": 17.1, "uric_acid": 59.48,
         "total_cholesterol": 0.02586, "triglycerides": 0.01129, "hdl": 0.02586, "calcium": 0.2495, "phosphorus": 0.3229}

# feature -> (description, unit in the model)
FEATURES = {
    "albumin": "g/L", "alkaline_phosphatase": "U/L", "urea": "mg/dL BUN", "creatinine": "umol/L", "glucose": "mmol/L",
    "total_bilirubin": "umol/L", "uric_acid": "umol/L", "total_cholesterol": "mmol/L", "triglycerides": "mmol/L",
    "hdl": "mmol/L", "ast": "U/L", "alt": "U/L", "ggt": "U/L", "ldh": "U/L", "total_protein": "g/L", "globulin": "g/L",
    "sodium": "mmol/L", "potassium": "mmol/L", "chloride": "mmol/L", "bicarbonate": "mmol/L", "calcium": "mmol/L",
    "phosphorus": "mmol/L", "iron": "umol/L", "wbc": "10^9/L", "lymphocyte_pct": "%", "monocyte_pct": "%", "neutrophil_pct": "%",
    "eosinophil_pct": "%", "basophil_pct": "%", "rbc": "10^12/L", "hemoglobin": "g/dL", "hematocrit": "%", "mcv": "fL",
    "mch": "pg", "mchc": "g/dL", "rdw": "%", "platelets": "10^9/L", "mpv": "fL", "hba1c": "%", "crp": "mg/L",
    "vitamin_b12": "pmol/L", "bmi": "kg/m^2", "height": "cm", "weight": "kg", "waist": "cm", "sbp": "mmHg", "dbp": "mmHg",
    "pulse": "/min",
    "vitamin_a": "umol/L", "vitamin_e": "umol/L", "cadmium": "nmol/L",
}


def load(cycles: List[str], allow_test: bool = False) -> pd.DataFrame:
    """One row per participant aged 18+ with the harmonised features, background answers and linked mortality."""
    if ("B" in cycles or "A" in cycles) and not allow_test:
        raise SystemExit("1999-2002 must not be loaded for fitting")
    if "A" in cycles:
        raise SystemExit("1999-2000 is never read")
    frames = []
    for c in cycles:
        demo = _read(TABLES["DEMO"][c], ["RIDAGEYR", "RIAGENDR", "RIDEXPRG", "DMDEDUC2", "RIDRETH1", "WTMEC2YR"])
        df = demo.rename(columns={"RIDAGEYR": "age", "RIAGENDR": "sex_code"})
        df["cycle"] = c
        bio = _read(TABLES["BIO"][c], ["LBXSAL", "LBXSAPSI", "LBXSBU", "LBXSCR", "LBXSGL", "LBXSTB", "LBXSUA", "LBXSCH", "LBXSTR",
                                       "LBXSASSI", "LBXSATSI", "LBXSGTSI", "LBXSLDSI", "LBXSTP", "LBXSGB", "LBXSNASI", "LBXSKSI",
                                       "LBXSCLSI", "LBXSC3SI", "LBXSCA", "LBXSPH", "LBXSIR",
                                       "LBDSAPSI", "LBDSCR", "LBDSTB", "LBDSLDSI", "LBDSPH"])
        for new, old in (("LBXSAPSI", "LBDSAPSI"), ("LBXSCR", "LBDSCR"), ("LBXSTB", "LBDSTB"), ("LBXSLDSI", "LBDSLDSI"), ("LBXSPH", "LBDSPH")):
            if new not in bio.columns and old in bio.columns:   # 2001-2002 names
                bio[new] = bio[old]
        f = pd.DataFrame({"SEQN": bio.SEQN})
        f["albumin"] = bio["LBXSAL"] * 10
        f["alkaline_phosphatase"] = bio["LBXSAPSI"]
        f["urea"] = bio["LBXSBU"]
        cr = bio["LBXSCR"]
        if c == "D":
            cr = -0.016 + 0.978 * cr
        f["creatinine"] = cr * MG_DL["creatinine"]
        f["glucose"] = bio["LBXSGL"] * MG_DL["glucose"]
        f["total_bilirubin"] = bio["LBXSTB"] * MG_DL["total_bilirubin"]
        f["uric_acid"] = bio["LBXSUA"] * MG_DL["uric_acid"]
        f["triglycerides"] = bio["LBXSTR"] * MG_DL["triglycerides"]
        f["ast"], f["alt"], f["ggt"], f["ldh"] = bio["LBXSASSI"], bio["LBXSATSI"], bio["LBXSGTSI"], bio["LBXSLDSI"]
        f["total_protein"] = bio["LBXSTP"] * 10
        f["globulin"] = bio["LBXSGB"] * 10
        f["sodium"], f["potassium"], f["chloride"], f["bicarbonate"] = bio["LBXSNASI"], bio["LBXSKSI"], bio["LBXSCLSI"], bio["LBXSC3SI"]
        f["calcium"] = bio["LBXSCA"] * MG_DL["calcium"]
        f["phosphorus"] = bio["LBXSPH"] * MG_DL["phosphorus"]
        f["iron"] = bio["LBXSIR"] * 0.179
        df = df.merge(f, on="SEQN", how="left")
        cbc = _read(TABLES["CBC"][c], ["LBXWBCSI", "LBXLYPCT", "LBXMOPCT", "LBXNEPCT", "LBXEOPCT", "LBXBAPCT", "LBXRBCSI", "LBXHGB",
                                       "LBXHCT", "LBXMCVSI", "LBXMCHSI", "LBXMC", "LBXRDW", "LBXPLTSI", "LBXMPSI"])
        cbc = cbc.rename(columns={"LBXWBCSI": "wbc", "LBXLYPCT": "lymphocyte_pct", "LBXMOPCT": "monocyte_pct", "LBXNEPCT": "neutrophil_pct",
                                  "LBXEOPCT": "eosinophil_pct", "LBXBAPCT": "basophil_pct", "LBXRBCSI": "rbc", "LBXHGB": "hemoglobin",
                                  "LBXHCT": "hematocrit", "LBXMCVSI": "mcv", "LBXMCHSI": "mch", "LBXMC": "mchc", "LBXRDW": "rdw",
                                  "LBXPLTSI": "platelets", "LBXMPSI": "mpv"})
        df = df.merge(cbc, on="SEQN", how="left")
        ghb = _read(TABLES["GHB"][c], ["LBXGH"])
        df = df.merge(ghb.rename(columns={"LBXGH": "hba1c"}), on="SEQN", how="left")
        hdl = _read(TABLES["HDL"][c], ["LBDHDD", "LBXHDD", "LBDHDL"])
        hdl = pd.DataFrame({"SEQN": hdl.SEQN, "hdl": _first(hdl, ["LBDHDD", "LBXHDD", "LBDHDL"]) * MG_DL["hdl"]})
        df = df.merge(hdl, on="SEQN", how="left")
        tc = _read(TABLES["TCHOL"][c], ["LBXTC"])
        df = df.merge(pd.DataFrame({"SEQN": tc.SEQN, "total_cholesterol": tc["LBXTC"] * MG_DL["total_cholesterol"]}), on="SEQN", how="left")
        crp = _read(TABLES["CRP"][c], ["LBXCRP", "LBXHSCRP"])
        if crp is not None:
            v = crp["LBXHSCRP"] if "LBXHSCRP" in crp.columns else crp["LBXCRP"] * 10
            df = df.merge(pd.DataFrame({"SEQN": crp.SEQN, "crp": np.maximum(v, 0.2)}), on="SEQN", how="left")
        else:
            df["crp"] = np.nan
        b12 = _read(TABLES["B12"][c], ["LBXB12", "LBDB12SI", "LBDB12"])
        if b12 is not None and len(b12.columns) > 1:
            v = _first(b12, ["LBXB12", "LBDB12"]) * 0.738  # pg/mL -> pmol/L
            df = df.merge(pd.DataFrame({"SEQN": b12.SEQN, "vitamin_b12": v}), on="SEQN", how="left")
        else:
            df["vitamin_b12"] = np.nan
        vit = _read(TABLES["VIT"].get(c), ["LBDVIASI", "LBDVIESI", "LBXVIA", "LBXVIE", "LBXATC"])
        if vit is not None:
            # SI columns; 2003-2004 names alpha-tocopherol LBXATC (ug/dL; x0.02322 -> umol/L) where LBDVIESI is absent
            va = vit["LBDVIASI"] if "LBDVIASI" in vit else vit.get("LBXVIA", pd.Series(np.nan, index=vit.index)) * 0.0349
            ve = vit["LBDVIESI"] if "LBDVIESI" in vit else _first(vit, ["LBXVIE", "LBXATC"]) * 0.02322
            df = df.merge(pd.DataFrame({"SEQN": vit.SEQN, "vitamin_a": va, "vitamin_e": ve}), on="SEQN", how="left")
        else:
            df[["vitamin_a", "vitamin_e"]] = np.nan
        cd = _read(TABLES["PBCD"].get(c), ["LBXBCD"])
        if cd is not None:
            df = df.merge(pd.DataFrame({"SEQN": cd.SEQN, "cadmium": cd["LBXBCD"] * 8.897}), on="SEQN", how="left")   # ug/L -> nmol/L
        else:
            df["cadmium"] = np.nan
        bmx = _read(TABLES["BMX"][c], ["BMXBMI", "BMXHT", "BMXWT", "BMXWAIST"])
        df = df.merge(bmx.rename(columns={"BMXBMI": "bmi", "BMXHT": "height", "BMXWT": "weight", "BMXWAIST": "waist"}), on="SEQN", how="left")
        bpx = _read(TABLES["BPX"][c], [f"BPXSY{i}" for i in range(1, 5)] + [f"BPXDI{i}" for i in range(1, 5)] + ["BPXPLS"])
        if bpx is not None:
            sy = bpx[[f"BPXSY{i}" for i in range(1, 5) if f"BPXSY{i}" in bpx.columns]].mean(axis=1)
            di = bpx[[f"BPXDI{i}" for i in range(1, 5) if f"BPXDI{i}" in bpx.columns]].where(lambda x: x > 1).mean(axis=1)
            df = df.merge(pd.DataFrame({"SEQN": bpx.SEQN, "sbp": sy, "dbp": di, "pulse": bpx.get("BPXPLS")}), on="SEQN", how="left")
        else:
            df[["sbp", "dbp", "pulse"]] = np.nan
        df = df.merge(background(c), on="SEQN", how="left")
        try:
            df = df.merge(mortality(c), on="SEQN", how="left")
        except FileNotFoundError:
            df[["MORTSTAT", "UCOD", "PERMTH_EXM"]] = np.nan
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out = out[(out.age >= 18) & (out.RIDEXPRG.fillna(2) != 1)].copy()
    out["age_raw"] = out["age"]
    out["age"] = out["age"].clip(upper=80)
    out["sex"] = np.where(out.sex_code == 1, "male", "female")
    bad = excluded_seqn() & set(out.SEQN)
    if bad and not allow_test:
        raise SystemExit(f"{len(bad)} benchmark test individuals in the training cycles")
    out = out[~out.SEQN.isin(bad)]
    return out


# ---- structured background -------------------------------------------------------------------------------------

def _yes(s: pd.Series) -> pd.Series:
    """NHANES 1 = yes, 2 = no; 7/9 refused/don't know -> missing."""
    return s.map({1: 1.0, 2: 0.0})


# model term -> Multum category names (any level) whose drugs count; "~X" = any category name containing X
DRUG_CLASSES = {
    "insulin": ["INSULIN"],
    "antidiabetic_non_insulin": ["SULFONYLUREAS", "BIGUANIDES", "SGLT-2 INHIBITORS", "ANTIDIABETIC COMBINATIONS", "~MEGLITINIDE",
                                 "~ALPHA-GLUCOSIDASE", "~THIAZOLIDINEDIONE", "~DIPEPTIDYL", "~INCRETIN", "~AMYLIN", "~GLP-1"],
    "statin": ["~STATINS"],
    "antihypertensive": ["~ANGIOTENSIN", "~ACE INHIBITORS", "~BETA BLOCKERS", "~BETA-ADRENERGIC BLOCKING", "~CALCIUM CHANNEL",
                         "~ANTIHYPERTENSIVE", "~ANTIADRENERGIC", "~THIAZIDE", "~POTASSIUM-SPARING", "~POTASSIUM SPARING",
                         "~ALDOSTERONE", "RENIN INHIBITORS", "VASODILATORS"],
    "loop_diuretic": ["LOOP DIURETICS"],
    "anticoagulant": ["ANTICOAGULANTS"],
    "antiplatelet": ["ANTIPLATELET AGENTS", "PLATELET AGGREGATION INHIBITORS"],
    "digoxin": ["INOTROPIC AGENTS"],
    "antianginal": ["ANTIANGINAL AGENTS"],
    "inhaled_respiratory": ["BRONCHODILATORS", "ADRENERGIC BRONCHODILATORS", "ANTICHOLINERGIC BRONCHODILATORS", "BRONCHODILATOR COMBINATIONS",
                            "INHALED CORTICOSTEROIDS", "RESPIRATORY INHALANT PRODUCTS"],
    "opioid": ["NARCOTIC ANALGESICS", "NARCOTIC ANALGESIC COMBINATIONS"],
    "antidepressant": ["~ANTIDEPRESSANTS"],
    "antineoplastic": ["ANTINEOPLASTICS", "MISCELLANEOUS ANTINEOPLASTICS", "ANTINEOPLASTIC HORMONES", "ANTINEOPLASTIC INTERFERONS"],
    "systemic_corticosteroid": ["GLUCOCORTICOIDS"],
    "immunosuppressant": ["IMMUNOSUPPRESSIVE AGENTS", "OTHER IMMUNOSUPPRESSANTS", "SELECTIVE IMMUNOSUPPRESSANTS"],
    "thyroid_hormone": ["THYROID HORMONES"],
}


def _classes_of(names: List[str]) -> set:
    terms = set()
    for term, pats in DRUG_CLASSES.items():
        for pat in pats:
            if any((pat[1:] in n) if pat.startswith("~") else (pat == n) for n in names):
                terms.add(term)
    return terms


def _drug_classes() -> Dict[str, set]:
    """Multum drug id -> set of model terms."""
    t = pd.read_sas(RAW / "RXQ_DRUG.XPT", format="xport", encoding="latin-1")
    cols = [c for c in t.columns if c.startswith("RXDDCN")]
    out: Dict[str, set] = {}
    for _, r in t.iterrows():
        names = [str(r[c]).strip().upper() for c in cols if isinstance(r[c], str) and r[c].strip()]
        terms = _classes_of(names)
        if terms:
            out[str(r["RXDDRGID"]).strip()] = terms
    return out


_DRUGS: Optional[Dict[str, set]] = None


def background(c: str) -> pd.DataFrame:
    global _DRUGS
    demo = _read(TABLES["DEMO"][c], ["DMDEDUC2"])
    b = pd.DataFrame({"SEQN": demo.SEQN})
    b["education"] = demo["DMDEDUC2"].where(demo["DMDEDUC2"].isin([1, 2, 3, 4, 5]))   # 1 <9th grade ... 5 college graduate
    mcq = _read(TABLES["MCQ"][c], ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F", "MCQ160G", "MCQ160K", "MCQ170K",
                                   "MCQ160L", "MCQ160O", "MCQ220"])
    m = pd.DataFrame({"SEQN": mcq.SEQN})
    m["heart_failure"] = _yes(mcq.get("MCQ160B"))
    chd = pd.concat([_yes(mcq.get(k)) for k in ("MCQ160C", "MCQ160D", "MCQ160E") if k in mcq], axis=1)
    m["coronary_heart_disease"] = chd.max(axis=1, skipna=True).where(chd.notna().any(axis=1))
    m["stroke"] = _yes(mcq.get("MCQ160F"))
    copd_parts = [_yes(mcq["MCQ160G"])]
    if "MCQ160O" in mcq:
        copd_parts.append(_yes(mcq["MCQ160O"]))
    if "MCQ170K" in mcq:
        copd_parts.append(_yes(mcq["MCQ170K"]))   # still has chronic bronchitis
    cp = pd.concat(copd_parts, axis=1)
    m["copd"] = cp.max(axis=1, skipna=True).where(cp.notna().any(axis=1))
    m["liver_disease"] = _yes(mcq.get("MCQ160L"))
    m["cancer"] = _yes(mcq.get("MCQ220"))
    b = b.merge(m, on="SEQN", how="left")
    diq = _read(TABLES["DIQ"][c], ["DIQ010"])
    b = b.merge(pd.DataFrame({"SEQN": diq.SEQN, "diabetes": diq["DIQ010"].map({1: 1.0, 2: 0.0, 3: 0.0})}), on="SEQN", how="left")
    kiq = _read(TABLES["KIQ"][c], ["KIQ022", "KIQ020"])
    if kiq is not None:
        b = b.merge(pd.DataFrame({"SEQN": kiq.SEQN, "chronic_kidney_disease": _yes(_first(kiq, ["KIQ022", "KIQ020"]))}), on="SEQN", how="left")
    else:
        b["chronic_kidney_disease"] = np.nan
    bpq = _read(TABLES["BPQ"][c], ["BPQ020"])
    b = b.merge(pd.DataFrame({"SEQN": bpq.SEQN, "hypertension": _yes(bpq["BPQ020"])}), on="SEQN", how="left")
    smq = _read(TABLES["SMQ"][c], ["SMQ020", "SMQ040"])
    s = pd.DataFrame({"SEQN": smq.SEQN})
    ever = smq["SMQ020"].map({1: True, 2: False})
    now = smq["SMQ040"].map({1: True, 2: True, 3: False})
    s["smoking_current"] = np.where(ever.isna(), np.nan, np.where(ever & (now == True), 1.0, 0.0))  # noqa: E712
    s["smoking_former"] = np.where(ever.isna(), np.nan, np.where(ever & (now == False), 1.0, 0.0))  # noqa: E712
    b = b.merge(s, on="SEQN", how="left")
    huq = _read(TABLES["HUQ"][c], ["HUQ010"])
    b = b.merge(pd.DataFrame({"SEQN": huq.SEQN, "self_rated_health": huq["HUQ010"].where(huq["HUQ010"].isin([1, 2, 3, 4, 5]))}), on="SEQN", how="left")
    # any limitation: work (PFQ049; 2001-2002 PFQ048), walking equipment (PFQ054; not asked this way in 2001-2002),
    # memory/confusion (PFQ057; 2001-2002 PFQ056), any other activity (PFQ059; asked only of those who said no before)
    pfq = _read(TABLES["PFQ"][c], ["PFQ049", "PFQ054", "PFQ057", "PFQ059", "PFQ048", "PFQ055", "PFQ056"])
    for new, old in (("PFQ049", "PFQ048"), ("PFQ057", "PFQ056")):
        if new not in pfq.columns and old in pfq.columns:     # 2001-2002 numbering of the same questions
            pfq[new] = pfq[old]
    parts = pd.concat([_yes(pfq[k]) if k in pfq else pd.Series(np.nan, index=pfq.index) for k in ("PFQ049", "PFQ054", "PFQ057", "PFQ059")], axis=1)
    # yes if any answer is yes; no if the work and memory questions (asked of every adult in every cycle) are both no
    lim = np.where((parts == 1).any(axis=1), 1.0, np.where(parts.iloc[:, 0].eq(0) & parts.iloc[:, 2].eq(0), 0.0, np.nan))
    b = b.merge(pd.DataFrame({"SEQN": pfq.SEQN, "activity_limited": lim}), on="SEQN", how="left")
    # prescription medicines in the past 30 days
    rx = pd.read_sas(RAW / f"{TABLES['RXQ'][c]}.XPT", format="xport", encoding="latin-1")
    rx["SEQN"] = rx["SEQN"].astype(int)
    if "RXDUSE" not in rx and "RXD030" in rx:      # 2001-2002 names
        rx = rx.rename(columns={"RXD030": "RXDUSE", "RXD295": "RXDCOUNT"})
    use = rx.groupby("SEQN")["RXDUSE"].first().map({1: 1.0, 2: 0.0}) if "RXDUSE" in rx else None
    cnt = rx.groupby("SEQN")["RXDCOUNT"].first() if "RXDCOUNT" in rx else rx.groupby("SEQN").size()
    r = pd.DataFrame({"SEQN": use.index, "rx_use": use.values})
    r["rx_count"] = np.where(r.rx_use == 0, 0.0, cnt.reindex(r.SEQN).values)
    r.loc[r.rx_use.isna(), "rx_count"] = np.nan
    if _DRUGS is None:
        _DRUGS = _drug_classes()
    ids = rx[["SEQN", "RXDDRGID"]].dropna()
    ids = ids.assign(RXDDRGID=ids["RXDDRGID"].astype(str).str.strip())
    for term in DRUG_CLASSES:
        took = {s_ for s_, d in zip(ids.SEQN, ids.RXDDRGID) if term in _DRUGS.get(d, ())}
        r[f"rx_{term}"] = np.where(r.rx_use.isna(), np.nan, r.SEQN.isin(took).astype(float))
    b = b.merge(r.drop(columns=["rx_use"]), on="SEQN", how="left")
    return b


if __name__ == "__main__":
    import sys
    cyc = sys.argv[1:] or TRAIN_CYCLES
    bad = fetch(cyc)
    print("failed:", bad)
