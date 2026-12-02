#!/usr/bin/env python3
"""AHA PREVENT 10- and 30-year risk (simplified equations, Table S12); standard library only."""
import argparse
import json
import math
from pathlib import Path
import skillkit
from paper_card import lines as paper_card_lines
from presets import (COEFFICIENTS, ALLOWED, BINARY_KEYS, TARGET_KEYS, OUTCOMES, OUTCOME_ZH,
                     HORIZONS, BOUNDARY, EGFR_UNITS)

OUTPUT_KEYS = [f'risk_{y}y_{o}_pct' for y in HORIZONS for o in OUTCOMES]
EMPTY = dict({key: None for key in OUTPUT_KEYS}, model=None)


def terms(values, age):
    """Derived variables of the Table S12 intermediate table (cholesterol in mmol/L)."""
    a = (age - 55) / 10
    non_hdl = values['tc_mmol_l'] - values['hdl_mmol_l'] - 3.5
    hdl = (values['hdl_mmol_l'] - 1.3) / 0.3
    sbp, bmi, egfr = values['sbp_mmhg'], values['bmi_kg_m2'], values['egfr_ml_min_1_73m2']
    sbp_hi = (max(sbp, 110) - 130) / 20
    bmi_hi = (max(bmi, 30) - 30) / 5
    egfr_lo = (min(egfr, 60) - 60) / -15
    dm, smoke = values['diabetes'], values['smoker']
    bp_tx, statin = values['bp_treated'], values['statin']
    t = {
        'age': a, 'age_squared': a * a, 'non_hdl_c': non_hdl, 'hdl_c': hdl,
        'sbp_lt_110': (min(sbp, 110) - 110) / 20, 'sbp_gte_110': sbp_hi,
        'dm': dm, 'smoking': smoke,
        'bmi_lt_30': (min(bmi, 30) - 25) / 5, 'bmi_gte_30': bmi_hi,
        'egfr_lt_60': egfr_lo, 'egfr_gte_60': (max(egfr, 60) - 90) / -15,
        'bp_tx': bp_tx, 'statin': statin,
        'bp_tx_sbp_gte_110': bp_tx * sbp_hi, 'statin_non_hdl_c': statin * non_hdl,
        'age_non_hdl_c': a * non_hdl, 'age_hdl_c': a * hdl, 'age_sbp_gte_110': a * sbp_hi,
        'age_dm': a * dm, 'age_smoking': a * smoke, 'age_bmi_gte_30': a * bmi_hi,
        'age_egfr_lt_60': a * egfr_lo, 'constant': 1.0,
    }
    if values.get('uacr_mg_g') is not None:
        t['ln_uacr'] = math.log(values['uacr_mg_g'])
        t['missing_uacr'] = 0.0
    return t


def compute(values, age, sex):
    """Risks (fractions) for every horizon and outcome; UACR selects the UACR model."""
    model = 'uacr' if values.get('uacr_mg_g') is not None else 'base'
    t = terms(values, age)
    risks = {}
    for years in HORIZONS:
        for outcome in OUTCOMES:
            coefs = COEFFICIENTS[(model, years)][outcome][sex]
            log_odds = sum(beta * t[name] for name, beta in coefs.items())
            risks[(years, outcome)] = 1 / (1 + math.exp(-log_odds))
    return model, risks


def outputs(values, age, sex):
    model, risks = compute(values, age, sex)
    result = {f'risk_{y}y_{o}_pct': 100 * r for (y, o), r in risks.items()}
    result['model'] = model
    return result


