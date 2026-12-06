"""Offline lookup of printed Table 2; no continuous survival model."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import AGE_BANDS, BOUNDARY, SPEED_BANDS, SPEED_CUTS, TABLE_2, TITLE, WALK_DISTANCE_M


def lookup(age, sex, speed):
    a = bisect_right((75, 85), age)
    b = bisect_right(SPEED_CUTS, speed)
    column = a + (3 if sex == 'female' else 0)
    result = {'gait_speed_m_s': speed, 'age_band': AGE_BANDS[a], 'gait_speed_band': SPEED_BANDS[b]}
    for h, offset in [(5, 0), (10, 6)]:
        cell = TABLE_2[b][column + offset] or (None, None, None)
        result.update({f'survival_{h}y{suffix}_pct': value
                       for suffix, value in zip(('', '_ci_low', '_ci_high'), cell)})
    return result


def problem(key, message, kind='unsupported'):
    return skillkit.Problem(key, key, kind, message)


def collect(path, manifest):
    try:
        data = skillkit.collect_file(path, manifest)
    except (OSError, ValueError, UnicodeError) as exc:
        return {}, [problem('measurements', f'无法读取测量文件：{exc}', 'file')]
    errors = list(data.problems)
    if data.unmatched:
        errors.append(problem('measurements', '无法识别的项目：' + '、'.join(data.unmatched), 'unknown'))
    return data.values, errors


def delta(current, other):
    return {k: other[k] - current[k] if other[k] is not None and current[k] is not None else None
            for k in ('survival_5y_pct', 'survival_10y_pct')}


def levers(age, sex, values, targets, manifest):
    current = lookup(age, sex, WALK_DISTANCE_M / values['walk_4m_time_s'])
    data = {'schema': 'longevity-levers/1', 'model': manifest['name'], 'model_zh': TITLE,
            'current': current, 'sensitivity': [], 'levers': [],
            'note_zh': '离散查表没有连续导数。目标仅作同年龄、同性别的组间比较；差值为百分点，不代表加快走路后的生存获益。NE不作相减，不对非单调值平滑。'}
    for spec in manifest['inputs']:
        key = spec['key']
        data['sensitivity'].append({'key': key, 'label_zh': spec['label_zh'], 'unit': spec.get('unit'),
                                    'value': age if key == 'age' else sex if key == 'sex' else values[key],
                                    'method': 'not_estimable',
                                    'reason_zh': '分组查表不提供连续敏感度；年龄和性别固定。'})
    if targets:
        time = targets['walk_4m_time_s']
        other = lookup(age, sex, WALK_DISTANCE_M / time)
        difference = delta(current, other)
        data['targets'] = {'values': targets, 'outputs': other, 'delta_percentage_points': difference}
        data['levers'].append({'key': 'walk_4m_time_s', 'from': values['walk_4m_time_s'], 'to': time,
                               'unit': 's', 'outputs': other, 'delta_percentage_points': difference})
    return data


def result_lines(result):
    rows = ['| 随访时长 | 匹配组生存率 | 95%置信区间 |', '|---|---:|---:|']
    for h in (5, 10):
        estimate = result[f'survival_{h}y_pct']
        if estimate is None:
            rows.append(f'| {h}年 | 无法估计（NE） | 无法估计 |')
        else:
            lo, hi = result[f'survival_{h}y_ci_low_pct'], result[f'survival_{h}y_ci_high_pct']
            rows.append(f'| {h}年 | {estimate}% | {lo}%–{hi}% |')
    return rows


def render(age, sex, values, result, scenario):
    lines = [f'# {TITLE}', '', *paper_card_lines(), '', '## 你的查表结果', '',
             f'年龄：{age:g}岁（{result["age_band"]}组）；论文性别分组：{"男性" if sex == "male" else "女性"}。',
             f'4米常速步行用时：{values["walk_4m_time_s"]:g}秒；步速：{result["gait_speed_m_s"]:.6g} m/s（{result["gait_speed_band"]} m/s组）。',
             '', *result_lines(result), '',
             '结果是原表已四舍五入的组生存率：各队列Kaplan–Meier估计经随机效应、逆方差加权合并。置信区间不是你的个人预测区间。',
             '表值来自9个美国及意大利（InCHIANTI）社区老年人队列的合并分析（基线1986–2002年，共34485人，均≥65岁）；仅适用于社区居住、65岁及以上老年人的历史分组参考；未针对中国或当前年代重新校准。85岁及以上合为一组。',
             'NE表示该组样本太少、无法估计，不是生存率为零。某些较快组的表值较低，原样保留，不解读为走慢更好。',
             '仅使用站立起步的4米平常步行计时，不适用于快走、跑步、其他距离或手环全天平均速度。']
    if 'targets' in scenario:
        other = scenario['targets']['outputs']
        lines += ['', '## 你指定的步行情景', '',
                  f'目标用时：{scenario["targets"]["values"]["walk_4m_time_s"]:g}秒；对应步速组：{other["gait_speed_band"]} m/s。',
                  '', *result_lines(other), '', '这是目标所在分组的历史表值，不能理解为改变步速后的个人获益。']
        for h in (5, 10):
            d = scenario['targets']['delta_percentage_points'][f'survival_{h}y_pct']
            lines.append(f'- {h}年组生存率差：' + ('无法计算（涉及NE）。' if d is None else f'{d:+g}个百分点。'))
    return '\n'.join([*lines, '', f'边界: {BOUNDARY}', ''])


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--targets', type=Path)
    parser.add_argument('--age')
    parser.add_argument('--sex')
    parser.add_argument('--out', type=Path, default=Path('out'))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('report.md', 'result.json', 'problems.json', 'levers.json'):
        (args.out / name).unlink(missing_ok=True)
    values, errors = collect(args.measurements, manifest)
    age = None
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
        errors += skillkit.check_scalar(manifest, 'age', age)
    except ValueError:
        errors.append(problem('age', '年龄须为有限数字，单位为岁。', 'parse'))
    if args.sex not in ('male', 'female'):
        errors.append(problem('sex', '请提供论文性别分组male或female；未知不能推断。', 'missing' if args.sex is None else 'parse'))
    targets = {}
    if args.targets is not None:
        targets, target_errors = collect(args.targets, manifest)
        for p in target_errors:
            p.message_zh = '目标文件：' + p.message_zh
        errors += target_errors
    if errors:
        report = skillkit.write_problems(args.out, errors, TITLE, BOUNDARY)
        body = report.read_text().split('\n', 1)[1]
        report.write_text('\n'.join([f'# {TITLE}', '', *paper_card_lines(), '', body]), encoding='utf-8')
        skillkit.write_result(args.out, manifest, {s['key']: None for s in manifest['outputs']})
        return skillkit.EXIT_INPUT_PROBLEM
    result = lookup(age, args.sex, WALK_DISTANCE_M / values['walk_4m_time_s'])
    scenario = levers(age, args.sex, values, targets, manifest)
    skillkit.write_result(args.out, manifest, result)
    (args.out / 'report.md').write_text(render(age, args.sex, values, result, scenario), encoding='utf-8')
    (args.out / 'levers.json').write_text(json.dumps(scenario, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
