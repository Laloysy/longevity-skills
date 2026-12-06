#!/usr/bin/env python3
"""Calculate the original MultiAgeEpi score from complete processed blood beta values."""
import argparse
import csv
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, INTERCEPT, WEIGHTS

TITLE = "MultiAgeEpi 多维衰老评分"


def score(values):
    return math.fsum([INTERCEPT, *(weight * values[f"{cpg}_beta"]
                                  for cpg, weight in WEIGHTS.items())])


def with_card(text):
    title, _, rest = text.partition("\n")
    return "\n".join([title, "", *paper_card_lines(), "", rest.lstrip("\n")])


def report(out, measurements, age, sex):
    out.mkdir(parents=True, exist_ok=True)
    for name in ("report.md", "result.json", "problems.json"):
        (out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    try:
        collected = skillkit.collect_file(measurements, manifest)
        problems = list(collected.problems)
    except (OSError, ValueError, AttributeError, csv.Error) as error:
        collected = skillkit.Collected()
        problems = [skillkit.Problem("measurements", "甲基化测量表", "file",
                    f"无法读取测量表：{error}。请提供item,value,unit三列CSV/TSV；IDAT、PDF和Excel文件需先导出表格。")]
    age_value = None
    if age is not None:
        try:
            age_value = skillkit.parse_number(age)
            problems += skillkit.check_scalar(manifest, "age", age_value)
        except ValueError:
            problems.append(skillkit.Problem("age", "实足年龄", "parse", "实足年龄必须是有限数值，单位为岁。"))
    if sex is not None and sex not in ("male", "female"):
        problems.append(skillkit.Problem("sex", "性别", "parse", "性别参数请使用male或female；本参数不进入评分。"))
    if problems:
        path = skillkit.write_problems(out, problems, TITLE, BOUNDARY)
        path.write_text(with_card(path.read_text(encoding="utf-8")), encoding="utf-8")
        skillkit.write_result(out, manifest, {"multiageepi_score": None})
        return skillkit.EXIT_INPUT_PROBLEM

    value = score(collected.values)
    lines = [f"# {TITLE}", "", *paper_card_lines(), "", "## 你的结果", "",
             f"MultiAgeEpi 原始评分：**{value:.6f}**（无单位，已使用全部309个位点）。", "",
             "## 如何理解", "",
             "这是用血液甲基化估计多领域健康状态的研究评分，不是年龄（岁），不能与实足年龄相减。"
             "数值较高表示更接近研究中多领域健康负担较高的甲基化模式；论文没有给出个人正常范围或诊断切点。",
             "原始评分不等于队列标准化分数，也不是十个器官的年龄。它是表型MultiAge的代理，不能代替全部表型测量。",
             "研究开发人群为柏林BASE-II约60–84岁老年参与者（甲基化训练809人），外部验证于四个德国成人队列"
             "（KORA FF4、KORA Age、SHIP-TREND、BiDirect，共4339人），主要为欧洲血统。"
             "年轻成人、其他族群及跨实验室的适用性仍需验证。",
             "输入应是完成质量控制和标准化的血液EPIC v1或v2数据。训练流程使用dasen标准化；"
             "这里接收处理后的β值，不处理原始IDAT、不转换M值、不插补缺失位点。仅凭数值范围不能验证实验室的处理流程。",
             "不同芯片处理、批次和血细胞组成可能影响结果；单次分数或前后变化不能证明衰老逆转或干预有效。",
             "预印本，未经同行评审；已核对公开系数，尚无完整个人输入与输出示例可供复现。"]
    if age_value is not None:
        lines.append(f"提供的实足年龄：{age_value:g}岁，仅作背景显示。")
    if sex is not None:
        lines.append(f"提供的性别：{'男' if sex == 'male' else '女'}，仅作背景显示。")
    if collected.unmatched:
        lines.append(f"另有{len(collected.unmatched)}行不属于模型要求的位点，未纳入评分。")
    lines += ["", f"边界: {BOUNDARY}", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    skillkit.write_result(out, manifest, {"multiageepi_score": value})
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age")
    parser.add_argument("--sex")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    code = report(args.out, args.measurements, args.age, args.sex)
    print(args.out / "report.md")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
