---
name: nut-intake-risk-lookup
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. 按习惯性每日坚果摄入克数查询 Aune 等发表于 BMC
  Medicine（2016）的离散剂量反应表，返回人群相对风险及置信区间。适用于询问自己的坚果摄入量在该研究中对应什么结果；非表点只展示相邻原表行，不能作为个人绝对风险或摄入建议。
---

# 坚果摄入量与人群风险查表

用户命令：

> 用我的日均坚果摄入记录和年龄，查询这篇研究的相对风险表。

用户只需提供习惯性平均每日可食坚果克数及年龄。含树坚果、巴西坚果、花生；花生酱不替代总坚果克数。可选性别只作上下文。数据类型为日常饮食记录，不需化验或组学。不要要求用户提供论文、补充表、队列数据或分析代码；表格已经随技能冻结。

从本技能目录运行：

```bash
python3 scripts/personal_report.py --measurements intake.csv --age 50 --out out
```

`intake.csv` 列为 `marker,value,unit`，项目用 `nut_intake_g_d` 或清单中的中英文别名，单位 `g/d`。如用户提供频次、每份克数或每周总量，先明确其自报含义，算出习惯性平均 g/d；不能猜“一把”的重量。0–500 g/d 仅为输入质量范围；18–120 岁仅为成人使用和输入质量门槛，不表示论文在整个范围都经过验证。

默认结局 `--endpoint all_cause_mortality`。其他选项：

| 参数 | 结局 |
|---|---|
| chd_combined / chd_incidence / chd_mortality | 冠心病：发病与死亡合并 / 发病 / 死亡 |
| stroke_combined / stroke_incidence / stroke_mortality | 卒中：发病与死亡合并 / 发病 / 死亡 |
| cvd_combined / cvd_incidence / cvd_mortality | 心血管病：发病与死亡合并 / 发病 / 死亡 |
| cancer_mortality | 总癌症：正文方法按发病或死亡纳入，S15 表题写 mortality；参数名沿用 cancer_mortality，不能当作单纯癌症死亡或癌症发病结果 |
| respiratory_mortality | 呼吸系统疾病死亡 |
| diabetes_mortality | 糖尿病死亡 |
| neurodegenerative_mortality | 神经退行性疾病死亡 |

原表点为 0、5、10、15、20、25、28 g/d。只有精确命中有值的单元格才输出该点 RR；0 是参照，未印置信区间。点间显示左右相邻原表行，不取整、不插值；空格和破折号保持未报告，超过表范围不外推。左右表值不能解释成当前输入的风险区间。

`--targets target.csv` 接受同样格式的用户自定情景。`out/levers.json` 包含当前及情景查表结果、单输入情景，以及双方均命中表点时的 RR 之差。局部敏感度是 null：论文未提供连续曲线的系数，不能制造导数。表值差不是饮食改变后的个人获益，不能生成推荐目标。

结果文件：`out/report.md`、`out/result.json`、`out/levers.json`。缺项、未知项目、错误单位或超出输入质控范围时退出 3，写 `out/problems.json`，保留含论文卡片和边界的错误报告，删除旧的数值结果。

必须保留来源冲突说明：S14/S15 标题印有 **peanuts**，但正文分别引用它们解释总坚果非线性曲线。本实现依正文引用关系解读为总坚果表，并以图 4b 与独立花生图 S41 对照；这不是作者确认的更正。不要宣称已经复现样条或已经解决原文标注错误。完整核查记录见 [contract.md](references/contract.md) 和 [claims.md](references/claims.md)。

每份报告以论文卡片开始，保留以下边界，不提供摄入量建议或用药启停建议：

> 边界: 这是前瞻性人群研究的观察性关联查表，不是个人患病或死亡概率、寿命预测或因果获益；相邻摄入点的表值不是你所在位置的估计，也不是风险上下界。不据此推荐摄入量，不能据此开始或停止药物。
