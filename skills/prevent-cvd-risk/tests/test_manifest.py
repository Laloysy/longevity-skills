"""Expected values are printed in the PREVENT supplement, Tables S12A, S12B, S12F and S12G."""
import json
import subprocess
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

MG = 0.02586  # mg/dl -> mmol/L, footnote of every Table S12 sheet
# Table S12 example person: 50 years, TC 200, HDL 45 mg/dl, SBP 160, diabetes,
# not smoking, BMI 35, eGFR 90, on antihypertensives, no statin (UACR 40 mg/g in S12B/G).
EXAMPLE = dict(tc_mmol_l=200 * MG, hdl_mmol_l=45 * MG, sbp_mmhg=160, diabetes=1, smoker=0,
               bmi_kg_m2=35, egfr_ml_min_1_73m2=90, bp_treated=1, statin=0)
OUTCOMES = ('total_cvd', 'ascvd', 'heart_failure')

# Risk row, Women | Men for Total CVD, ASCVD, Heart Failure, as displayed (0.00%).
PRINTED_PCT = {
    ('S12A', 10, None): [14.68, 16.32, 9.20, 10.19, 8.06, 10.59],
    ('S12F', 30, None): [52.99, 51.44, 35.43, 34.86, 38.96, 42.36],
    ('S12B', 10, 40): [15.99, 17.18, 9.94, 10.97, 8.93, 10.99],
    ('S12G', 30, 40): [54.16, 51.38, 36.32, 35.49, 40.66, 42.00],
}
# The same Risk cells as stored in the spreadsheet (full precision).
PRINTED_CELLS = {
    'S12A': [0.14683939095644824, 0.16317056158151638, 0.09195089753632872, 0.10194362642179755,
             0.08056096777914257, 0.10591096013400046],
    'S12F': [0.5298503870635785, 0.5143976549039669, 0.3542551988690411, 0.3485940384298915,
             0.3896022671106631, 0.4235967893564546],
    'S12B': [0.15992298123481016, 0.17178743324234846, 0.09944272308807872, 0.10970272324914827,
             0.0893240911620721, 0.10989590417895433],
    'S12G': [0.5415637333921166, 0.5138461205079015, 0.3632235284812031, 0.354910334268534,
             0.4065973332722868, 0.41999880344855883],
}


def test_printed_s12_examples():
    from personal_report import outputs
    for (table, years, uacr), printed in PRINTED_PCT.items():
        values = dict(EXAMPLE) if uacr is None else dict(EXAMPLE, uacr_mg_g=uacr)
        got = []
        for outcome in OUTCOMES:
            for sex in ('female', 'male'):
                got.append(outputs(values, 50, sex)[f'risk_{years}y_{outcome}_pct'])
        # Displayed with two decimals: half a unit of the last digit.
        assert got == pytest.approx(printed, abs=0.005), table
        assert [g / 100 for g in got] == pytest.approx(PRINTED_CELLS[table], abs=1e-9), table
        assert outputs(values, 50, 'female')['model'] == ('base' if uacr is None else 'uacr')


def test_printed_s12a_log_odds():
    # Table S12A "log-Odds" row: Total CVD, ASCVD, Heart Failure, Women | Men.
    from personal_report import terms
    from presets import COEFFICIENTS
    printed = [-1.7596084060883332, -1.6348242286533332, -2.2900437426049995, -2.175812864785,
               -2.4347494750000003, -2.1332066250000006]
    t = terms(EXAMPLE, 50)
    got = [sum(b * t[k] for k, b in COEFFICIENTS[('base', 10)][o][s].items())
           for o in OUTCOMES for s in ('female', 'male')]
    assert got == pytest.approx(printed, abs=1e-9)


def write(tmp_path, name, body):
    path = tmp_path / name
    path.write_text('marker,value,unit\n' + body, encoding='utf-8')
    return path


