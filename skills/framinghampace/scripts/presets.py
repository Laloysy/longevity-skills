"""Frozen author parameters; provenance and licence are alongside the data."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARAMETERS = json.loads((ROOT / "data/parameters.json").read_text())
BACKGROUND = {}
WEIGHTS = {"elasticnet": {}, "ridge": {}}
with (ROOT / "data/model.csv").open(newline="") as stream:
    for row in csv.DictReader(stream):
        probe = row["probe"]
        BACKGROUND[probe] = float(row["gold_standard_mean"])
        for model in WEIGHTS:
            coefficient = row[model + "_weight"]
            if coefficient != "":
                WEIGHTS[model][probe] = float(coefficient)

TITLE = "FraminghamPACE 甲基化衰老速度"
BOUNDARY = (
    "预印本，未经同行评审；这是全血甲基化的研究性衰老速度读数，"
    "不是临床诊断、个人寿命预测或治疗效果证明，不能据此开始、停止或调整药物。"
)
