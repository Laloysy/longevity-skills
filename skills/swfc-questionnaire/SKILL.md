---
name: swfc-questionnaire
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional.
  汇总SWFC英文原问卷的29项回答，输出找词困难逐项分数和原始总分。当用户已有SWFC问卷回答、希望整理找词困难自评或核对计分时使用；明确预印本及版本差异，不将总分转成认知疾病风险。
---

# SWFC 找词困难自评计分

用户命令：`用我的SWFC英文问卷回答计算总分。`

使用 El-Khaldi 等（2026）medRxiv v1，DOI `10.64898/2026.09.11.26362870`。
先阅读 [合同](references/contract.md) 中的版本限制。

1. 确认回答来自正文Table 2的英文原问卷，作答框架为与10年前相比的当前经历频率。完整题文由助手从 [原文](https://www.medrxiv.org/content/10.64898/2026.09.11.26362870v1.full) 核对；不要把中文题意提示当作经验证的中文量表。
2. 用户只提供自己的29项回答。按原文编码为0从不、1很少、2有时、3经常、4非常经常、5总是；不得推断、补零或合并项目。第27项必须对应英文版的被他人冷落，不能代入法语补表重复的题目。若答卷版本不清楚，先核对版本再运行。
3. 使用 [空白输入表](references/blank-answers.csv)，表头为 `marker,value,unit`，键为 `q01_score` 至 `q29_score`，单位 `1`；空格保留为缺答，不写模拟回答。年龄和性别可省略，不影响总分。
4. 在技能目录运行：

```bash
python3 scripts/personal_report.py --measurements answers.csv --out out
```

成功时读取 `out/report.md` 与 `out/result.json`。缺项、错单位、非整数或超范围时退出3，读取 `out/problems.json` 告知用户需要补答或更正的项目；不报告总分。

公开资料由助手核对，不要求用户提供论文PDF、补充表、PREVENT-AD研究资料或研究者账号。计分完全离线，只用标准库。完整题文不随技能重印，原文链接和题号摘要保存在清单及参考文档中。

报告保留论文卡片、预印本说明、英文版本说明及边界句。没有诊断阈值、因子标准化参数或纵向预测方程；不计算百分位、认知疾病概率，也不提供目标模拟或药物剂量。

边界: 本报告仅汇总自报找词困难，不能诊断或排除轻度认知障碍、痴呆或阿尔茨海默病，不能预测个人发病风险，也不能据此开始、停用或调整药物。
