"""Offline inference from the released RF forest; standard-library runtime."""
import argparse
import copy
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, FEATURES, PATTERNS, SCENARIO_NOTE

ROOT = Path(__file__).resolve().parents[1]
TITLE = "12 项食物选择的膳食模式分类"


@lru_cache(maxsize=1)
def load_forest():
    path = ROOT / "data/forest.json.gz"
    provenance = json.loads((ROOT / "references/model_provenance.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != provenance["forest_sha256"]:
        raise RuntimeError("模型文件校验失败；请恢复随技能发布的模型。")
    with gzip.open(path, "rt") as f:
        return json.load(f)


def classify(values):
    model = load_forest()
    # The RDS factor levels are y,n, in that order; never alphabetize them.
    categories = [model["levels"][feature].index("y" if values[key] == 1 else "n")
                  for key, feature, _ in FEATURES]
    votes = [0] * len(model["classes"])
    for tree in model["trees"]:
        i = 0
        while tree[i][0] != 0:
            variable, mask, left, right = tree[i]
            i = (left if mask & (1 << categories[variable - 1]) else right) - 1
        votes[tree[i][1] - 1] += 1
    fractions = [v / len(model["trees"]) for v in votes]
    criterion = [v / c for v, c in zip(fractions, model["cutoff"])]
    winners = [c for c, v in zip(model["classes"], criterion) if v == max(criterion)]
    # randomForest chooses randomly on an exact tie. Preserve all tied labels.
    return {"dietary_pattern": "|".join(winners),
            **{f"dp{i + 1}_vote_fraction": v for i, v in enumerate(fractions)}}


def levers(values, targets):
    current = classify(values)

    def change(key, target):
        result = classify(dict(values, **{key: target}))
        return {"key": key, "from": values[key], "to": target, "result": result,
                "vote_fraction_delta": {
                    k: result[k] - current[k] for k in current if k.endswith("_vote_fraction")}}

    payload = {"schema": "longevity-levers/1", "model": "food-choice-random-forest",
               "model_zh": TITLE, "current": current, "note_zh": SCENARIO_NOTE,
               "sensitivity_kind": "binary_answer_flip",
               "sensitivity": [change(key, 1 - values[key]) for key, _, _ in FEATURES],
               "levers": [change(key, target) for key, target in targets.items()]}
    if targets:
        result = classify(dict(values, **targets))
        payload["targets"] = {"values": targets, "result": result,
                              "vote_fraction_delta": {k: result[k] - current[k]
                                                      for k in current if k.endswith("_vote_fraction")}}
    return payload


def collect(path, manifest, partial=False):
    spec = copy.deepcopy(manifest)
    if partial:
        for item in spec["inputs"]:
            item["required"] = False
    try:
        collected = skillkit.collect_file(path, spec)
    except (OSError, UnicodeError, ValueError) as exc:
        return {}, [skillkit.Problem("file", "回答文件", "format", f"无法读取回答文件：{exc}")]
    problems = list(collected.problems)
    problems += [skillkit.Problem(key, "食物选择", "category", "回答只能是 0（否）或 1（是），不能填写摄入量或小数。")
                 for key, value in collected.values.items() if value not in (0, 1)]
    problems += [skillkit.Problem(name, name, "unknown", f"无法识别项目：{name}；请使用 12 项食物选择的名称。")
                 for name in collected.unmatched]
    if partial and not collected.values and not problems:
        problems.append(skillkit.Problem("targets", "目标回答", "missing", "目标文件没有可用的回答。"))
    return collected.values, problems


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--targets", type=Path)
    parser.add_argument("--age", help="可选背景，不进入分类模型")
    parser.add_argument("--sex", help="可选背景，不进入分类模型")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "problems.json", "levers.json", "report.md"):
        (args.out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, problems = collect(args.measurements, manifest)
    targets = {}
    if args.targets is not None:
        targets, target_problems = collect(args.targets, manifest, partial=True)
        for problem in target_problems:
            problem.message_zh = "目标回答：" + problem.message_zh
        problems.extend(target_problems)
    prefix = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        report = args.out / "report.md"
        body = report.read_text().split("\n", 2)[2]
        report.write_text("\n".join(prefix) + "\n" + body)
        return skillkit.EXIT_INPUT_PROBLEM
    result = classify(values)
    skillkit.write_result(args.out, manifest, result)
    (args.out / "levers.json").write_text(json.dumps(levers(values, targets), ensure_ascii=False, indent=2) + "\n")
    labels = result["dietary_pattern"].split("|")
    heading = "、".join(PATTERNS[c] for c in labels)
    prefix += ["## 你的结果", "", f"模式：**{heading}**（{result['dietary_pattern']}）。", ""]
    if len(labels) > 1:
        prefix += ["最高投票并列，不能唯一归类；此处保留全部并列类别。", ""]
    prefix += ["| 模式 | 树投票比例 |", "|---|---:|"]
    for i, name in enumerate(PATTERNS.values(), 1):
        prefix.append(f"| {name} | {result[f'dp{i}_vote_fraction']:.1%} |")
    prefix += ["", "这些是模型树的投票比例，不是患病概率，也不是已校准的可信度。", "",
               "## 回答核对", "", "1 表示选中，0 表示未选中；这些不是克数或份数。", "",
               "全谷物、薯类、加工碳水化合物和精制谷物：按每天至少两次的定义回答；豆制品、乳制品和海鲜：按每周至少四天的定义回答；口味类：按是否经常食用回答，原文未给出更精确频率。", "",
               "| 项目 | 回答 |", "|---|---|"]
    prefix += [f"| {label} | {'是' if values[key] else '否'} |" for key, _, label in FEATURES]
    prefix += ["", "研究对象是2024年6–9月在一家体检中心招募的1155名中国成人（中位年龄31岁，四分位27–36岁；无自报严重心脑血管疾病或恶性肿瘤）。分类名称描述该研究中的聚类，不等同于标准地中海饮食依从性评分；老年人、已患心血管病人群的适用性未验证。", "",
               "目前未复现论文印出的个人输入—输出示例，验证状态为暂定。", ""]
    if targets:
        scenario = classify(dict(values, **targets))["dietary_pattern"]
        prefix += ["## 目标回答情景", "", "目标回答下的模式：" + "、".join(PATTERNS[c] for c in scenario.split("|")) + "。", SCENARIO_NOTE, ""]
    prefix += [f"边界: {BOUNDARY}", ""]
    (args.out / "report.md").write_text("\n".join(prefix), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
