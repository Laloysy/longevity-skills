"""Printed Table 2 odds ratios test relative effects, not absolute calibration.

No paper-printed individual absolute risk exists in the inspected material.
The input fixture below is synthetic; it is not a claimed worked example.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import personal_report as report
import presets

BASE = dict(age=62, race_code=1, education_level=4, bmi_kg_m2=27,
            copd=0, personal_cancer_history=0, family_lung_cancer_history=0,
            current_smoker=0, cigarettes_per_day_count=20,
            smoking_duration_years=27, quit_years=10)


@pytest.mark.parametrize('key,value,printed_or', [
    ('age', 63, 1.081), ('race_code', 2, 1.484),
    ('race_code', 3, 0.475), ('race_code', 4, 0.627),
    ('race_code', 5, 1.000), ('race_code', 6, 2.793),
    ('education_level', 5, 0.922), ('bmi_kg_m2', 28, 0.973),
    ('copd', 1, 1.427), ('personal_cancer_history', 1, 1.582),
    ('family_lung_cancer_history', 1, 1.799),
    ('smoking_duration_years', 28, 1.032), ('quit_years', 11, 0.970),
])
def test_table2_printed_odds_ratios(key, value, printed_or):
    # Table 2: odds ratios are rounded to three decimals.
    difference = report.logit(dict(BASE, **{key: value})) - report.logit(BASE)
    assert math.exp(difference) == pytest.approx(printed_or, abs=0.00051)


def test_table2_current_versus_former_odds_ratio():
    # Hold quit time at zero for both (former smoker has just quit).
    former = dict(BASE, quit_years=0)
    current = dict(former, current_smoker=1)
    assert math.exp(report.logit(current) - report.logit(former)) == pytest.approx(1.297, abs=0.00051)


def run(tmp_path, changes=None, omit=(), targets=None, age='62'):
    manifest = json.loads((ROOT / 'skill.json').read_text())
    values = dict(BASE)
    values.update(changes or {})
    rows = ['marker,value,unit']
    for s in manifest['inputs']:
        k = s['key']
        if s['from'] != 'measurements' or k in omit:
            continue
        value = values[k]
        unit = s.get('unit', '')
        if isinstance(value, tuple):
            value, unit = value
        rows.append(f'{k},{value},{unit}')
    measurements = tmp_path / 'measurements.csv'
    measurements.write_text('\n'.join(rows) + '\n')
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'),
            '--measurements', str(measurements), '--out', str(tmp_path / 'out')]
    if age is not None:
        args += ['--age', age]
    if targets is not None:
        p = tmp_path / 'targets.csv'
        p.write_text(targets)
        args += ['--targets', str(p)]
    return subprocess.run(args, capture_output=True, text=True)


def test_manifest_matches_formula_inputs_and_units():
    m = json.loads((ROOT / 'skill.json').read_text())
    actual = {s['key']: s['unit'] for s in m['inputs'] if s['key'] != 'sex'}
    assert actual == presets.INPUT_UNITS
    assert m['validation']['status'] == 'draft'
    assert m['entry']['targets_flag'] == '--targets'


def test_normal_result_and_published_odds_ratio_end_to_end(tmp_path):
    assert run(tmp_path).returncode == 0
    out = tmp_path / 'out'
    payload = json.loads((out / 'result.json').read_text())
    first = payload['outputs']['lung_cancer_risk_6y_pct']['value'] / 100
    assert 0 < first < 1
    assert run(tmp_path, {'copd': 1}).returncode == 0
    second = json.loads((out / 'result.json').read_text())['outputs']['lung_cancer_risk_6y_pct']['value'] / 100
    assert (second / (1-second)) / (first / (1-first)) == pytest.approx(1.427, abs=0.00051)
    text = (out / 'report.md').read_text()
    assert text.index('论文卡片') < text.index('你的结果')
    assert '边界:' in text and presets.BOUNDARY in text
    assert '暂定' in text
    levers = json.loads((out / 'levers.json').read_text())
    assert {r['key'] for r in levers['sensitivity']} == set(BASE)


@pytest.mark.parametrize('changes,omit,age', [
    ({'bmi_kg_m2': (27, 'mg/dL')}, (), '62'),
    ({'bmi_kg_m2': 270}, (), '62'),
    ({'cigarettes_per_day_count': 0}, (), '62'),
    ({'current_smoker': 1}, (), '62'),
    ({'education_level': 2.5}, (), '62'),
    ({'race_code': 7}, (), '62'),
    ({'smoking_duration_years': 60}, (), '62'),
    ({}, ('copd',), '62'), ({}, (), None), ({}, (), 'nan'),
    ({}, (), 'abc'), ({}, (), '54'),
])
def test_bad_input_exits_three_and_clears_old_outputs(tmp_path, changes, omit, age):
    assert run(tmp_path).returncode == 0
    proc = run(tmp_path, changes, omit, age=age)
    assert proc.returncode == 3, proc.stderr
    out = tmp_path / 'out'
    assert json.loads((out / 'problems.json').read_text())['problems']
    assert not (out / 'result.json').exists()
    assert not (out / 'levers.json').exists()
    text = (out / 'report.md').read_text()
    assert '这次没有计算' in text and '论文卡片' in text


def test_targets_and_sensitivities(tmp_path):
    assert run(tmp_path, targets='marker,value,unit\nbmi_kg_m2,26,kg/m^2\n').returncode == 0
    obj = json.loads((tmp_path / 'out/levers.json').read_text())
    assert obj['targets']['values'] == {'bmi_kg_m2': 26}
    assert obj['targets']['risk_delta_pct'] == obj['levers'][0]['risk_delta_pct']
    # Table 2 reports a negative association with BMI, not a weight-gain recommendation.
    assert obj['targets']['risk_delta_pct'] > 0
    assert next(s for s in obj['sensitivity'] if s['key'] == 'bmi_kg_m2')['risk_pct_per_unit'] < 0


@pytest.mark.parametrize('csv', [
    'marker,value,unit\nbmi_kg_m2,27,mg/dL\n',
    'marker,value,unit\nrace_code,2,1\n',
    'marker,value,unit\nunknown,3,1\n',
    'marker,value,unit\ncurrent_smoker,1,1\n',
    'marker,value,unit\n',
])
def test_invalid_targets_are_not_ignored(tmp_path, csv):
    assert run(tmp_path, targets=csv).returncode == 3
    assert not (tmp_path / 'out/result.json').exists()


def test_unit_conversion_and_aliases():
    import skillkit
    manifest = json.loads((ROOT / 'skill.json').read_text())
    got = skillkit.collect_measurements([
        {'marker': '吸烟年数', 'value': '324', 'unit': 'mo'},
        {'marker': 'BMI', 'value': '27', 'unit': 'kg/m2'},
    ], manifest)
    assert got.values['smoking_duration_years'] == 27
    assert got.values['bmi_kg_m2'] == 27
