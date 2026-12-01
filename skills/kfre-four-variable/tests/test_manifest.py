"""Printed HR checks are not a validation of individual absolute risk.

JAMA 2016 Table 2, original 4-variable model: age per 10 y 0.80;
men 1.28; eGFR per 5 mL/min/1.73 m² 0.57; ACR per log increase 1.57.
No printed patient input/output example was found; validation stays draft.
Other tests use synthetic inputs and algebraic/behavioral checks, not invented
paper reference outputs.
"""
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import personal_report as pr
import presets
import skillkit

MANIFEST = json.loads((ROOT / 'skill.json').read_text())


def test_printed_table2_hazard_ratios():
    # Printed rounded HRs, ±0.005 corresponds to two decimal places.
    for term, printed in [('age', 0.80), ('male', 1.28), ('egfr', 0.57), ('log_acr', 1.57)]:
        assert math.exp(presets.BETA[term]) == pytest.approx(printed, abs=0.005)


def run(tmp_path, rows=None, extra=(), omit=()):
    if rows is None:
        rows = [('eGFR', '35', 'mL/min/1.73m2'), ('UACR', '100', 'mg/g')]
    m = tmp_path / 'labs.csv'
    m.write_text('marker,value,unit\n' + ''.join(','.join(r) + '\n' for r in rows))
    args = {'--age': '70', '--sex': 'male', '--region': 'non-north-america',
            '--ckd-confirmed': 'yes', '--kidney-replacement': 'no',
            '--egfr-method': 'ckd-epi-2009'}
    cmd = [sys.executable, str(ROOT / 'scripts/personal_report.py'), '--measurements', str(m), '--out', str(tmp_path / 'out')]
    for k, v in args.items():
        if k not in omit:
            cmd.extend([k, v])
    return subprocess.run(cmd + list(extra), capture_output=True, text=True)


def test_manifest_units_and_printed_constants():
    specs = {s['key']: s for s in MANIFEST['inputs']}
    assert {k: specs[k]['unit'] for k in presets.UNITS} == presets.UNITS
    assert specs['acr_mg_g']['accept']['mg/mmol'] == 8.84
    assert presets.CENTER == {'age': 7.036, 'male': 0.5642, 'egfr': 7.222, 'log_acr': 5.137}
    assert presets.SURVIVAL == {'north-america': {2: 0.9750, 5: 0.9240}, 'non-north-america': {2: 0.9832, 5: 0.9365}}
    assert MANIFEST['validation']['status'] == 'draft'


def test_result_and_unit_equivalence(tmp_path):
    assert run(tmp_path).returncode == 0
    result = json.loads((tmp_path / 'out/result.json').read_text())['outputs']
    # Independent transcription of the printed expression; no claim of a printed example.
    lp = -0.2201*(70/10-7.036)+0.2467*(1-0.5642)-0.5567*(35/5-7.222)+0.4510*(math.log(100)-5.137)
    for y, s in [(2, 0.9832), (5, 0.9365)]:
        assert result[f'kidney_failure_{y}y_pct']['value'] == pytest.approx(100*(1-s**math.exp(lp)))
    report = (tmp_path / 'out/report.md').read_text()
    assert report.index('论文卡片') < report.index('你的结果')
    assert '边界:' in report and pr.BOUNDARY in report
    assert run(tmp_path, [('eGFR','35','mL/min/1.73m2'), ('尿白蛋白/肌酐比',str(100/8.84),'mg/mmol')]).returncode == 0
    assert json.loads((tmp_path / 'out/result.json').read_text())['outputs'] == result


@pytest.mark.parametrize('rows', [
    [('eGFR','35','mL/min/1.73m2'),('UACR','100','mg/L')],
    [('eGFR','80','mL/min/1.73m2'),('UACR','100','mg/g')],
    [('eGFR','35','mL/min/1.73m2')],
    [('eGFR','35','mL/min/1.73m2'),('UACR','0','mg/g')],
    [('eGFR','35','mL/min/1.73m2'),('UACR','nan','mg/g')],
    [('eGFR','35','mL/min/1.73m2'),('UACR','100','')],
])
def test_invalid_measurements_exit3_and_clear_stale(tmp_path, rows):
    assert run(tmp_path).returncode == 0
    assert run(tmp_path, rows).returncode == 3
    out = tmp_path / 'out'
    assert json.loads((out/'problems.json').read_text())['problems']
    assert not (out/'result.json').exists() and not (out/'levers.json').exists()
    report = (out/'report.md').read_text()
    assert '这次没有计算' in report and '你的结果' not in report and '论文卡片' in report


@pytest.mark.parametrize('extra,omit', [
    (['--age','bad'],()), (['--age','17'],()), (['--sex','unknown'],()),
    (['--region','unknown'],()), ([],('--region',)), ([],('--age',)),
    (['--ckd-confirmed','no'],()), (['--kidney-replacement','yes'],()),
    (['--egfr-method','ckd-epi-2021'],()), ([],('--sex',)),
])
def test_invalid_profile_exit3(tmp_path, extra, omit):
    assert run(tmp_path, extra=extra, omit=omit).returncode == 3


def test_target_scenarios_and_sensitivity(tmp_path):
    t = tmp_path/'targets.csv'
    t.write_text('marker,value,unit\nUACR,50,mg/g\neGFR,40,mL/min/1.73m2\n')
    assert run(tmp_path, extra=['--targets',str(t)]).returncode == 0
    v = json.loads((tmp_path/'out/levers.json').read_text())
    assert len(v['levers']) == 2 and len(v['sensitivity']) == 4
    assert all(v['targets']['outputs'][k] < v['current'][k] for k in v['current'])
    for row in v['sensitivity']:
        if row['key'] in ('age','egfr_ml_min_1_73m2'):
            assert all(x < 0 for x in row['percentage_points_per_unit'].values())
    t.write_text('marker,value,unit\nUACR,50,mg/L\n')
    assert run(tmp_path, extra=['--targets',str(t)]).returncode == 3
    t.write_text('marker,value,unit\nage,50,a\n')
    assert run(tmp_path, extra=['--targets',str(t)]).returncode == 3


def test_region_and_horizon_ordering():
    values = {'age':70, 'male':1, 'egfr_ml_min_1_73m2':35, 'acr_mg_g':100}
    na = pr.risks(values,'north-america')
    other = pr.risks(values,'non-north-america')
    assert 0 < other['kidney_failure_2y_pct'] < other['kidney_failure_5y_pct'] < 100
    assert all(other[k] < na[k] for k in na)
