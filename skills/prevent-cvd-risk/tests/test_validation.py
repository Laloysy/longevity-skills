"""Case-by-case agreement with an independent implementation, preventr 0.12.2.

tests/preventr_comparison.csv holds 32 synthetic people (not real persons) and
preventr's outputs, produced by tests/preventr_reference.R:
  *_pr3     preventr::estimate_risk(), which rounds risks to 3 decimals;
  *_prfull  preventr's internal run_models(dp = 15), unrounded.
Inputs are in the paper's units (cholesterol mg/dl); the skill reads mmol/L,
converted with the supplement's factor 0.02586.
"""
import csv
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
TABLE = ROOT / 'tests' / 'preventr_comparison.csv'
OUTCOMES = ('total_cvd', 'ascvd', 'heart_failure')


def round_half_up(value, digits=3):
    # preventr's helper: trunc(|x| * 10^d + 0.5 + sqrt(eps)) / 10^d
    return math.trunc(abs(value) * 10 ** digits + 0.5 + math.sqrt(2.220446049250313e-16)) / 10 ** digits


def cases():
    with TABLE.open(newline='') as fh:
        return list(csv.DictReader(fh))


def mine(row):
    from personal_report import outputs
    values = dict(tc_mmol_l=float(row['total_c_mg_dl']) * 0.02586, hdl_mmol_l=float(row['hdl_c_mg_dl']) * 0.02586,
                  sbp_mmhg=float(row['sbp']), bmi_kg_m2=float(row['bmi']), egfr_ml_min_1_73m2=float(row['egfr']),
                  smoker=int(row['smoking']), diabetes=int(row['dm']), bp_treated=int(row['bp_tx']),
                  statin=int(row['statin']))
    if row['uacr_mg_g']:
        values['uacr_mg_g'] = float(row['uacr_mg_g'])
    return outputs(values, float(row['age']), row['sex'])


def test_table_covers_varied_people():
    rows = cases()
    assert len(rows) >= 20
    assert {r['sex'] for r in rows} == {'female', 'male'}
    assert {r['model'] for r in rows} == {'base', 'uacr'}
    assert min(float(r['age']) for r in rows) == 30 and max(float(r['age']) for r in rows) == 79
    assert any(float(r['sbp']) < 110 for r in rows) and any(float(r['egfr']) < 60 for r in rows)
    assert any(float(r['bmi']) >= 30 for r in rows) and any(float(r['bmi']) < 30 for r in rows)
    for flag in ('smoking', 'dm', 'bp_tx', 'statin'):
        assert {r[flag] for r in rows} == {'0', '1'}


def test_matches_preventr_0_12_2():
    worst_full = worst_3dp = 0.0
    for row in cases():
        out = mine(row)
        assert out['model'] == row['model'], row['case']
        for years in (10, 30):
            for outcome in OUTCOMES:
                risk = out[f'risk_{years}y_{outcome}_pct'] / 100
                full = float(row[f'risk_{years}y_{outcome}_prfull'])
                shown = float(row[f'risk_{years}y_{outcome}_pr3'])
                # Same 3-decimal value as preventr's public output, for every output.
                assert round_half_up(risk) == shown, (row['case'], years, outcome, risk, shown)
                worst_full = max(worst_full, abs(risk - full))
                worst_3dp = max(worst_3dp, abs(risk - shown))
    assert worst_full < 1e-12
    assert worst_3dp <= 0.0005
