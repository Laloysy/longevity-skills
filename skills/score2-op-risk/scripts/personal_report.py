#!/usr/bin/env python3
"""SCORE2-OP 2021 ten-year primary endpoint; offline standard-library calculator."""
import argparse
import copy
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (BOUNDARY, CENTER, COEFFICIENTS,
                     MEASUREMENT_UNITS, REGION_LABELS, RESCALING, TITLE, VALIDATION_NOTE)


def compute(values, age, sex, smoker, diabetes, region):
    c = COEFFICIENTS[sex]
    a = age - CENTER['age']
    lp = c['age'] * a
    for key, value in {**values, 'smoker': smoker, 'diabetes': diabetes}.items():
        if key not in (*MEASUREMENT_UNITS, 'smoker', 'diabetes'):
            continue
        x = value - CENTER.get(key, 0)
        lp += (c[key] + c['age_' + key] * a) * x
    # Algebraically identical to the printed complementary-log-log transform;
    # using the log cumulative hazard avoids log(1-risk) precision loss.
    log_hazard = math.log(-math.log(c['survival'])) + lp - c['mean_lp']
    scale1, scale2 = RESCALING[region][sex]
    return {'risk_10y_pct': -100 * math.expm1(-math.exp(scale1 + scale2 * log_hazard)),
            'unrecalibrated_risk_10y_pct': -100 * math.expm1(-math.exp(log_hazard)),
            'linear_predictor': lp, 'region': region, 'validation_status': 'reproduced'}


def levers(values, age, sex, smoker, diabetes, region, targets, manifest):
    def evaluate(v):
        return compute(v, age, sex, smoker, diabetes, region)
    current = evaluate(values)
    result = {'schema': 'longevity-levers/1', 'model': 'score2-op-risk', 'model_zh': TITLE,
              'current': current, 'sensitivity': [], 'levers': [], 'validation_status': 'reproduced',
              'note_zh': '风险变化以百分点表示；只替换用户给出的血压和血脂，其他信息保持不变。'
                         '这些关联方程变化不是干预的因果获益，不设置目标值。' + VALIDATION_NOTE}
    c = COEFFICIENTS[sex]
    scale1, scale2 = RESCALING[region][sex]
    log_hazard = math.log(-math.log(c['survival'])) + current['linear_predictor'] - c['mean_lp']
    hazard = math.exp(scale1 + scale2 * log_hazard)
    for key in MEASUREMENT_UNITS:
        spec = skillkit.spec_by_key(manifest, key)
        slope = 100 * math.exp(-hazard) * hazard * scale2 * (c[key] + c['age_' + key] * (age-CENTER['age']))
        result['sensitivity'].append({'key': key, 'label_zh': spec['label_zh'], 'unit': spec['unit'],
                                      'value': values[key], 'per_unit': slope})
    for key, target in targets.items():
        moved = evaluate({**values, key: target})
        spec = skillkit.spec_by_key(manifest, key)
        result['levers'].append({'key': key, 'label_zh': spec['label_zh'], 'unit': spec['unit'],
                                 'from': values[key], 'to': target, 'risk_pct': moved['risk_10y_pct'],
                                 'risk_delta_pct': moved['risk_10y_pct'] - current['risk_10y_pct']})
    if targets:
        together = evaluate({**values, **targets})
        result['targets'] = {'values': targets, **together,
                             'risk_delta_pct': together['risk_10y_pct'] - current['risk_10y_pct']}
    return result


def issue(key, kind, message):
    return skillkit.Problem(key, key, kind, message)


def collect(path, manifest):
    try:
        return skillkit.collect_file(path, manifest)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return skillkit.Collected(problems=[issue('file', 'parse', f'无法读取表格：{exc}')])


def parse_bool(value):
    text = str(value).strip().lower()
    if text in ('yes', 'true', '1', '是', '有'):
        return True
    if text in ('no', 'false', '0', '否', '无'):
        return False
    return None


def check_lipids(values):
    if all(k in values for k in ('tc_mmol_l', 'hdl_mmol_l')) and values['hdl_mmol_l'] >= values['tc_mmol_l']:
        return [issue('hdl_mmol_l', 'range', 'HDL 胆固醇必须低于总胆固醇；请核对指标和单位。')]
    return []


