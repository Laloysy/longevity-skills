---
name: score2-op-risk
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. Estimates ten-year fatal and non-fatal cardiovascular event risk with the
  sex-specific SCORE2-OP equations and four geographical calibrations. Use for adults aged 70–89 with
  no prior coronary heart disease, stroke or peripheral artery disease who provide blood pressure,
  total and HDL cholesterol, smoking and diabetes history. Supports user-specified blood-pressure and
  lipid targets. Reports the unresolved discrepancy between the printed rescaling table and worked
  examples, and does not infer treatment benefit.
---

# SCORE2-OP 十年心血管事件风险

用户命令：`用 SCORE2-OP 按我的年龄、性别、血压、血脂和病史，估算所在地区的十年心血管风险。`

接收 70–89 岁者自己的测量表和明确病史。模型目标为首次非致死性心肌梗死、
非致死性卒中或心血管死亡。现有冠心病、卒中或外周动脉病时不计算。
糖尿病可以进入原论文方程；不能把缺失糖尿病史填成“无”。

测量表使用 `marker,value,unit` 三列：

```csv
marker,value,unit
收缩压,140,mmHg
总胆固醇,5.5,mmol/L
HDL-C,1.3,mmol/L
```

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 75 --sex female --smoker yes --diabetes no --prior-cvd no --region low --out out
```

`--sex` 为 male/female（也接受男/女）。三个病史参数必须明确 yes/no（也接受是/否）。
地区参数必须明确 low、moderate、high 或 very_high，按 [地区表](references/regions.md)
的 2021 年原论文分组选择。它不是个人风险等级；不要默认英国、欧洲或中国，也不能按族裔选择。
中国不在该原始分组内，不应给中国居民强配某组并当成当地校准预测。

化验支持 mmol/L 与 mg/dL，血压支持 mmHg 与 kPa，换算通过清单进行。
目标表与测量表格式相同，可只填要替换的收缩压、总胆固醇或 HDL-C：
加 `--targets targets.csv` 即输出单项和合并情景；不自动设定目标。
年龄、性别、病史及地区不能作为目标。不要把模型关联变化称为戒烟或降脂的因果获益。

`out/report.md` 是以论文卡片开头的中文报告；`out/result.json` 是机器结果；
`out/levers.json` 含当前值敏感度与目标变化。缺项、错单位、超范围或不适用时退出 3，
输出 `out/problems.json`，不留旧的结果文件。

所有系数已冻结在 `scripts/presets.py`。禁止向用户索要论文、补充文件、训练数据或地区死亡率。
原始文件只用于核对，不打包全文。来源与差异见 [合同](references/contract.md)
和 [证据核对](references/claims.md)。

报告须说明：使用表 1 的地区参数已复现正式图形摘要的男女四地区八个值。
补充方法表 3 的另两例使用不同校准参数，仍存在未解决的不一致；不能称所有印刷示例都已复现。
不计算五年风险、含心衰住院的次要结局、置信区间、寿命或药物获益。

每份报告必须保留：

> 边界：这是历史人群方程的模型估计，不是诊断、个人寿命或治疗获益预测；目标值变化仅是模型情景，不能据此开始、停止或调整药物。地区校准不能按族裔选择，也未对中国人群重新校准。
