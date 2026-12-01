---
name: osta-handgrip-screen
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Calculates OSTA risk groups and possible osteosarcopenia screening status from age,
  body weight, sex and mean dominant-hand grip strength. Use when an older adult asks about combined
  osteoporosis and sarcopenia screening using weight and grip measurements.
---

# OSTA 与握力联合筛查

适用于按 Koh 等（2026）新加坡 TARGET 研究定义进行初步筛查。用户提供年龄、性别、当前体重和优势手两次握力的算术均值。年龄限定研究入组范围60–105岁；不要根据年龄或外观猜测握力。

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 75 --sex female --out out
```

测量文件表头为 `marker,value,unit`。填写 `body_weight_kg`（体重）及 `dominant_grip_mean_kg`（优势手两次握力均值），单位 kg，也接受 g 或 lb。带单位键可省略单位；中文或英文别名必须注明单位。例子命令里的年龄须替换为用户年龄，性别接受 female/女/0 或 male/男/1。

论文使用弹簧式握力计，每只手测两次，每次记录到0.5 kg，然后取优势手两次的均值；均值可以含小数。已有记录若只有最大握力或不清楚使用哪只手，先补齐测量定义，不自行替换。无可用测量或因身体情况无法测量时，保留缺失。

OSTA 系数与切点统一存放在 `scripts/presets.py`。按原文连续公式计算，不擅自截断为整数；握力等于切点不满足严格小于的阳性定义。不能用补表S2参照诊断的最大握力替代正文筛查用均值。

成功时生成中文 `out/report.md` 和结构化 `out/result.json`。报告以论文卡片开始，列出指数、分档及两项筛查是否同时符合。输入缺失、数值不合理或单位错误时退出码3，并生成 `out/problems.json`，据此告诉用户需补什么测量。失败后不会保留旧的结果文件。

不向用户索取论文、补充材料、DXA文件或研究数据。方法运行完全离线；已核查材料及其差异见 `references/claims.md`，计算边界见 `references/contract.md`。这是一种筛查分类，不提供体重或握力目标优化，不将分档变化当作干预效果。

报告必须逐字保留：

> 边界: 这是论文定义的可能骨质疏松与可能肌少症联合筛查，筛查不能确诊或排除骨质疏松、肌少症或骨肌减少症，也不能预测个人认知下降、痴呆、骨折或寿命；不能据此开始、停止或调整药物。
