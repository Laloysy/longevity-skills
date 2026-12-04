"""Offline cohort tertiles and printed survival reference rows, never interpolation."""
import argparse
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import ASSAYS, BOUNDARY, COHORTS, TITLE

TABLE8 = json.loads((Path(__file__).resolve().parents[1] / "data/table8.json").read_text())


def lookup(nfl, cohort):
    if not math.isfinite(nfl) or nfl <= 0 or cohort not in COHORTS:
        raise ValueError("Invalid NfL or reference cohort")
    spec = COHORTS[cohort]
    result = {"reference_cohort": spec["label"], "plasma_nfl_pg_ml": nfl,
              "nfl_tertile": None, "lookup_status": "outside_observed_range", "reference_rows": []}
    if not spec["observed"][0] <= nfl <= spec["observed"][1]:
        return result
    result["nfl_tertile"] = 1 if nfl <= spec["cutoffs"][0] else (2 if nfl <= spec["cutoffs"][1] else 3)
    rows = TABLE8[str(int(cohort))]
    exact = [row for row in rows if nfl == row["nfl_pg_ml"]]
    if exact:
        result.update(lookup_status="exact_printed_row", reference_rows=exact)
    else:
        lower = max((r for r in rows if r["nfl_pg_ml"] < nfl), key=lambda r: r["nfl_pg_ml"])
        upper = min((r for r in rows if r["nfl_pg_ml"] > nfl), key=lambda r: r["nfl_pg_ml"])
        result.update(lookup_status="between_printed_rows", reference_rows=[lower, upper])
    return result


def flatten(result, horizon):
    """Publish scalar outputs using skillkit's result schema at one selected horizon."""
    out = {k: v for k, v in result.items() if k != "reference_rows"}
    out["horizon_years"] = horizon
    fields = ("reference_nfl_pg_ml", "rmst_years", "rmst_ci_low_years", "rmst_ci_high_years",
              "delta_months", "survival_pct", "survival_ci_low_pct", "survival_ci_high_pct")
    rows = result["reference_rows"]
    for side, row in [("lower", rows[0] if rows else None), ("upper", rows[-1] if rows else None)]:
        if row is None:
            values = [None] * len(fields)
        else:
            i = row["horizons_years"].index(horizon)
            values = [row["nfl_pg_ml"], row["rmst_years"][i], *row["rmst_ci_years"][i],
                      row["delta_months"][i], row["survival_pct"][i], *row["survival_ci_pct"][i]]
        out.update({f"{side}_{key}": value for key, value in zip(fields, values)})
    return out


def collect(args, manifest):
    try:
        collected = skillkit.collect_file(args.measurements, manifest)
        values, problems = collected.values, list(collected.problems)
        nfl_source = collected.sources.get("plasma_nfl_pg_ml")
        if nfl_source and not skillkit.normalize_unit(nfl_source["unit"]):
            problems.append(skillkit.Problem("plasma_nfl_pg_ml", "血浆神经丝轻链", "unit_missing",
                                            "请显式填写血浆NfL单位（pg/mL、ng/L或ng/mL），本查表不从字段名推断单位。"))
        if collected.unmatched:
            problems.append(skillkit.Problem("", "检测项目", "unknown", "存在无法识别的项目：" + "、".join(collected.unmatched)))
    except (OSError, ValueError, UnicodeError) as exc:
        values, problems = {}, [skillkit.Problem("", "测量文件", "file", f"无法读取测量文件：{exc}")]
    age = None
    try:
        age = None if args.age is None else skillkit.parse_number(args.age)
        problems += skillkit.check_scalar(manifest, "age", age)
    except ValueError:
        problems.append(skillkit.Problem("age", "年龄", "parse", "年龄须为有限数值，单位为岁。"))
    if args.sex not in ("male", "female"):
        problems.append(skillkit.Problem("sex", "性别", "missing" if args.sex is None else "unsupported", "请提供male或female；性别仅作上下文记录，不重新调整表中概率。"))
    cohort = values.get("cohort_code")
    assay = values.get("assay_code")
    horizon = values.get("horizon_years")
    if cohort is not None and cohort not in COHORTS:
        problems.append(skillkit.Problem("cohort_code", "参考队列", "unsupported", "队列编码仅支持整数1、2、3。"))
    if assay is not None and assay not in ASSAYS:
        problems.append(skillkit.Problem("assay_code", "检测方法", "unsupported", "请核实血浆及检测方法：1为Simoa N4PE，2为Simoa NF-Light Advantage；血清及其他平台不适用。"))
    if cohort in COHORTS:
        spec = COHORTS[cohort]
        if assay is not None and assay != spec["assay"]:
            problems.append(skillkit.Problem("assay_code", "检测方法", "unsupported", "该检测方法与所选队列不相符；不能把不同试剂的浓度视为已校准。"))
        if horizon is not None and horizon not in spec["horizons"]:
            problems.append(skillkit.Problem("horizon_years", "参考时间窗", "unsupported", "该队列仅印出以下时间窗（年）：" + "、".join(map(str, spec["horizons"]))))
        if age is not None and ((cohort in (1, 2) and age < 100) or (cohort == 3 and age >= 100)):
            problems.append(skillkit.Problem("cohort_code", "参考队列", "unsupported", "百岁者选择百岁队列，九旬者选择九旬队列；不能跨年龄组套用。"))
    return values, age, problems


