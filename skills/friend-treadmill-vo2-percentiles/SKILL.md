---
name: friend-treadmill-vo2-percentiles
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. Classifies directly measured maximal treadmill CPX oxygen uptake against the
  FRIEND age- and sex-specific reference percentiles. Use for an existing CPX report with VO2max, peak
  RER, test age, sex, and confirmed test eligibility. Reports a printed reference interval without
  interpolation or risk prediction.
---

# 跑台 CPX 最大摄氧量参考百分位

读取既有心肺运动测试报告，使用 Kaminsky 等发表于 Mayo Clinic Proceedings
2015 年论文 Table 3 的 FRIEND 原创参考值。

## 用户命令

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 20 --sex male --protocol treadmill-cpx-maximal --reference-population no-cvd-copd --out out
```

从技能目录执行。`measurements.csv` 为 `marker,value,unit` 三列表格，包含
`vo2max_ml_kg_min`（mL/kg/min）与 `peak_rer`（1）。例如表列男性中位数案例可填写
`VO2max,48.0,mL/kg/min`；RER 必须抄同次报告，不能按示例代填。

## 选择与核实输入

- `--age`：测试时已满的整数周岁，只覆盖 20–79 岁。`--sex` 使用论文分层 `male` 或 `female`。
- `--protocol treadmill-cpx-maximal`：只有确认跑台 CPX 直接测气体交换、达到自主最大努力、没有因异常临床发现提前终止时才填写。自行车、手表和按负荷或时间推算的摄氧量不适用。
- `--reference-population no-cvd-copd`：只有确认测试时无已知冠心病、外周动脉病、心力衰竭或慢阻肺时才填写。未知时请核对，不默认符合。
- 峰值 RER 必须至少 1.00；单凭达到 RER 门槛不能替代对测试方式与完成情况的核实。
- 不接收绝对摄氧量 L/min 或负荷推算的 MET；请从已有报告取直接测量且按体重标准化的值。

论文表已冻结在 `scripts/presets.py`。不得要求用户下载论文、补充表、数据库或提供研究者数据。

## 输出与限制

成功输出中文 `out/report.md` 及 `out/result.json`，包括对应参考组的中位数、相邻百分位与摄氧量界值。
只报告与印出值相等、位于两值之间、低于 P5 或高于 P95；不计算连续百分位、适能年龄、寿命或死亡风险。
这是参考分布查表，不是可模拟干预效果的模型，不提供 `--targets` 或敏感度。
参考人群来自美国，不将结果称为中国人群标准。

缺项、错单位、超范围或不符合条件时退出码为 3，并写 `out/problems.json`；所有数值输出置空。
每份报告以论文卡片开头，并保留以下原句：

边界: 本报告只将符合条件的跑台 CPX 实测摄氧量与美国 FRIEND 年龄、性别参考表比较；不诊断疾病，不预测个人寿命或死亡风险，不制定运动处方，也不能据此开始或停止用药。

来源核查、操作定义及复现范围见 `references/contract.md`、`references/claims.md`。