def write_report(args):
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    for name in ('report.md', 'result.json', 'levers.json', 'problems.json'):
        (out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    collected = collect(args.measurements, manifest)
    problems = list(collected.problems)
    problems += check_lipids(collected.values)
    try:
        age = float(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, 'age', age)
    except (ValueError, TypeError):
        age = None
        problems.append(issue('age', 'parse', '年龄需填写有限数值，单位为岁。'))
    sex = {'male': 'male', 'm': 'male', '男': 'male', 'female': 'female', 'f': 'female', '女': 'female'}.get(str(args.sex).lower())
    if sex is None:
        problems.append(issue('sex', 'missing' if args.sex is None else 'parse', '请填写论文分层性别：male/男 或 female/女。'))
    flags = {}
    for key in ('smoker', 'diabetes', 'prior_cvd'):
        raw = getattr(args, key)
        flags[key] = parse_bool(raw)
        if flags[key] is None:
            label = skillkit.spec_by_key(manifest, key)['label_zh']
            problems.append(issue(key, 'missing' if raw is None else 'parse', f'请明确{label}：yes/是 或 no/否；未知不能填写否。'))
    if flags['prior_cvd'] is True:
        problems.append(issue('prior_cvd', 'population', '既往冠心病、卒中或外周动脉病不符合本模型首次事件范围。'))
    region = args.region
    if region not in RESCALING:
        problems.append(issue('region', 'missing' if region is None else 'parse',
                              '需明确原论文地区分组 low、moderate、high 或 very_high；不能按族裔或中文界面推定地区。'))
    targets = {}
    if args.targets is not None:
        target_manifest = copy.deepcopy(manifest)
        target_manifest['inputs'] = [s for s in target_manifest['inputs'] if s['key'] in MEASUREMENT_UNITS]
        for s in target_manifest['inputs']:
            s['required'] = False
        target_data = collect(args.targets, target_manifest)
        problems += target_data.problems
        targets = target_data.values
        for key in target_data.unmatched:
            problems.append(issue(key, 'target', f'不接受目标项「{key}」；仅接受收缩压、总胆固醇和 HDL 胆固醇。'))
        if not targets and not target_data.problems:
            problems.append(issue('targets', 'missing', '目标表没有可用的测量值。'))
        # Each single-input scenario and the combined scenario must be coherent.
        for key, target in targets.items():
            problems += check_lipids({**collected.values, key: target})
        problems += check_lipids({**collected.values, **targets})
    if problems:
        path = skillkit.write_problems(out, problems, TITLE, BOUNDARY)
        rows = path.read_text().splitlines()
        path.write_text('\n'.join([rows[0], '', *paper_card_lines(), '', *rows[1:]])+'\n', encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    values = collected.values
    result = compute(values, age, sex, flags['smoker'], flags['diabetes'], region)
    skillkit.write_result(out, manifest, result)
    changes = levers(values, age, sex, flags['smoker'], flags['diabetes'], region, targets, manifest)
    (out/'levers.json').write_text(json.dumps(changes, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    lines = [f'# {TITLE}', '', *paper_card_lines(), '', '## 个人结果', '', VALIDATION_NOTE, '',
             f"十年首次心血管事件风险（{REGION_LABELS[region]}）：**{result['risk_10y_pct']:.1f}%**。",
             '结局包括非致死性心肌梗死、非致死性卒中或心血管死亡；此处不包含非致死性心衰住院。',
             f"校准前的 CONOR 模型值为 {result['unrecalibrated_risk_10y_pct']:.1f}%，仅供核对计算过程。",
             '', f"输入：{age:g} 岁，{'男' if sex == 'male' else '女'}，"
             f"{'当前吸烟' if flags['smoker'] else '当前不吸烟'}，{'有' if flags['diabetes'] else '无'}糖尿病史。"]
    for key, unit in MEASUREMENT_UNITS.items():
        lines.append(f"- {skillkit.spec_by_key(manifest, key)['label_zh']}：{values[key]:g} {unit}")
    lines += ['', '方法人群：模型在挪威 CONOR 队列约 28,500 名 65 岁及以上、无动脉粥样硬化性心血管病者中推导，'
              '按欧洲及周边四个地理风险地区重新校准，并在 ARIC、CPRD、HYVET、MESA、PROSPER、SPRINT '
              '约 34 万名欧美人群中外部验证；未在中国人群中验证或校准。',
              '本工具限定 70–89 岁、既往无冠心病/卒中/外周动脉病者；89 岁是本实现的保守上限。',
              '风险地区是原论文的地理校准组，不是这个人的风险等级。糖尿病按既有诊断填写，不由化验值推断。',
              '方程使用当前血压和血脂；近期刚改变治疗时，应由医生评估这些测量能否代表稳定状态。',
              '本报告不计算五年风险、个人置信区间、寿命、药物获益或治疗阈值。']
    if targets:
        lines += ['', '## 目标值情景', '',
                  f"同时替换所填目标值：模型风险 {changes['targets']['risk_10y_pct']:.1f}%，"
                  f"变化 {changes['targets']['risk_delta_pct']:+.2f} 个百分点。", changes['note_zh']]
        for item in changes['levers']:
            lines.append(f"- 仅替换{item['label_zh']} {item['from']:g} → {item['to']:g} {item['unit']}："
                         f"变化 {item['risk_delta_pct']:+.2f} 个百分点。")
    lines += ['', '边界：'+BOUNDARY]
    (out/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return 0


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--targets', type=Path)
    for name in ('age', 'sex', 'smoker', 'diabetes', 'prior-cvd', 'region'):
        parser.add_argument('--'+name)
    parser.add_argument('--out', type=Path, default=Path('out'))
    return write_report(parser.parse_args())


if __name__ == '__main__':
    raise SystemExit(main())
