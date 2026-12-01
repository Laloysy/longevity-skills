#!/usr/bin/env python3
"""Offline four-variable KFRE, with explicit applicability and calibration."""
import argparse
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BETA, CENTER, SCALE, SURVIVAL, CALIBRATION, EGFR_UPPER_EXCLUSIVE

TITLE = '四变量肾衰竭风险报告'
BOUNDARY = ('这是慢性肾病人群风险方程的估计，不是诊断、个人结局保证或治疗建议；'
            '未计入死亡的竞争风险，不能据此开始、停用或调整药物，也不能据此决定透析或移植。')
SCENARIO_NOTE = ('情景结果只表示把指定化验值代入同一模型后的变化，不是改变该指标的治疗收益；'
                 '模型未证明因果关系。年龄和性别固定，地区校准固定。')


def linear_predictor(v):
    x = {'age': v['age']/SCALE['age'], 'male': v['male'],
         'egfr': v['egfr_ml_min_1_73m2']/SCALE['egfr'], 'log_acr': math.log(v['acr_mg_g'])}
    return sum(BETA[k]*(x[k]-CENTER[k]) for k in BETA)


def risks(v, region):
    relative_hazard = math.exp(linear_predictor(v))
    return {f'kidney_failure_{y}y_pct': -100*math.expm1(math.log(s)*relative_hazard)
            for y, s in SURVIVAL[region].items()}


def levers(v, targets, region):
    current = risks(v, region)
    h = {y: -math.log(s)*math.exp(linear_predictor(v)) for y, s in SURVIVAL[region].items()}
    derivatives = {'age': BETA['age']/SCALE['age'],
                   'egfr_ml_min_1_73m2': BETA['egfr']/SCALE['egfr'],
                   'acr_mg_g': BETA['log_acr']/v['acr_mg_g']}
    units = {'age':'a', 'egfr_ml_min_1_73m2':'mL/min/1.73m2', 'acr_mg_g':'mg/g'}
    sensitivity = [{'key':key, 'value':v[key], 'unit':units[key],
                    'modifiable':key != 'age',
                    'percentage_points_per_unit':{f'kidney_failure_{y}y_pct':100*math.exp(-a)*a*d for y,a in h.items()}}
                   for key,d in derivatives.items()]
    male = risks(dict(v, male=1),region)
    female = risks(dict(v, male=0),region)
    sensitivity.append({'key':'sex','value':'male' if v['male'] else 'female', 'modifiable':False,
                        'contrast':'male_minus_female',
                        'percentage_points_difference':{k:male[k]-female[k] for k in current}})
    result = {'schema':'longevity-levers/1','model':'kfre-four-variable','model_zh':'四变量肾衰竭风险方程',
              'calibration':CALIBRATION[region], 'current':current,'sensitivity':sensitivity,'levers':[], 'note_zh':SCENARIO_NOTE}
    for key, target in targets.items():
        moved = risks(dict(v, **{key:target}),region)
        result['levers'].append({'key':key, 'unit':units[key], 'from':v[key], 'to':target,
                                 'outputs':moved, 'delta_percentage_points':{k:moved[k]-current[k] for k in current}})
    if targets:
        moved = risks(dict(v, **targets),region)
        result['targets'] = {'values':targets, 'outputs':moved,
                             'delta_percentage_points':{k:moved[k]-current[k] for k in current}}
    return result


def problem(key, label, kind, message):
    return skillkit.Problem(key,label,kind,message)