GOOD = ('TC,200,mg/dL\nHDL-C,45,mg/dL\nSBP,160,mmHg\nBMI,35,kg/m2\neGFR,90,mL/min/1.73m²\n'
        'smoker,0,1\ndiabetes,1,1\nbp_treated,1,1\nstatin,0,1\n')


def run(tmp_path, rows=GOOD, flags=None, targets=None):
    args = ['--measurements', str(write(tmp_path, 'm.csv', rows)), '--age', '50', '--sex', 'female',
            '--prior-cvd', 'no']
    if flags:
        args += flags
    if targets is not None:
        args += ['--targets', str(write(tmp_path, 't.csv', targets))]
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'), *args,
                           '--out', str(tmp_path / 'out')], capture_output=True, text=True)
    return proc, tmp_path / 'out'


def test_cli_result_report_and_targets(tmp_path):
    proc, out = run(tmp_path, targets='SBP,130,mmHg\nTC,170,mg/dL\n')
    assert proc.returncode == 0, proc.stderr
    data = json.loads((out / 'result.json').read_text())['outputs']
    assert data['risk_10y_total_cvd_pct']['value'] == pytest.approx(14.68, abs=0.005)
    assert data['risk_30y_heart_failure_pct']['value'] == pytest.approx(38.96, abs=0.005)
    assert data['model']['value'] == 'base'
    levers = json.loads((out / 'levers.json').read_text())
    assert levers['current']['risk_pct'] == pytest.approx(14.68, abs=0.005)
    assert len(levers['levers']) == 2 and levers['targets']['risk_pct'] < levers['current']['risk_pct']
    report = (out / 'report.md').read_text()
    assert report.index('10.1161/circulationaha.123.067626') < report.index('你的结果')
    assert '边界' in report and '不代表干预效果' in report


def test_cli_uacr_model(tmp_path):
    proc, out = run(tmp_path, GOOD + 'UACR,40,mg/g\n')
    assert proc.returncode == 0, proc.stderr
    data = json.loads((out / 'result.json').read_text())['outputs']
    assert data['model']['value'] == 'uacr'
    assert data['risk_10y_total_cvd_pct']['value'] == pytest.approx(15.99, abs=0.005)
    # 40 mg/g = 40/8.84 mg/mmol (declared conversion).
    proc, out = run(tmp_path, GOOD + f'UACR,{40 / 8.84},mg/mmol\n')
    assert proc.returncode == 0, proc.stderr
    data = json.loads((out / 'result.json').read_text())['outputs']
    assert data['risk_30y_total_cvd_pct']['value'] == pytest.approx(54.16, abs=0.005)


def test_egfr_unit_spellings(tmp_path):
    for unit in ('mL/min/1.73m2', 'ml/min/1.73 m²', ''):
        proc, out = run(tmp_path, GOOD.replace('eGFR,90,mL/min/1.73m²', f'eGFR,90,{unit}'))
        assert proc.returncode == 0, (unit, proc.stderr)


def test_mmol_input_matches_mg_dl(tmp_path):
    rows = GOOD.replace('TC,200,mg/dL', f'TC,{200 * MG},mmol/L').replace('HDL-C,45,mg/dL', f'HDL-C,{45 * MG},mmol/L')
    proc, out = run(tmp_path, rows)
    assert proc.returncode == 0, proc.stderr
    data = json.loads((out / 'result.json').read_text())['outputs']
    assert data['risk_10y_ascvd_pct']['value'] == pytest.approx(9.20, abs=0.005)