def render(result, age, sex, cohort, assay, horizon):
    spec = COHORTS[cohort]
    lines = [f"# {TITLE}", "", *paper_card_lines(), "", "## 你的测量与队列参照", "",
             f"年龄 {age:g} 岁，性别{'男' if sex == 'male' else '女'}；血浆 NfL {result['plasma_nfl_pg_ml']:g} pg/mL。",
             f"检测方法：{ASSAYS[assay]}。参考队列：{spec['label']}；时间窗：{horizon:g} 年。",
             "年龄用于限制适用范围，性别仅记录；表中年龄、性别及日常生活能力均固定为研究队列均值，没有按你的这些特征调整。"]
    if result["nfl_tertile"] is None:
        lines += ["", f"你的浓度超出该队列实际观察范围 {spec['observed'][0]:g}–{spec['observed'][1]:g} pg/mL，无法提供分档或生存参考，不外推。"]
    else:
        labels = {1: "低三分位组", 2: "中三分位组", 3: "高三分位组"}
        lines += ["", f"按扩展表1的上限，你位于{labels[result['nfl_tertile']]}。",
                  f"分组切点为 {spec['cutoffs'][0]:g}、{spec['cutoffs'][1]:g} pg/mL；这只是队列内的相对位置，不是临床正常值或诊断阈值。",
                  "", "## 扩展表8的已发表参考", ""]
        if result["lookup_status"] == "exact_printed_row":
            lines += ["浓度与论文的一行相同，以下照录该行的群体模型参考。"]
        else:
            lines += ["你的浓度位于以下两个印出值之间。分别列出两行供参照，不计算中间概率；这两行也不是你个人风险的置信区间或上下界。"]
        lines += ["", "| 论文血浆NfL（pg/mL） | 窗口内平均生存时间（年，95%CI） | 相对队列中位浓度的差（月） | 存活至窗口末的概率（%，95%CI） |",
                  "|---:|---:|---:|---:|"]
        for row in result["reference_rows"]:
            i = row["horizons_years"].index(horizon)
            rc, sc = row["rmst_ci_years"][i], row["survival_ci_pct"][i]
            lines += [f"| {row['nfl_pg_ml']:g} | {row['rmst_years'][i]:.2f}（{rc[0]:.2f}–{rc[1]:.2f}） | {row['delta_months'][i]:+.1f} | {row['survival_pct'][i]:.1f}（{sc[0]:.1f}–{sc[1]:.1f}） |"]
        lines += ["", "窗口内平均生存时间（RMST）只统计所选时间窗内的生存时间，不是总剩余寿命。差值直接照录原表，不能解释为降低NfL后的干预获益。95%CI表示队列模型估计的不确定性，不是个人寿命区间。"]
    lines += ["", "## 适用范围", "",
              "预印本，未经同行评审。研究为荷兰与丹麦超高龄人群观察性随访；荷兰组入组时自报认知健康并由知情人确认，丹麦组为人群队列。尚未在中国人群进行校准，九旬队列采血年龄集中在约93岁。",
              "肾功能、炎症、血管病、采样处理及检测平台差异可能影响NfL。必须核实为对应Simoa试剂测定的血浆结果，不把血清或其他方法自动换算进来。",
              "表1的切点已四舍五入；脚本按印出的组上限包含等号，靠近边界时不推断未印出的精确百分位。",
              "", f"边界: {BOUNDARY}"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age")
    parser.add_argument("--sex")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("report.md", "result.json", "problems.json"):
        (args.out / name).unlink(missing_ok=True)
    values, age, problems = collect(args, manifest)
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        body = path.read_text().split("\n", 1)[1]
        path.write_text("\n".join([f"# {TITLE}", "", *paper_card_lines(), "", body]))
        return skillkit.EXIT_INPUT_PROBLEM
    cohort, assay, horizon = (values[k] for k in ("cohort_code", "assay_code", "horizon_years"))
    result = lookup(values["plasma_nfl_pg_ml"], cohort)
    skillkit.write_result(args.out, manifest, flatten(result, horizon))
    (args.out / "report.md").write_text(render(result, age, args.sex, cohort, assay, horizon))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