def levers(values, age, sex, targets, manifest):
    risk = lambda v: 100 * compute(v, age, sex)[1][(10, 'total_cvd')]
    current = risk(values)
    result = {'schema': 'longevity-levers/1', 'model': 'prevent_' + compute(values, age, sex)[0],
              'model_zh': 'PREVENT 十年全部心血管病风险', 'current': {'risk_pct': current},
              'sensitivity': [], 'levers': [],
              'note_zh': '只改所填的一项或几项，年龄、性别、降压药、他汀、糖尿病和 eGFR 保持不变；这是模型里的数字变化，'
                         '不代表干预效果。BMI 只出现在心力衰竭方程里，改 BMI 不改变全部心血管病和动脉粥样硬化性心血管病的估计。'}
    for key in TARGET_KEYS:
        if key not in values or values[key] is None:
            continue
        spec = skillkit.spec_by_key(manifest, key)
        x = values[key]
        if key == 'smoker':
            per_unit = risk(dict(values, smoker=1)) - risk(dict(values, smoker=0))
            method = '当前吸烟 1 相对 0 的模型差'
        else:
            lo, hi = ALLOWED[key]
            h = max(abs(x), 1) * 1e-5
            left, right = max(lo, x - h), min(hi, x + h)
            per_unit = (risk(dict(values, **{key: right})) - risk(dict(values, **{key: left}))) / (right - left)
            method = '当前值附近每单位的有限差分'
        result['sensitivity'].append({'key': key, 'label_zh': spec['label_zh'], 'unit': spec['unit'],
                                      'value': x, 'per_unit': per_unit, 'method_zh': method})
    ten_year = lambda v: {o: 100 * r for (y, o), r in compute(v, age, sex)[1].items() if y == 10}
    now = ten_year(values)
    for key, target in targets.items():
        spec = skillkit.spec_by_key(manifest, key)
        moved = ten_year(dict(values, **{key: target}))
        result['levers'].append({'key': key, 'label_zh': spec['label_zh'], 'unit': spec['unit'],
                                 'from': values[key], 'to': target, 'risk_pct': moved['total_cvd'],
                                 'risk_delta_pct': moved['total_cvd'] - current,
                                 'risk_delta_pct_10y': {o: moved[o] - now[o] for o in OUTCOMES}})
    together = ten_year(dict(values, **targets))
    result['targets'] = {'values': targets, 'risk_pct': together['total_cvd'],
                         'risk_delta_pct': together['total_cvd'] - current,
                         'risk_delta_pct_10y': {o: together[o] - now[o] for o in OUTCOMES}}
    return result


def unit_shown(spec):
    if spec['key'] == 'egfr_ml_min_1_73m2':
        return 'mL/min/1.73m²'
    return '' if spec['unit'] == '1' else spec['unit']


def problem(key, message, kind='invalid'):
    return skillkit.Problem(key, key, kind, message)


def domain(values):
    """Allowable ranges of Table S12 that skillkit's inclusive range check cannot express."""
    found = []
    if values.get('bmi_kg_m2') is not None and values['bmi_kg_m2'] >= 40:
        found.append(problem('bmi_kg_m2', '论文允许的 BMI 范围是 18.5 到小于 40 kg/m²，40 及以上不计算。', 'range'))
    for key in BINARY_KEYS:
        if key in values and values[key] not in (0, 1):
            found.append(problem(key, f'{key} 只能填 1（是）或 0（否），不能填比例或其他数。'))
    if {'tc_mmol_l', 'hdl_mmol_l'} <= values.keys() and values['hdl_mmol_l'] >= values['tc_mmol_l']:
        found.append(problem('hdl_mmol_l', 'HDL 胆固醇必须小于总胆固醇，请核对数值和单位。'))
    return found


def read_rows(path, manifest):
    """Rows of the measurement file; an eGFR row written in mL/min/1.73m2 is read as unitless."""
    rows = skillkit.read_rows(Path(path)) if path else []
    if not rows:
        return rows
    fields = list(rows[0].keys())
    name_col = skillkit._column(fields, skillkit.NAME_COLUMNS)
    unit_col = skillkit._column(fields, skillkit.UNIT_COLUMNS)
    if name_col is None or unit_col is None:
        return rows
    spec = skillkit.spec_by_key(manifest, 'egfr_ml_min_1_73m2')
    egfr_names = {skillkit.fold_name(n) for n in [spec['key'], spec['label_zh'], *spec.get('aliases', [])]}
    for row in rows:
        named = any(v in egfr_names for v in skillkit.name_variants(row.get(name_col) or ''))
        if named and skillkit.normalize_unit(row.get(unit_col)) in EGFR_UNITS:
            row[unit_col] = ''
    return rows


def collect(path, manifest, optional=False):
    try:
        data = skillkit.collect_measurements(read_rows(path, manifest), manifest)
    except (OSError, ValueError, KeyError) as exc:
        return {}, [problem('file', f'无法读取测量表：{exc}')]
    problems = [p for p in data.problems if not (optional and p.kind == 'missing')]
    problems += [problem(name, f'未识别指标：{name}；请使用技能声明的指标名。') for name in data.unmatched]
    if optional:
        if not data.values and not problems:
            problems.append(problem('targets', '目标表没有可用指标。'))
        for key in data.values:
            if key not in TARGET_KEYS:
                problems.append(problem(key, f'{key} 不能作为目标；可填收缩压、总胆固醇、HDL 胆固醇、吸烟、BMI 或 UACR。'))
    return data.values, problems


