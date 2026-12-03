"""Offline baseline Fried phenotype; no individualized outcome-risk model."""

import argparse
import csv
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (
    ACTIVITY_CUTOFFS, ACTIVITY_NOTE, BOUNDARY, CATEGORY_ZH, COMPONENT_LABELS,
    EXHAUSTION_CODES, FRAIL_MIN, GRIP_BANDS, HEIGHT_CUTOFFS, INTEGER_KEYS,
    MAX_SCORE, STUDY_AGES, WALK_TIME_SHORT, WALK_TIME_TALL, WEIGHT_NOTE,
)

TITLE = "Fried 衰弱表型（基线评估）"


def grip_cutoff(sex, bmi):
    for low, high, cutoff in GRIP_BANDS[sex]:
        if low is None and bmi <= high:
            return cutoff
        if high is None and bmi > low:
            return cutoff
        if low is not None and high is not None and low <= bmi <= high:
            return cutoff
    raise ValueError("BMI 位于附录未覆盖的小数间隙，请核对原始记录；不能自动舍入或补设切点。")


def walk_cutoff(sex, height_cm):
    return WALK_TIME_SHORT if height_cm <= HEIGHT_CUTOFFS[sex] else WALK_TIME_TALL


def classify(total):
    if total == 0:
        return "robust"
    return "frail" if total >= FRAIL_MIN else "prefrail"


def calculate(values, sex):
    grip = grip_cutoff(sex, values["bmi_kg_m2"])
    walk = walk_cutoff(sex, values["height_cm"])
    activity = ACTIVITY_CUTOFFS[sex]
    scores = {
        "weight_loss_score": int(values["unintentional_weight_loss_over10lb"]),
        "exhaustion_score": int(values["effort_response_code"] in EXHAUSTION_CODES
                                or values["get_going_response_code"] in EXHAUSTION_CODES),
        "weakness_score": int(values["dominant_grip_mean_kg"] <= grip),
        "slowness_score": int(values["walk_15ft_time_s"] >= walk),
        "low_activity_score": int(values["minnesota_activity_energy_ratio"] < activity),
    }
    total = sum(scores.values())
    return {**scores, "frailty_score": total, "frailty_category": classify(total),
            "grip_cutoff_kg": grip, "walk_cutoff_s": walk,
            "activity_cutoff_kcal_week": activity}


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--sex", help="必填 male/男 或 female/女，选择论文的性别切点")
    parser.add_argument("--age", help="可选实足年龄，仅用于适用人群提示")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "problems.json"):
        (args.out / name).unlink(missing_ok=True)
    try:
        collected = skillkit.collect_file(args.measurements, manifest)
    except (OSError, ValueError, csv.Error, AttributeError) as exc:
        collected = skillkit.Collected(problems=[skillkit.Problem(
            "measurements", "测量表", "file", f"测量表无法读取，请提供 marker,value,unit 格式的 CSV：{exc}"
        )])
    problems = list(collected.problems)
    sex = {"male": "male", "男": "male", "female": "female", "女": "female"}.get(
        (args.sex or "").strip().casefold())
    if sex is None:
        problems.append(skillkit.Problem("sex", "性别", "missing" if args.sex is None else "category",
                                        "请提供男/male或女/female，以选择论文对应切点；不推测其他情况。"))
    for key in INTEGER_KEYS:
        if key in collected.values and not collected.values[key].is_integer():
            problems.append(skillkit.Problem(key, skillkit.spec_by_key(manifest, key)["label_zh"],
                                             "integer", "请填问卷规定的整数编码，不能填小数。"))
    if sex is not None and "bmi_kg_m2" in collected.values:
        try:
            grip_cutoff(sex, collected.values["bmi_kg_m2"])
        except ValueError as exc:
            problems.append(skillkit.Problem("bmi_kg_m2", "体质指数", "unpublished_interval", str(exc)))
    age = None
    if args.age is not None:
        try:
            age = skillkit.parse_number(args.age)
            problems.extend(skillkit.check_scalar(manifest, "age", age))
        except ValueError:
            problems.append(skillkit.Problem("age", "实足年龄", "parse", "实足年龄必须是有限数值（岁）。"))

    heading = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        body = path.read_text(encoding="utf-8").split("\n", 2)[2]
        path.write_text("\n".join(heading) + "\n" + body, encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM

    values = collected.values
    result = calculate(values, sex)
    skillkit.write_result(args.out, manifest, result)
    details = {
        "weight_loss_score": "是" if values["unintentional_weight_loss_over10lb"] else "否",
        "exhaustion_score": f"费力感编码 {values['effort_response_code']:g}；难以行动编码 {values['get_going_response_code']:g}（任一为2或3时满足）",
        "weakness_score": f"{values['dominant_grip_mean_kg']:g} kg；本次切点 ≤{result['grip_cutoff_kg']:g} kg",
        "slowness_score": f"{values['walk_15ft_time_s']:g} 秒／15英尺；本次切点 ≥{result['walk_cutoff_s']:g} 秒",
        "low_activity_score": f"{values['minnesota_activity_energy_ratio']:g} kcal/周；切点 <{result['activity_cutoff_kcal_week']:g} kcal/周",
    }
    report = heading + [
        "## 你的结果", "",
        f"满足 **{result['frailty_score']} / {MAX_SCORE} 项**；分层：**{CATEGORY_ZH[result['frailty_category']]}**。", "",
        "| 项目 | 本次输入与判定依据 | 满足（1）／不满足（0） |", "| --- | --- | --- |",
        *[f"| {label} | {details[key]} | {result[key]} |" for key, label in COMPONENT_LABELS.items()], "",
        f"按{'男性' if sex == 'male' else '女性'}切点；BMI {values['bmi_kg_m2']:g} kg/m²，站立身高 {values['height_cm']:g} cm。", "",
        "握力为优势手三次最大用力测量的平均值；步行是在通常速度下走完15英尺（4.572米）的计时。", "",
        WEIGHT_NOTE, "", ACTIVITY_NOTE, "",
        "无衰弱表型不表示没有疾病；衰弱表型、共病和失能是相关但不同的概念。", "",
        "研究对象是美国社区老年人，分析排除了部分可能由单一疾病导致表型表现的人群（包括卒中、帕金森病及明显认知损害等），不能把队列风险比当成你的风险。", "",
        "验证状态：暂定。已核对论文印出的规则和切点，但论文未提供完整个人输入及对应输出的算例。",
    ]
    if age is None:
        report += ["", "未提供年龄，无法核对是否处于研究实际年龄范围65–101岁。"]
    elif not STUDY_AGES[0] <= age <= STUDY_AGES[1]:
        report += ["", "你提供的年龄不在研究实际年龄范围65–101岁内；分数未调整，适用性证据有限。"]
    report += ["", f"边界: {BOUNDARY}", ""]
    (args.out / "report.md").write_text("\n".join(report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
