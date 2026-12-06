---
name: grip-strength-mortality-contrast
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. Computes sex-specific all-cause mortality hazard-ratio contrasts from bilateral
  mean handgrip strength and a user-selected comparator using the published continuous Cox
  association. Use for 握力差异、握力与死亡关联 or a grip-strength target scenario in adults aged 40–69; reports
  Chinese results and coefficient confidence intervals without estimating absolute mortality or
  training benefits.
---

# 握力差异与全因死亡关联

用户命令：用我的双手平均握力、年龄和性别，与我指定的参照握力比较全因死亡关联；若我提供目标，也计算目标情景。

收集 `marker,value,unit` CSV，必填 `mean_grip_kg`（左右手测量值的算术平均）与 `reference_grip_kg`（用户明确指定的参照值）。支持 kg、g、lb；按显示单位录入。不要把单手或最大值当成平均值。若只有左右手测量，先算两者平均；若测量定义不清楚，先澄清。不要自动选参照值。

运行 `python3 scripts/personal_report.py --measurements measurements.csv --age 55 --sex female --out out`。示例年龄和性别须替换为实际资料。`--sex` 支持 female/女/0 和 male/男/1。年龄须在40–69岁，作为适用范围检查，不改变跨年龄系数。

用户已指定目标时，加 `--targets targets.csv`，同样的表头，仅允许 `mean_grip_kg` 一行。参照值固定，目标可以高于或低于当前值，不自动推荐训练目标。

输出 `report.md`、`result.json`、`levers.json`。有缺项、错误单位、超范围、重复或未知指标时，退出3并写 `problems.json`；补齐后重跑，不用零值补缺项。模型只用标准库，离线运行，不向用户要论文、补充表、UK Biobank数据或代码仓库。

保留论文卡片、比较方向、测量定义、目标情景的非因果说明及适用范围。主输出是全因死亡的关联性HR，不能将其表述成疾病发生概率、寿命、诊断、年龄专属风险或完整office-based risk score。复现对象是图1的5 kg对比，其他差值是按其连续Cox模型的代数换算。

每份报告原样保留：

边界: 这是观察性队列的握力差异关联换算，不是个人死亡概率、寿命预测或训练收益；置信区间不是个人预测区间，不能据此开始或停止用药。

计算和来源见 [references/contract.md](references/contract.md) 与 [references/claims.md](references/claims.md)。
