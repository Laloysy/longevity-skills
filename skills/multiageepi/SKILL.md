---
name: multiageepi
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Calculates the MultiAgeEpi multidimensional aging score from a person's processed blood
  DNA methylation beta values using the published CpG weights. Use when a person provides EPIC
  methylation data and asks for MultiAgeEpi or a multidimensional epigenetic aging readout. Reports a
  unitless score in Chinese, not an age in years.
---

# MultiAgeEpi

用 Vetter 等（medRxiv，2026）补充表30的权重计算一个人的 MultiAgeEpi 原始评分。
预印本，未经同行评审；缺少可复现的个人输入与输出配对示例，当前为暂定实现。

## 用户命令

“用我的血液甲基化β值算 MultiAgeEpi，告诉我这个分数代表什么。”

## 需要什么

用户只提供自己的血液 Illumina MethylationEPIC v1/v2 **已完成质量控制和标准化**的β值。
必须包含表30中的全部309个位点；名单和系数已冻结在 `data/table30_weights.csv`。
不要向用户索要论文、补充表、BASE-II数据、GEO数据或模型权重。

测量文件为 CSV/TSV，列为 `item,value,unit`，每行一个位点。`item` 可用
原始 CpG ID，例如 `cg00031779`；`unit` 填 `1` 表示0–1比例，或 `%` 表示
0–100百分比（乘0.01）。使用带量名的规范键 `cg00031779_beta` 时可省略单位。
不得把M值、原始探针强度或未注明单位的百分数当作β值。
IDAT、PDF、Excel必须先由数据提供方导出上述表格；本技能不做芯片预处理。
EPIC v2探针应先由实验室整理为每个CpG一个β值，不自行合并重复探针。

## 运行

```bash
python3 scripts/personal_report.py --measurements methylation.csv --out out
```

可选 `--age 70 --sex female`（性别取 `male` 或 `female`），仅显示背景，不进入模型。
不提供 `--targets`：CpG不是论文验证过的个人行为目标，系数也不是改变该位点的因果效应。

成功写出 `out/report.md` 与 `out/result.json`。缺位点、错误单位、越界值、非有限值、
冲突重复值或文件无法读取时退出3，写 `out/problems.json`；结果值为null，不补零。
文件可以包含额外CpG，报告会说明未使用的行数。

## 报告约束

报告为中文，标题后先放论文卡片。只解释无单位的原始MultiAgeEpi评分，不换成年龄、
不减实足年龄、不输出器官年龄、正常/异常分档、百分位或个人疾病/死亡风险。
不把线性预测值裁剪到0–1，不套用队列统计分析中的z标准化。
不同批次、预处理及人群的结果不能直接解释为衰老改善。
不得给药物剂量或开始、停止用药的建议。

每份报告保留：

> 边界: 预印本，未经同行评审。MultiAgeEpi是研究性甲基化评分，不是年龄（岁）、诊断或个人患病与死亡概率；不能据此开始、停止或调整药物，也不能据此判断干预效果。

实现范围见 [contract.md](references/contract.md)，材料核查见
[sources.md](references/sources.md)，研究解释见 [claims.md](references/claims.md)。
