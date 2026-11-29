#!/usr/bin/env python3
"""Manifest-driven PLCOm2012 six-year lung-cancer risk, standard library only."""
from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (BINARY_KEYS, BOUNDARY, CATEGORIES, CENTERS, COEFFICIENTS, EDUCATION_LABELS, INTERCEPT,
                     INTENSITY_CENTER, INTENSITY_POWER, INTENSITY_SCALE,
                     RACE_COEFFICIENTS, RACE_LABELS, SCENARIO_NOTE, TARGET_KEYS)

TITLE = 'PLCOm2012 六年肺癌风险'


def logit(values):
    terms = [INTERCEPT, RACE_COEFFICIENTS[values['race_code']]]
    for key, coefficient in COEFFICIENTS.items():
        x = values[key]
        if key == 'cigarettes_per_day_count':
            x = (x / INTENSITY_SCALE) ** INTENSITY_POWER - INTENSITY_CENTER
        else:
            x -= CENTERS.get(key, 0)
        terms.append(coefficient * x)
    return math.fsum(terms)


def risk_pct(values):
    z = logit(values)
    # Stable logistic transform; percent is the only published personal output.
    if z >= 0:
        return 100 / (1 + math.exp(-z))
    e = math.exp(z)
    return 100 * e / (1 + e)


def problem(manifest, key, kind, message):
    label = next((s['label_zh'] for s in manifest['inputs'] if s['key'] == key), key)
    return skillkit.Problem(key, label, kind, message)


def consistency(values, manifest):
    problems = []
    for key, choices in CATEGORIES.items():
        if key in values and values[key] not in choices:
            problems.append(problem(manifest, key, 'category', f'{key} 必须是已定义的整数编码：{list(choices)}。'))
    if values.get('current_smoker') == 1 and values.get('quit_years', 0) != 0:
        problems.append(problem(manifest, 'quit_years', 'inconsistent', '当前仍吸烟者的距戒烟年数必须为0。'))
    if all(k in values for k in ('age', 'smoking_duration_years', 'quit_years')):
        if values['smoking_duration_years'] + values['quit_years'] > values['age']:
            problems.append(problem(manifest, 'smoking_duration_years', 'inconsistent', '累计吸烟年数与距戒烟年数之和超过年龄，请核对。'))
    return problems


def read_measurements(path, manifest, targets=False):
    used = copy.deepcopy(manifest)
    if targets:
        for spec in used['inputs']:
            spec['required'] = False
    try:
        got = skillkit.collect_file(path, used)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return {}, [problem(manifest, 'file', 'file', f'无法读取输入表：{exc}')]
    problems = list(got.problems)
    for name in got.unmatched:
        problems.append(problem(manifest, name, 'unknown', f'未识别输入项「{name}」，请核对表头或项目名称。'))
    if targets:
        if not got.values and not problems:
            problems.append(problem(manifest, 'targets', 'empty', '目标文件为空，请提供至少一项情景值或不传入--targets。'))
        for key in set(got.values) - TARGET_KEYS:
            problems.append(problem(manifest, key, 'target', '族群、教育和疾病史不作为目标；仅接受BMI和吸烟变量的假设情景。'))
    return got.values, problems


def levers(values, targets, manifest):
    current = risk_pct(values)
    p = current / 100
    sensitivities = []
    for spec in manifest['inputs']:
        key = spec['key']
        if key not in values:
            continue
        row = {'key': key, 'label_zh': spec['label_zh'], 'unit': spec['unit'],
               'value': values[key], 'target_allowed': key in TARGET_KEYS}
        if key in CATEGORIES:
            row['kind'] = 'discrete'
            row['alternatives'] = []
            for level in CATEGORIES[key]:
                if level == values[key]:
                    continue
                moved = dict(values, **{key: level})
                invalid = consistency(moved, manifest)
                row['alternatives'].append({
                    'to': level,
                    'risk_delta_pct': None if invalid else risk_pct(moved) - current,
                    'reason_zh': '；'.join(x.message_zh for x in invalid),
                })
        else:
            slope = COEFFICIENTS[key]
            if key == 'cigarettes_per_day_count':
                slope *= -INTENSITY_SCALE / values[key] ** 2
            row.update(kind='local_derivative', risk_pct_per_unit=100 * p * (1-p) * slope)
        sensitivities.append(row)
    result = {'schema': 'longevity-levers/1', 'model': 'plcom2012',
              'model_zh': 'PLCOm2012 六年肺癌风险',
              'current': {'risk_pct': current, 'age': values['age']},
              'sensitivity': sensitivities, 'levers': [], 'note_zh': SCENARIO_NOTE}
    for key, target in targets.items():
        moved = dict(values, **{key: target})
        invalid = consistency(moved, manifest)
        spec = skillkit.spec_by_key(manifest, key)
        result['levers'].append({
            'key': key, 'label_zh': spec['label_zh'], 'unit': spec['unit'],
            'from': values[key], 'to': target,
            'risk_pct': None if invalid else risk_pct(moved),
            'risk_delta_pct': None if invalid else risk_pct(moved) - current,
            'reason_zh': '；'.join(x.message_zh for x in invalid),
        })
    if targets:
        together = risk_pct(dict(values, **targets))
        result['targets'] = {'values': targets, 'risk_pct': together,
                             'risk_delta_pct': together - current}
    return result


