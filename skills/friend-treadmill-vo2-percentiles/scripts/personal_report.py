#!/usr/bin/env python3
"""Classify an existing, directly measured maximal treadmill CPX result."""
import argparse
import csv
import io
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (
    BOUNDARY, MIN_RER, PERCENTILES, PROTOCOL, REFERENCE_POPULATION, TITLE,
    calculate, reference_row,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age", help="测试时实足周岁，20–79 的整数")
    parser.add_argument("--sex", help="按原论文分层：male 或 female")
    parser.add_argument("--protocol", help="已确认最大努力跑台直接气体测量，且非异常临床发现提前终止")
    parser.add_argument("--reference-population", help="已确认测试时无已知 CVD 或 COPD")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        # Reject malformed row widths before skillkit discards unnamed extra cells.
        # Marker aliases, values and unit conversions remain owned by skillkit.
        if args.measurements is not None:
            text = args.measurements.read_text(encoding="utf-8-sig")
            sample = text[:2048]
            delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
            rows = list(csv.reader(io.StringIO(text), delimiter=delimiter, strict=True))
            if rows and any(row and len(row) != len(rows[0]) for row in rows[1:]):
                raise ValueError("数据行列数与表头不一致")
        collected = skillkit.collect_file(args.measurements, manifest)
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        collected = skillkit.Collected(problems=[skillkit.Problem(
            "measurements", "测量文件", "file", f"无法读取测量表：{exc}。请提供 marker,value,unit 三列表格。"
        )])
    problems = list(collected.problems)
    age = None
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, "age", age)
        if age is not None and age != int(age):
            problems.append(skillkit.Problem("age", "测试时年龄", "integer", "请提供测试时已满的整数周岁。"))
    except (ValueError, OverflowError):
        problems.append(skillkit.Problem("age", "测试时年龄", "number", "年龄须为 20–79 的整数周岁。"))
    if args.sex not in ("male", "female"):
        problems.append(skillkit.Problem("sex", "参考表性别", "category", "缺少或无法识别性别分层；原文仅提供 male（男）与 female（女）。"))
    if args.protocol != PROTOCOL:
        problems.append(skillkit.Problem(
            "protocol", "测量方式", "protocol",
            "请核实已有报告为跑台 CPX 直接测量气体交换、达到自主最大努力，且未因异常临床发现提前终止；"
            f"满足时填写 --protocol {PROTOCOL}。自行车、手表估计值、按速度或负荷估算值不能套用。"
        ))
    if args.reference_population != REFERENCE_POPULATION:
        problems.append(skillkit.Problem(
            "reference_population", "参考人群适用性", "population",
            "请确认测试时无已知冠心病、外周动脉病、心力衰竭或慢性阻塞性肺病；"
            f"满足时填写 --reference-population {REFERENCE_POPULATION}。已有这些疾病或情况不明时不作本表分档。"
        ))
    rer = collected.values.get("peak_rer")
    if rer is not None and rer < MIN_RER:
        problems.append(skillkit.Problem("peak_rer", "峰值呼吸交换率", "eligibility", "峰值 RER 未达到论文纳入条件，不能用本表分档；请核对原始测试报告。"))
    card = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        skillkit.write_problems(args.out, problems, TITLE, BOUNDARY.removeprefix("边界: "))
        skillkit.write_result(args.out, manifest, {x["key"]: None for x in manifest["outputs"]})
        lines = card + ["## 输入没有通过检查", "", "这次没有计算。"]
        lines += [f"- {p.message_zh}" for p in problems]
        lines += ["", "请核对已有 CPX 报告，缺失测量或测试条件不能由估计值补齐。", "", BOUNDARY]
        (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM

    vo2 = collected.values["vo2max_ml_kg_min"]
    result = calculate(age, args.sex, vo2)
    skillkit.write_result(args.out, manifest, result)
    (args.out / "problems.json").unlink(missing_ok=True)
    sex_label = "男" if args.sex == "male" else "女"
    lines = card + [
        "## 你的结果", "",
        f"测试时 {int(age)} 岁，采用{sex_label}性 {result['age_group']} 岁参考组。",
        f"跑台 CPX 实测最大摄氧量：**{vo2:g} mL/kg/min**；峰值 RER：{rer:g}。",
        f"参考位置：**{result['percentile_band']}**。",
        f"该组表列中位数（P50）：{result['reference_p50_ml_kg_min']:g} mL/kg/min。", "",
        "| 表列百分位 | 摄氧量参考值（mL/kg/min） |",
        "| --- | ---: |",
    ]
    lines += [f"| P{p} | {v:.1f} |" for p, v in zip(PERCENTILES, reference_row(age, args.sex))]
    lines += [
        "", "## 怎样理解", "",
        "P50 是参考组中位数；P25、P75 等是该组摄氧量分布的参考位置。百分位不是患病概率。",
        "表中摄氧量保留一位小数。相等仅表示与印出的参考值相同，不代表精确的人群排名；"
        "两参考值之间只给区间，表外只给方向，不插值、不外推，也不贴上优秀或患病标签。",
        "这是美国多个实验室的参考人群，不是中国人群标准，也不完全代表美国总体；"
        "较年轻与较年长组样本较少。参考人群排除了已知心血管病与慢阻肺，但并非所有人都没有其他疾病。",
        "不同年龄组的横断面差异不能当作你未来的个人下降速度。结果用于理解已有检测，不用于自行安排最大负荷测试。",
        "", BOUNDARY,
    ]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
