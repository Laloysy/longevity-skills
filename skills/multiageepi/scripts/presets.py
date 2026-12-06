"""Frozen model: Vetter et al., medRxiv 2026, Supplementary Table 30."""
import csv
from pathlib import Path

BETA_UNIT = "1"
BETA_RANGE = (0, 1)
BOUNDARY = (
    "预印本，未经同行评审。MultiAgeEpi是研究性甲基化评分，不是年龄（岁）、"
    "诊断或个人患病与死亡概率；不能据此开始、停止或调整药物，也不能据此判断干预效果。"
)

with (Path(__file__).resolve().parents[1] / "data/table30_weights.csv").open(newline="") as handle:
    _rows = list(csv.DictReader(handle))
INTERCEPT = float(_rows[0]["Weight"])
WEIGHTS = {row["Feature"]: float(row["Weight"]) for row in _rows[1:]}
if _rows[0]["Feature"] != "Intercept" or len(WEIGHTS) != 309 or len(_rows) != 310:
    raise ValueError("Supplementary Table 30 must contain one intercept and 309 distinct CpGs")