def header():
    return [f'# {TITLE}', '', *paper_card_lines(), '']


def display_value(key, value, unit):
    if key == 'race_code':
        return RACE_LABELS[value] + '（本人自报）'
    if key == 'education_level':
        return EDUCATION_LABELS[value]
    if key == 'current_smoker':
        return '当前仍吸烟' if value else '既往吸烟，现已戒烟'
    if key in BINARY_KEYS:
        return '有' if value else '无'
    if key == 'cigarettes_per_day_count':
        return f'{value:g} 支/日（吸烟期间历史平均）'
    return f"{value:g} {'年' if unit == 'a' else unit}"


def write_failure(out, manifest, problems):
    path = skillkit.write_problems(out, problems, TITLE, BOUNDARY)
    body = path.read_text(encoding='utf-8').split('\n', 1)[1].lstrip()
    path.write_text('\n'.join(header()) + '\n' + body, encoding='utf-8')
    return skillkit.EXIT_INPUT_PROBLEM


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--age', help='年龄，年；限55–74岁')
    parser.add_argument('--sex', help='可选上下文，不进入模型')
    parser.add_argument('--targets', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'levers.json', 'problems.json', 'report.md'):
        (args.out / name).unlink(missing_ok=True)
    values, problems = read_measurements(args.measurements, manifest)
    try:
        age = None if args.age is None else skillkit.parse_number(args.age)
        problems += skillkit.check_scalar(manifest, 'age', age)
        if age is not None:
            values['age'] = age
    except (TypeError, ValueError):
        problems.append(problem(manifest, 'age', 'parse', '年龄必须是有限的数值，以年表示。'))
    problems += consistency(values, manifest)
    targets = {}
    if args.targets is not None:
        targets, target_problems = read_measurements(args.targets, manifest, targets=True)
        problems += target_problems
        problems += consistency(dict(values, **targets), manifest)
    if problems:
        return write_failure(args.out, manifest, problems)
    risk = risk_pct(values)
    changes = levers(values, targets, manifest)
    rows = header() + [
        '## 你的结果', '', f'六年肺癌发生风险（模型估计）：**{risk:.4f}%**。', '',
        '验证状态：暂定。已核对论文的模型系数和相对优势比，但没有可复现的个人绝对风险示例。',
        '该值表示从基准时点起六年内发生肺癌的模型概率，不能解释为已有肺癌概率。', '',
        '## 输入核对', '',
    ]
    for spec in manifest['inputs']:
        key = spec['key']
        if key in values:
            value = display_value(key, values[key], spec['unit'])
            rows.append(f"- {spec['label_zh']}：{value}")
    rows += ['', '## 情景计算', '', SCENARIO_NOTE]
    if targets:
        combined = changes['targets']
        rows += ['', f"指定情景全部替换后：{combined['risk_pct']:.4f}%；与当前相差{combined['risk_delta_pct']:+.4f}个百分点。", '',
                 '| 单项替换 | 情景值 | 风险差（百分点） |', '|---|---:|---:|']
        for item in changes['levers']:
            delta = item['risk_delta_pct']
            detail = f'{delta:+.4f}' if delta is not None else '不单独计算：' + item['reason_zh']
            shown = display_value(item['key'], item['to'], item['unit'])
            rows.append(f"| {item['label_zh']} | {shown} | {detail} |")
    else:
        rows += ['', '未指定目标情景；已另附当前各输入的模型敏感度。']
    rows += ['', f'边界: {BOUNDARY}', '']
    (args.out / 'report.md').write_text('\n'.join(rows), encoding='utf-8')
    skillkit.write_result(args.out, manifest, {'lung_cancer_risk_6y_pct': risk})
    (args.out / 'levers.json').write_text(json.dumps(changes, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
