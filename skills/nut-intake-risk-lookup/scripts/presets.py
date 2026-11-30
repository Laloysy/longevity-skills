"""Printed S14/S15 nodes; all outcome values are in data/risks.csv."""
import csv
from pathlib import Path

TITLE = "坚果摄入量与人群风险表"
INPUT_SPECS = {"nut_intake_g_d": ("g/d", (0, 500)), "age": ("a", (18, 120))}
# These are input quality/adult-use gates, not paper-derived risk cutoffs.
NODES = (0, 5, 10, 15, 20, 25, 28)
ENDPOINTS = {
    "chd_combined": ("冠心病（发病/死亡合并）", "S14"),
    "chd_incidence": ("冠心病发病", "S14"),
    "chd_mortality": ("冠心病死亡", "S14"),
    "stroke_combined": ("卒中（发病/死亡合并）", "S14"),
    "stroke_incidence": ("卒中发病", "S14"),
    "stroke_mortality": ("卒中死亡", "S14"),
    "cvd_combined": ("心血管病（发病/死亡合并）", "S14"),
    "cvd_incidence": ("心血管病发病", "S14"),
    "cvd_mortality": ("心血管病死亡", "S14"),
    "cancer_mortality": ("总癌症（正文为发病或死亡；S15 表题写 mortality）", "S15"),
    "all_cause_mortality": ("全因死亡", "S15"),
    "respiratory_mortality": ("呼吸系统疾病死亡", "S15"),
    "diabetes_mortality": ("糖尿病死亡", "S15"),
    "neurodegenerative_mortality": ("神经退行性疾病死亡", "S15"),
}
SOURCE_NOTE = (
    "来源标注存在冲突：补充表 S14/S15 标题写 peanuts（花生），正文却将这两表与总坚果曲线对应。"
    "本报告依正文引用关系解释为总坚果表；这是对来源的解释，不是作者更正。"
    "不能当作花生、树坚果或花生酱的专属结果。"
)
BOUNDARY = (
    "这是前瞻性人群研究的观察性关联查表，不是个人患病或死亡概率、寿命预测或因果获益；"
    "相邻摄入点的表值不是你所在位置的估计，也不是风险上下界。"
    "不据此推荐摄入量，不能据此开始或停止药物。"
)


def load_table():
    table = {key: {} for key in ENDPOINTS}
    with (Path(__file__).resolve().parents[1] / "data/risks.csv").open() as handle:
        for row in csv.DictReader(handle):
            table[row["endpoint"]][float(row["intake_g_d"])] = tuple(
                float(row[k]) if row[k] else None for k in ("rr", "ci_low", "ci_high")
            )
    return table


TABLE = load_table()