@pytest.mark.parametrize('rows,flags,targets', [
    (GOOD.replace('SBP,160,mmHg', 'SBP,160,mg/dL'), None, None),          # wrong unit
    (GOOD.replace('TC,200,mg/dL', 'TC,200,'), None, None),                 # unit missing where required
    (GOOD.replace('SBP,160,mmHg', 'SBP,210,mmHg'), None, None),            # outside 90-200
    (GOOD.replace('BMI,35,kg/m2', 'BMI,40,kg/m2'), None, None),            # BMI must be < 40
    (GOOD.replace('eGFR,90,mL/min/1.73m²', 'eGFR,10,mL/min/1.73m²'), None, None),
    (GOOD.replace('eGFR,90,mL/min/1.73m²', 'eGFR,1.5,mL/s'), None, None),              # unknown eGFR unit
    (GOOD.replace('TC,200,mg/dL', 'TC,340,mg/dL'), None, None),            # outside 130-320
    (GOOD.replace('HDL-C,45,mg/dL', 'HDL-C,15,mg/dL'), None, None),        # outside 20-100
    (GOOD.replace('smoker,0,1', 'smoker,0.5,1'), None, None),
    (GOOD.replace('statin,0,1\n', ''), None, None),                        # missing required input
    (GOOD + 'UACR,40,\n', None, None),                                     # UACR unit required
    ('SBP,160,mmHg\n', None, None),
    (GOOD, ['--age', '29'], None), (GOOD, ['--age', '80'], None), (GOOD, ['--age', 'abc'], None),
    (GOOD, ['--sex', 'other'], None), (GOOD, ['--prior-cvd', 'yes'], None), (GOOD, ['--prior-cvd', 'maybe'], None),
    (GOOD, None, 'statin,1,1\n'),                                          # treatment is not a target
    (GOOD, None, 'UACR,20,mg/g\n'),                                        # no UACR measured
    (GOOD, None, 'HDL-C,250,mg/dL\n'),
    (GOOD, None, 'unknown,1,1\n'),
])
def test_input_problems(tmp_path, rows, flags, targets):
    proc, out = run(tmp_path, rows, flags, targets)
    assert proc.returncode == 3, proc.stderr
    assert json.loads((out / 'problems.json').read_text())['problems']
    outputs = json.loads((out / 'result.json').read_text())['outputs']
    assert all(item['value'] is None for item in outputs.values())
    assert not (out / 'levers.json').exists()
    report = (out / 'report.md').read_text()
    assert '边界' in report and '你的结果' not in report


def test_stale_outputs_removed(tmp_path):
    proc, out = run(tmp_path)
    assert proc.returncode == 0
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'), '--out', str(out)],
                          capture_output=True)
    assert proc.returncode == 3
    assert not (out / 'levers.json').exists()


def test_units_and_manifest():
    from presets import ALLOWED, INPUT_UNITS, COEFFICIENTS, SOURCE_ROWS
    manifest = json.loads((ROOT / 'skill.json').read_text())
    specs = {spec['key']: spec for spec in manifest['inputs']}
    for key, unit in INPUT_UNITS.items():
        assert specs[key]['unit'] == unit
    for key, bounds in ALLOWED.items():
        assert specs[key]['range'] == list(bounds)
    for key in ('tc_mmol_l', 'hdl_mmol_l'):
        assert specs[key]['accept']['mg/dL'] == MG
    from personal_report import OUTPUT_KEYS
    assert {o['key'] for o in manifest['outputs']} == set(OUTPUT_KEYS) | {'model'}
    for model_years, (sheet, rows) in SOURCE_ROWS.items():
        for outcome in OUTCOMES:
            for sex in ('female', 'male'):
                assert list(COEFFICIENTS[model_years][outcome][sex]) == list(rows), sheet


def test_printed_appendix4_table_s25():
    # Supplemental Appendix 4, Table S25: 10-year total CVD, 50-year-old woman (same inputs
    # as Table S12A). Printed: Sum -1.75961; Risk = 0.146839 = 14.7%.
    from personal_report import outputs, terms
    from presets import COEFFICIENTS
    t = terms(EXAMPLE, 50)
    log_odds = sum(b * t[k] for k, b in COEFFICIENTS[('base', 10)]['total_cvd']['female'].items())
    assert log_odds == pytest.approx(-1.75961, abs=5e-6)
    risk = outputs(EXAMPLE, 50, 'female')['risk_10y_total_cvd_pct']
    assert risk / 100 == pytest.approx(0.146839, abs=5e-7)
    assert round(risk, 1) == 14.7
