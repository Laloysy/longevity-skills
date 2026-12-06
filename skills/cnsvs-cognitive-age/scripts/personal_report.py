"""One CNS Vital Signs domain per run; standard library only."""
import argparse
import copy
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import AGE_BOUNDS, BOUNDARY, DOMAINS, SCENARIO_NOTE, cognitive_age

TITLE = "CNS Vital Signs 认知年龄换算"


def read_scores(path, manifest, targets=False):
    spec = copy.deepcopy(manifest)
    if targets:
        spec["inputs"] = [s for s in spec["inputs"] if s["key"] == "cns_standard_score"]
    try:
        result = skillkit.collect_file(path, spec)
    except (OSError, ValueError, TypeError) as exc:
        return skillkit.Collected(problems=[skillkit.Problem("measurements", "分数表", "file", f"无法读取分数表：{exc}；需要 marker,value,unit 列的 CSV。")])
    for name in result.unmatched:
        result.problems.append(skillkit.Problem("measurements", name, "unknown", f"无法识别「{name}」；只接受所选认知域的 CNSVS 年龄校正标准分和有效性标志，目标表仅接受标准分。"))
    return result


def levers(domain, score, age, target):
    current = cognitive_age(domain, score, age)
    # Derivative of bounded gap away from the two kinks.
    k = DOMAINS[domain][2]
    unbounded_age = age + current["unbounded_gap_years"]
    slope = -k if AGE_BOUNDS[0] < unbounded_age < AGE_BOUNDS[1] else 0
    payload = {"schema": "longevity-levers/1", "model": "cognitive_age_gap_years", "model_zh": TITLE,
               "note_zh": SCENARIO_NOTE + "边界处不可导，此处敏感度记为零；越过边界的情景重新计算。",
               "current": {"cognitive_age_gap_years": current["cognitive_age_gap_years"]},
               "sensitivity": [{"key": "cns_standard_score", "label_zh": "CNSVS 年龄校正标准分",
                                "unit": "score", "value": score, "score_per_unit": slope, "modifiable": True}],
               "levers": []}
    if target is not None:
        moved = cognitive_age(domain, target, age)
        delta = moved["cognitive_age_gap_years"] - current["cognitive_age_gap_years"]
        payload["targets"] = {"values": {"cns_standard_score": target},
                              "cognitive_age_gap_years": moved["cognitive_age_gap_years"], "gap_delta_years": delta}
        payload["levers"] = [{"key": "cns_standard_score", "label_zh": "CNSVS 年龄校正标准分", "unit": "score",
                              "from": score, "to": target, "cognitive_age_gap_years": moved["cognitive_age_gap_years"], "gap_delta_years": delta}]
    return payload


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age", help="测验时实足年龄，岁")
    parser.add_argument("--sex", help="研究只含女性；female 或 女")
    parser.add_argument("--domain", help="Table S12 认知域，见 SKILL.md")
    parser.add_argument("--targets", type=Path)
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for filename in ("report.md", "result.json", "problems.json", "levers.json"):
        (args.out / filename).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    collected = read_scores(args.measurements, manifest)
    problems = list(collected.problems)
    age = None
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
    except ValueError:
        problems.append(skillkit.Problem("age", "测验时年龄", "parse", "年龄必须是以岁为单位的有限数值。"))
    else:
        problems.extend(skillkit.check_scalar(manifest, "age", age))
    if (args.sex or "").lower() not in {"female", "f", "女", "女性"}:
        problems.append(skillkit.Problem("sex", "性别", "population", "需要提供性别；本方法仅实现论文研究的女性人群，不外推到其他人群。"))
    if args.domain not in DOMAINS:
        problems.append(skillkit.Problem("domain", "认知域", "domain", "请选择 Table S12 的一个认知域；全局认知/Neurocognition Index 无年龄换算系数。"))
    if "cns_validity" in collected.values and collected.values["cns_validity"] != 1:
        problems.append(skillkit.Problem("cns_validity", "测验有效性标志", "validity", "只有报告将该域标为有效（1）时才换算；无效（0）或未知的标志不能替换为有效。无效不等于缺乏努力，也不等于没有损害。"))
    target = None
    if args.targets is not None:
        target_data = read_scores(args.targets, manifest, targets=True)
        problems.extend(target_data.problems)
        target = target_data.values.get("cns_standard_score")
    header = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        report = skillkit.problems_markdown(problems, TITLE, BOUNDARY).split("\n", 2)[2]
        (args.out / "report.md").write_text("\n".join(header) + "\n" + report, encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM
    score = collected.values["cns_standard_score"]
    result = cognitive_age(args.domain, score, age)
    scenario = levers(args.domain, score, age, target)
    label, english, factor = DOMAINS[args.domain]
    lines = header + ["## 你的结果", "", f"认知域：{label}（{english}）；年龄校正标准分：{score:g}；测验时年龄：{age:g} 岁。",
        "", f"表现等价认知年龄：**{result['cognitive_age_years']:.1f} 岁**。",
        f"与实足年龄之差：**{result['cognitive_age_gap_years']:+.1f} 年**。",
        "", "正值表示表现相当于更高年龄，负值表示相当于更低年龄；不是你的智力或能力标签。",
        "", f"使用补表 S12 的 {factor:.2f} 年/标准分换算系数；结果按论文限制在 18–90 岁。"]
    if result["bound_status"] != "none":
        lines += ["", "本次结果触及年龄边界：表示表现超出参考数据可表达的范围，边界值不是精确年龄。未截断差仅留在机器结果中供核对。"]
    if args.domain in {"simple_attention", "social_acuity"}:
        lines += ["", "此认知域随年龄变化较缓，换算会放大分数差；年份等价值尤其不精确。"]
    lines += ["", "系数来自经历过伴侣身体暴力的成年女性横断面研究，尚无个人预测精度验证；其他人群的适用性未确立。",
              "", "仅使用报告标为有效的该域分数；无效或未完成的测验不代表没有认知损害。"]
    if target is not None:
        lines += ["", f"若标准分为 {target:g}，年龄差情景为 {scenario['targets']['cognitive_age_gap_years']:+.1f} 年。", "", SCENARIO_NOTE]
    lines += ["", f"边界: {BOUNDARY}"]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    skillkit.write_result(args.out, manifest, result)
    (args.out / "levers.json").write_text(json.dumps(scenario, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
