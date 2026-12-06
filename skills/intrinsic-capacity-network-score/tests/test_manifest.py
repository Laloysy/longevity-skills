"""S1 scale endpoints and S2 constants, not a published individual worked case.

The paper supplies no six-input personal IC example; validation remains draft.
Numeric scoring expectations below are the printed S1 bounds (0 and 100).
Software consistency checks are not represented as external validation.
"""
import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from personal_report import calculate
from presets import ITEMS, INPUT_UNITS, WEIGHTS


def test_s1_printed_scale_endpoints():
    # S1: Locomotion | SPPB | ... | 0–12 | Higher = better | 0–100
    # Cognition 0–6; psychological 0–14; vitality 0–14; vision 0–4;
    # hearing 0–3. Impairment scales are inverted and rescaled to 0–100.
    best = dict(sppb_score=12, cps_score=0, mds_drs_score=0,
                mna_sf_score=14, vision_score=0, hearing_score=0)
    worst = dict(sppb_score=0, cps_score=6, mds_drs_score=14,
                 mna_sf_score=0, vision_score=4, hearing_score=3)
    for values, expected in ((best, 100), (worst, 0)):
        result = calculate(values)
        for domain in ('locomotion', 'cognition', 'psychological', 'vitality',
                       'vision', 'hearing', 'sensory'):
            assert result[domain + '_score'] == pytest.approx(expected)
        assert result['ic_unweighted_score'] == pytest.approx(expected)


def test_s2_printed_weights_are_not_reconstructed():
    # Supplementary Table S2, Normalized weight column, verbatim values.
    assert WEIGHTS == dict(vitality=0.261, cognition=0.212, psychological=0.206,
                           locomotion=0.155, vision=0.086, hearing=0.079)


def test_manifest_units_and_ranges():
    manifest = json.loads((ROOT / 'skill.json').read_text())
    assert {s['key']: s['unit'] for s in manifest['inputs']} == INPUT_UNITS
    specs = {s['key']: s for s in manifest['inputs']}
    for key, item in ITEMS.items():
        assert specs[key]['range'] == [0, item['maximum']]
    assert manifest['validation']['status'] == 'draft'


def write_csv(path, rows):
    with path.open('w') as f:
        writer = csv.writer(f)
        writer.writerow(['marker', 'value', 'unit'])
        writer.writerows(rows)


def run_cli(tmp_path, updates=None, omit=(), targets=None, extra=()):
    values = dict(sppb_score=12, cps_score=0, mds_drs_score=0,
                  mna_sf_score=14, vision_score=0, hearing_score=0)
    values.update(updates or {})
    source = tmp_path / 'measurements.csv'
    write_csv(source, [(k, *(v if isinstance(v, tuple) else (v, '1')))
                       for k, v in values.items() if k not in omit])
    out = tmp_path / 'out'
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'),
            '--measurements', str(source), '--out', str(out), *extra]
    if targets is not None:
        target_file = tmp_path / 'targets.csv'
        write_csv(target_file, targets)
        args += ['--targets', str(target_file)]
    return subprocess.run(args, capture_output=True, text=True), out


def test_normal_result_and_report(tmp_path):
    proc, out = run_cli(tmp_path)
    assert proc.returncode == 0, proc.stderr
    outputs = json.loads((out / 'result.json').read_text())['outputs']
    assert outputs['ic_unweighted_score']['value'] == 100  # S1 upper bound
    # Arithmetic invariant, not an invented published validation example.
    assert outputs['ic_weighted_rounded_score']['value'] == pytest.approx(
        sum(WEIGHTS[d] * outputs[d + '_score']['value'] for d in WEIGHTS))
    report = (out / 'report.md').read_text()
    assert report.index('论文卡片') < report.index('你的结果')
    assert '边界:' in report and '不能计算个人死亡概率' in report
    assert '0.999' in report and '仍在验证' in report
    assert (out / 'levers.json').exists()


@pytest.mark.parametrize('updates,omit,targets,extra', [
    ({'sppb_score': (12, 'm/s')}, (), None, ()),
    ({'cps_score': 7}, (), None, ()),
    ({'vision_score': 0.5}, (), None, ()),
    ({'mna_sf_score': 'nan'}, (), None, ()),
    ({}, ('hearing_score',), None, ()),
    ({}, (), [('SPPB', 13, '1')], ()),
    ({}, (), [('SPPB', 12, 'kg')], ()),
    ({}, (), [('unknown', 0, '1')], ()),
    ({}, (), [('CPS', 0.5, '1')], ()),
    ({}, (), [], ()),
    ({}, (), None, ('--age', 'nan')),
    ({}, (), None, ('--sex', 'unknown')),
])
def test_invalid_input_exit3_and_clear_stale(tmp_path, updates, omit, targets, extra):
    assert run_cli(tmp_path)[0].returncode == 0
    proc, out = run_cli(tmp_path, updates, omit, targets, extra)
    assert proc.returncode == 3, proc.stderr
    assert (out / 'problems.json').exists()
    assert not (out / 'result.json').exists()
    assert not (out / 'levers.json').exists()
    report = (out / 'report.md').read_text()
    assert '这次没有计算' in report and '论文卡片' in report and '边界:' in report
    assert '你的结果' not in report


def test_targets_use_same_scores_and_all_domains(tmp_path):
    # S1 printed endpoints; all targets reach best capacity. No fabricated case.
    worst = dict(sppb_score=0, cps_score=6, mds_drs_score=14,
                 mna_sf_score=0, vision_score=4, hearing_score=3)
    targets = [('SPPB', 12, '1'), ('CPS', 0, '1'), ('MDS-DRS', 0, '1'),
               ('MNA-SF', 14, '1'), ('Vision item d1', 0, '1'), ('Hearing item c1', 0, '1')]
    proc, out = run_cli(tmp_path, worst, targets=targets, extra=('--age', '85', '--sex', '女'))
    assert proc.returncode == 0, proc.stderr
    levers = json.loads((out / 'levers.json').read_text())
    assert levers['current']['ic_unweighted_score'] == 0
    assert levers['targets']['outputs']['ic_unweighted_score'] == 100
    assert levers['targets']['delta']['ic_unweighted_score'] == 100
    assert {s['key'] for s in levers['sensitivity']} == set(ITEMS)
    # Linear score additivity is a software invariant, not paper validation.
    for output in ('ic_unweighted_score', 'ic_weighted_rounded_score'):
        assert sum(x['delta'][output] for x in levers['levers']) == pytest.approx(
            levers['targets']['delta'][output])


def test_partial_target_preserves_untargeted_inputs(tmp_path):
    proc, out = run_cli(tmp_path, targets=[('SPPB', 0, '1')])
    assert proc.returncode == 0, proc.stderr
    levers = json.loads((out / 'levers.json').read_text())
    assert levers['targets']['outputs']['locomotion_score'] == 0
    assert levers['targets']['outputs']['sensory_score'] == 100
    assert len(levers['levers']) == 1


def test_missing_measurements_exit3(tmp_path):
    out = tmp_path / 'out'
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'),
                           '--out', str(out)], capture_output=True, text=True)
    assert proc.returncode == 3, proc.stderr
    assert (out / 'problems.json').exists()