def collect(path, manifest, targets=False):
    try:
        found = skillkit.collect_file(path, manifest)
    except (OSError, ValueError, UnicodeError) as exc:
        return {}, [problem('targets' if targets else 'measurements','输入文件','file',f'无法读取输入表：{exc}')]
    issues = [p for p in found.problems if not (targets and p.kind == 'missing')]
    if targets:
        for name in found.unmatched:
            issues.append(problem('targets','目标值','unsupported',f'不支持目标项「{name}」；只接受 eGFR 和尿白蛋白/肌酐比。'))
        if not found.values and not issues:
            issues.append(problem('targets','目标值','missing','目标表没有可用的 eGFR 或尿白蛋白/肌酐比。'))
    g = found.values.get('egfr_ml_min_1_73m2')
    if g is not None and g >= EGFR_UPPER_EXCLUSIVE:
        issues.append(problem('egfr_ml_min_1_73m2','估算肾小球滤过率','population','本方程仅适用于 eGFR 小于60 mL/min/1.73m2；目标情景也不能外推。'))
    return found.values, issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    for flag in ('measurements','targets','out'):
        parser.add_argument('--'+flag,type=Path,default=Path('out') if flag=='out' else None)
    for flag in ('age','sex','region','ckd-confirmed','kidney-replacement','egfr-method'):
        parser.add_argument('--'+flag)
    args = parser.parse_args(argv)
    out = args.out
    out.mkdir(parents=True,exist_ok=True)
    for filename in ('result.json','problems.json','levers.json','report.md'):
        (out/filename).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, issues = collect(args.measurements, manifest)
    age = None
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
    except ValueError:
        issues.append(problem('age','年龄','parse','年龄必须是有限数值，单位为岁。'))
    issues += skillkit.check_scalar(manifest,'age',age)
    allowed = {'sex':('male','female'), 'region':tuple(SURVIVAL), 'ckd_confirmed':('yes',),
               'kidney_replacement':('no',), 'egfr_method':('ckd-epi-2009',)}
    notes = {'sex':'请提供方程性别编码 male 或 female。',
             'region':'请明确指定 north-america 或 non-north-america；不能从语言或种族推断地区。',
             'ckd_confirmed':'需确认已有慢性肾病（--ckd-confirmed yes）；单次低 eGFR 不足以确认。',
             'kidney_replacement':'仅用于尚未透析、未肾移植者（--kidney-replacement no）。',
             'egfr_method':'请核实化验的 eGFR 方法；本实现仅接受 --egfr-method ckd-epi-2009，不混用其他版本。'}
    for key, choices in allowed.items():
        if getattr(args,key) not in choices:
            issues.append(problem(key, skillkit.spec_by_key(manifest,key)['label_zh'],
                                  'missing' if getattr(args,key) is None else 'population',notes[key]))
    wanted = {}
    if args.targets is not None:
        wanted, target_issues = collect(args.targets,manifest,targets=True)
        issues.extend(target_issues)
    if issues:
        path = skillkit.write_problems(out,issues,TITLE,BOUNDARY)
        text = path.read_text(encoding='utf-8')
        header, rest = text.split('\n',1)
        path.write_text(header+'\n\n'+'\n'.join(paper_card_lines())+'\n'+rest,encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    values.update(age=age,male=int(args.sex=='male'))
    results = risks(values,args.region)
    skillkit.write_result(out,manifest,dict(results,calibration=CALIBRATION[args.region]))
    scenario = levers(values,wanted,args.region)
    (out/'levers.json').write_text(json.dumps(scenario,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    report = [f'# {TITLE}',''] + paper_card_lines() + [
        '', '## 你的结果', '', f'使用版本：{CALIBRATION[args.region]}。',
        f'输入：{age:g}岁，方程性别编码 {args.sex}；eGFR {values["egfr_ml_min_1_73m2"]:g} mL/min/1.73m2；尿白蛋白/肌酐比 {values["acr_mg_g"]:g} mg/g。', '',
        f'2 年肾衰竭风险（模型估计）：**{results["kidney_failure_2y_pct"]:.2f}%**。',
        f'5 年肾衰竭风险（模型估计）：**{results["kidney_failure_5y_pct"]:.2f}%**。', '',
        '这里的结局指接受透析或肾移植的肾衰竭，不是任意程度的肾功能下降。风险会受到当地治疗可及性及人群差异影响。',
        '这是论文模型的暂定实现，尚未对照论文印出的个人风险示例完成复现；低风险不排除其他肾脏或心血管问题。', '',
        '## 目标值情景', '', SCENARIO_NOTE]
    if wanted:
        for row in scenario['levers']:
            label = skillkit.spec_by_key(manifest,row['key'])['label_zh']
            report += [f'- 仅将{label}由 {row["from"]:g} 改为 {row["to"]:g} {row["unit"]}：2 年 {row["outputs"]["kidney_failure_2y_pct"]:.2f}%，5 年 {row["outputs"]["kidney_failure_5y_pct"]:.2f}%。']
        t = scenario['targets']['outputs']
        report += ['',f'全部目标同时代入：2 年 {t["kidney_failure_2y_pct"]:.2f}%，5 年 {t["kidney_failure_5y_pct"]:.2f}%。']
    else:
        report += ['', '未提供目标值；本报告不替你设定化验目标。']
    report += ['', f'边界: {BOUNDARY}']
    (out/'report.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
