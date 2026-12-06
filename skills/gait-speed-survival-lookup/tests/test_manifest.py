"""Expectations transcribed from Studenski et al., JAMA 2011, Table 2.

These tests were written before the lookup implementation. No fitted constants.
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def run(tmp_path, text='item,value,unit\nwalk_4m_time_s,5,s\n', age='75', sex='male', target=None):
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'), '--out', str(tmp_path / 'out')]
    if text is not None:
        path = tmp_path / 'measurements.csv'
        path.write_text(text)
        args += ['--measurements', str(path)]
    for flag, value in [('--age', age), ('--sex', sex)]:
        if value is not None:
            args += [flag, str(value)]
    if target is not None:
        path = tmp_path / 'targets.csv'
        path.write_text(target)
        args += ['--targets', str(path)]
    return subprocess.run(args, capture_output=True, text=True), tmp_path / 'out'


def outputs(out):
    return {k: v['value'] for k, v in json.loads((out / 'result.json').read_text())['outputs'].items()}


def test_table_2_printed_example(tmp_path):
    # Table 2: ≥0.8 to <1.0, Men, Age 75–84:
    # 5-Year Survival (95% CI), %: 75 (69–79)
    # 10-Year Survival (95% CI), %: 43 (36–50)
    from personal_report import lookup
    got = lookup(75, 'male', 0.8)
    expected = {'survival_5y_pct': 75, 'survival_5y_ci_low_pct': 69,
                'survival_5y_ci_high_pct': 79, 'survival_10y_pct': 43,
                'survival_10y_ci_low_pct': 36, 'survival_10y_ci_high_pct': 50}
    for key, value in expected.items():
        assert got[key] == value
    p, out = run(tmp_path)
    assert p.returncode == 0, p.stderr
    assert outputs(out)['gait_speed_m_s'] == 0.8
    for key, value in expected.items():
        assert outputs(out)[key] == value
    report = (out / 'report.md').read_text()
    assert report.index('论文卡片') < report.index('你的查表结果')
    assert '边界:' in report and '不能据此开始或停止任何药物' in report


@pytest.mark.parametrize('sex,age,speed,five,ten', [
    ('male', 65, 0.2, (68, 47, 82), (56, 23, 80)),
    ('female', 65, 0.4, (88, 85, 90), (67, 61, 72)),
    ('female', 75, 0.6, (82, 78, 86), (52, 46, 57)),
    ('female', 85, 0.8, (73, 59, 83), (39, 22, 56)),
    ('male', 85, 1.0, (68, 57, 77), (50, 6, 84)),
    ('male', 85, 1.2, (62, 46, 74), (None, None, None)),
    ('female', 85, 1.4, (None, None, None), (None, None, None)),
])
def test_printed_cells_and_ne(sex, age, speed, five, ten):
    from personal_report import lookup
    got = lookup(age, sex, speed)
    for horizon, expected in [(5, five), (10, ten)]:
        assert tuple(got[f'survival_{horizon}y{suffix}_pct'] for suffix in ['', '_ci_low', '_ci_high']) == expected


def test_edges():
    from personal_report import lookup
    assert lookup(74.999, 'male', 0.799999)['survival_5y_pct'] == 79
    assert lookup(75, 'male', 0.8)['survival_5y_pct'] == 75
    assert lookup(84.999, 'male', 1.399999)['survival_5y_pct'] == 85
    assert lookup(85, 'male', 1.4)['survival_5y_pct'] == 91


def test_manifest_specs():
    import presets
    m = json.loads((ROOT / 'skill.json').read_text())
    for key, (unit, bounds) in presets.INPUT_SPECS.items():
        spec = next(s for s in m['inputs'] if s['key'] == key)
        assert (spec['unit'], spec['range']) == (unit, list(bounds))
    assert m['inputs'][0]['accept'] == {'min': 60}


def test_alias_conversion_and_targets(tmp_path):
    p, out = run(tmp_path, '项目,结果,单位\n4米常速步行时间,0.1,min\n',
                 target='item,value,unit\nwalk_4m_time_s,5,s\n')
    assert p.returncode == 0, p.stderr
    assert outputs(out)['survival_5y_pct'] == 65
    scenario = json.loads((out / 'levers.json').read_text())
    assert scenario['targets']['outputs']['survival_5y_pct'] == 75
    assert scenario['targets']['outputs']['survival_10y_pct'] == 43
    assert scenario['levers'][0]['to'] == 5


@pytest.mark.parametrize('text,age,sex,target', [
    (None, '75', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,5,mg/dL\n', '75', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,500,s\n', '75', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,0,s\n', '75', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,nan,s\n', '75', 'male', None),
    ('item,value,unit\n4米常速步行时间,5,\n', '75', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', None, 'male', None),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', '64', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', 'nan', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', '75', None, None),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', '75', 'unknown', None),
    ('item,value,unit\nwalk_4m_time_s,5,s\nwalk_4m_time_s,6,s\n', '75', 'male', None),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', '75', 'male', 'item,value,unit\nage,65,a\n'),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', '75', 'male', 'item,value,unit\nwalk_4m_time_s,0,s\n'),
    ('item,value,unit\nwalk_4m_time_s,5,s\n', '75', 'male', 'item,value,unit\n'),
])
def test_invalid_input(tmp_path, text, age, sex, target):
    p, out = run(tmp_path, text, age, sex, target)
    assert p.returncode == 3, p.stderr
    assert json.loads((out / 'problems.json').read_text())['problems']
    assert all(v is None for v in outputs(out).values())
    assert not (out / 'levers.json').exists()
    assert '论文卡片' in (out / 'report.md').read_text()


def test_stale_outputs_and_ne_targets(tmp_path):
    assert run(tmp_path)[0].returncode == 0
    assert run(tmp_path, age='64')[0].returncode == 3
    p, out = run(tmp_path, age='85', sex='female', target='item,value,unit\nwalk_4m_time_s,2,s\n')
    assert p.returncode == 0, p.stderr
    assert not (out / 'problems.json').exists()
    scenario = json.loads((out / 'levers.json').read_text())
    assert scenario['targets']['outputs']['survival_5y_pct'] is None
    assert scenario['targets']['delta_percentage_points']['survival_5y_pct'] is None