def write_failure(out, manifest, problems):
    skillkit.write_problems(out, problems, 'PREVENT 输入待补全', BOUNDARY.removeprefix('边界：'))
    body = (out / 'report.md').read_text(encoding='utf-8')
    (out / 'report.md').write_text('\n'.join(paper_card_lines()) + '\n\n' + body, encoding='utf-8')
    skillkit.write_result(out, manifest, EMPTY)
    return skillkit.EXIT_INPUT_PROBLEM


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('measurements', 'age', 'sex', 'prior-cvd', 'targets'):
        parser.add_argument('--' + name)
    parser.add_argument('--out', type=Path, default=Path('out'))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('levers.json', 'problems.json', 'result.json', 'report.md'):
        (args.out / name).unlink(missing_ok=True)
    values, problems = collect(args.measurements, manifest)
    try:
        age = float(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, 'age', age)
    except ValueError:
        age = None
        problems.append(problem('age', '年龄必须是数值。'))
    if args.sex not in ('male', 'female'):
        problems.append(problem('sex', '请提供模型性别：male 或 female。', 'missing' if args.sex is None else 'invalid'))
    if args.prior_cvd not in ('yes', 'no'):
        problems.append(problem('prior_cvd', '请说明是否已有心血管病：yes 或 no。',
                                'missing' if args.prior_cvd is None else 'invalid'))
    elif args.prior_cvd == 'yes':
        problems.append(problem('prior_cvd', 'PREVENT 只用于没有已知心血管病的人，已有心血管病时不计算。', 'ineligible'))
    problems += domain(values)
    targets = {}
    if args.targets:
        targets, target_problems = collect(args.targets, manifest, optional=True)
        problems += target_problems + domain(targets)
        if 'uacr_mg_g' in targets and values.get('uacr_mg_g') is None:
            problems.append(problem('uacr_mg_g', '测量表里没有 UACR 时不能填 UACR 目标。'))
        for key, value in targets.items():
            problems += domain(dict(values, **{key: value}))
        if targets:
            problems += domain(dict(values, **targets))
    if problems:
        return write_failure(args.out, manifest, problems)

    result = outputs(values, age, args.sex)
    skillkit.write_result(args.out, manifest, result)
    lever = levers(values, age, args.sex, targets, manifest)
    (args.out / 'levers.json').write_text(json.dumps(lever, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    model_zh = '基础方程加尿白蛋白/肌酐比（UACR）' if result['model'] == 'uacr' else '基础方程'
    lines = paper_card_lines() + ['', '## 你的结果', '',
             f'使用 PREVENT {model_zh}；年龄 {age:g} 岁，模型性别：' + ('男性' if args.sex == 'male' else '女性') + '。',
             '', '| 结局 | 十年风险（模型估计） | 三十年风险（模型估计） |', '|---|---:|---:|']
    for outcome in OUTCOMES:
        lines.append(f"| {OUTCOME_ZH[outcome]} | {result[f'risk_10y_{outcome}_pct']:.1f}% | "
                     f"{result[f'risk_30y_{outcome}_pct']:.1f}% |")
    lines += ['', '全部心血管病包括动脉粥样硬化性心血管病和心力衰竭；同一个人可能发生不止一种，所以全部心血管病风险小于两者之和。']
    if age > 59:
        lines += ['', '60 岁及以上时三十年风险要延伸到 90 岁以后；论文的局限性部分写到，以年龄为时间尺度建模可能高估三十年风险。']
    lines += ['', '| 输入 | 数值 | 单位 |', '|---|---:|---|']
    for key, value in values.items():
        spec = skillkit.spec_by_key(manifest, key)
        lines.append(f"| {spec['label_zh']} | {value:g} | {unit_shown(spec)} |")
    lines += ['', '吸烟、糖尿病、降压药和他汀：1 表示是，0 表示否。']
    if targets:
        lines += ['', '## 如果达到所填目标（十年风险的模型差）', '',
                  f"全部目标同时达到时，十年全部心血管病风险为 {lever['targets']['risk_pct']:.1f}%，与当前相差 "
                  f"{lever['targets']['risk_delta_pct']:+.2f} 个百分点。",
                  '', '| 目标 | 目标值 | 全部心血管病（百分点） | 动脉粥样硬化性心血管病（百分点） | 心力衰竭（百分点） |',
                  '|---|---:|---:|---:|---:|']
        rows = [(item['label_zh'], f"{item['to']:g} {unit_shown(skillkit.spec_by_key(manifest, item['key']))}".strip(),
                 item['risk_delta_pct_10y']) for item in lever['levers']]
        rows.append(('全部目标同时达到', '', lever['targets']['risk_delta_pct_10y']))
        for label, shown, delta in rows:
            lines.append(f"| {label} | {shown} | {delta['total_cvd']:+.2f} | {delta['ascvd']:+.2f} | {delta['heart_failure']:+.2f} |")
    lines += ['', lever['note_zh'], '', BOUNDARY, '']
    (args.out / 'report.md').write_text('\n'.join(lines), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
