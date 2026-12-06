"""Chinese personal report for the released, uncalibrated DeepHHF model."""
import argparse
import json
from pathlib import Path
import zipfile

import numpy as np
import skillkit
from paper_card import lines as paper_card_lines
from inference import predict
from presets import (TITLE, BOUNDARY, FS, MIN_SAMPLES, MAX_ABS_MV,
                     MODERATE_THRESHOLD, HIGH_THRESHOLD, risk_group)


def problem(key, kind, text):
    return skillkit.Problem(key, key, kind, text)


def read_signal(path, manifest):
    if path is None or not path.is_file():
        return None, [problem('ecg_mv','missing','缺少可读取的原始单导联 ECG 文件（.npy 或含 signal 数组的 .npz）。')]
    try:
        if path.suffix.lower() == '.npy':
            signal = np.load(path, mmap_mode='r', allow_pickle=False)
        elif path.suffix.lower() == '.npz':
            with np.load(path, allow_pickle=False) as archive:
                signal = archive['signal']
        else:
            raise ValueError('只接受 .npy 或 .npz；PDF 和设备专有二进制格式需要先由设备软件导出。')
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile) as error:
        return None, [problem('ecg_mv','parse',f'ECG 文件读取失败：{error}')]
    if signal.ndim != 2 or signal.shape[1] != 1:
        return None, [problem('ecg_mv','shape','ECG 数组必须为 (采样点数, 1)，不能自动选择多导联中的一条。')]
    if signal.dtype.kind not in 'fi':
        return None, [problem('ecg_mv','parse','ECG 数组必须是实数电压，不能含字符串、对象或复数。')]
    if signal.shape[0] < MIN_SAMPLES:
        return None, [problem('ecg_mv','range','记录不足 20 小时，低于论文纳入标准；请提供完整 Holter 原始信号。')]
    if not np.isfinite(signal).all():
        return None, [problem('ecg_mv','parse','ECG 含 NaN 或无穷大，不能用零替换缺失测量。')]
    limits = skillkit.spec_by_key(manifest, 'ecg_mv')['range']
    if float(signal.min()) < limits[0] or float(signal.max()) > limits[1]:
        return None, [problem('ecg_mv','range',f'ECG 电压超出研究设备 ±{MAX_ABS_MV} mV 范围，请核实单位和设备导出方式。')]
    if not np.any(signal):
        return None, [problem('ecg_mv','signal','ECG 全为零，没有可分析的心电信号。')]
    return signal, []


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--ecg', type=Path)
    parser.add_argument('--ecg-unit')
    parser.add_argument('--lead')
    parser.add_argument('--device')
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--age')
    parser.add_argument('--out', type=Path, default=Path('out'))
    args = parser.parse_args(argv)
    out = args.out; out.mkdir(parents=True, exist_ok=True)
    for name in ['result.json','problems.json','run.json']:
        (out/name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    empty = {x['key']:None for x in manifest['outputs']}
    skillkit.write_result(out, manifest, empty)
    try:
        collected = skillkit.collect_file(args.measurements, manifest)
        problems = collected.problems
    except (OSError, UnicodeError, ValueError) as error:
        collected = skillkit.Collected()
        problems = [problem('measurements','parse',f'测量表读取失败：{error}')]
    if args.age is not None:
        try:
            age = skillkit.parse_number(args.age)
            problems = [p for p in problems if p.key != 'age' or p.kind != 'missing']
            problems += skillkit.check_scalar(manifest, 'age', age)
            collected.values['age'] = age
        except ValueError:
            problems.append(problem('age','parse','--age 必须是以岁为单位的实足年龄。'))
    if collected.values.get('sample_interval_s',1/FS) != 1/FS:
        problems.append(problem('sample_interval_s','sampling','只支持 128 Hz（采样间隔 0.0078125 s），不自动重采样。'))
    if collected.values.get('prior_hf',0) != 0:
        problems.append(problem('prior_hf','population','论文排除了记录前已有心衰者；必须确认既往心衰为 0。'))
    for key, actual, expected, label in [
        ('ecg_unit',args.ecg_unit,'mV','电压单位（仅 mV）'),
        ('lead',args.lead,'modified-ii','研究导联配置（modified-ii）'),
        ('device',args.device,'lifecard-cf','采集设备（lifecard-cf）')]:
        if actual != expected:
            kind = 'missing' if actual is None else ('unit' if key=='ecg_unit' else 'population')
            problems.append(problem(key,kind,f'请核实{label}；本次填写：{actual or "缺失"}。'))
    signal, signal_problems = read_signal(args.ecg, manifest)
    problems += signal_problems
    if problems:
        skillkit.write_problems(out,problems,TITLE,BOUNDARY)
        text = (out/'report.md').read_text()
        text = text.replace('\n\n', '\n\n'+'\n'.join(paper_card_lines())+'\n\n', 1)
        (out/'report.md').write_text(text)
        return skillkit.EXIT_INPUT_PROBLEM
    try:
        score, provenance = predict(signal)
    except (OSError, RuntimeError, ValueError) as error:
        # Infrastructure failures are not measurement errors. Keep null outputs.
        (out/'report.md').write_text('\n'.join([f'# {TITLE}','',*paper_card_lines(),
            '',f'本次未计算：公开模型加载或运行失败（{error}）。','',f'边界: {BOUNDARY}'])+'\n')
        return 2
    if not np.isfinite(score) or not 0 <= score <= 1:
        raise RuntimeError('模型输出不是有效分数。')
    group = risk_group(score)
    hours = signal.shape[0]/FS/3600
    labels = {'LOW':'低','MODERATE':'中','HIGH':'高'}
    outputs = {'deephhf_score':score,'risk_group':group,'recording_hours':hours}
    skillkit.write_result(out,manifest,outputs)
    (out/'run.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n')
    lines = [f'# {TITLE}','',*paper_card_lines(),'',
        f'本次模型分数：{score:.6f}；研究风险分层：{labels[group]}。',
        '该分数不是个人五年心衰发生概率，不能把它乘以 100 当作风险百分比。',
        '本次采用固定抽窗以便重跑；更换抽窗位置可能改变分数，接近阈值时分层也可能改变。',
        f'原始记录时长：{hours:.2f} 小时；按研究流程截取或在末尾补零至 24 小时。',
        f'分层规则：分数 ≤ {MODERATE_THRESHOLD} 为低，超过此值且 ≤ {HIGH_THRESHOLD} 为中，超过 {HIGH_THRESHOLD} 为高。',
        '当前为暂定版：尚未复现论文印出的个人数值例题；公开示例的分类核对不能替代临床验证。',
        '本次只分析 ECG，未生成注意力解释图；体检指标、年龄和既往病史不改变模型分数，年龄和既往心衰仅用于核对适用范围。',
        '',f'边界: {BOUNDARY}']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
