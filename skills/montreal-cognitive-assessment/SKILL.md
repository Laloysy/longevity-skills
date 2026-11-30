---
name: montreal-cognitive-assessment
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. Computes original full Montreal Cognitive Assessment (MoCA) totals from
  professionally scored task results, applies the education correction, and compares the adjusted
  score with the original screening cutoff. Use for MoCA scoring or interpreting a completed cognitive
  screening record. Produces a Chinese report and structured results.
---

# 蒙特利尔认知评估计分

用户命令：`用我已完成专业施测的MoCA分项得分和受教育年数，计算校正总分并生成中文筛查报告。`

限于 Nasreddine 等 2005 年原版完整 30 分制 MoCA。接收施测者已判定的十三项分数，不接收待判分的绘图、回忆内容、原始正确次数或单个总分；不代答，也不从总分倒推分项。不是自测工具。中文字段简称不构成经过验证的中文版量表；Basic、Blind、电话版及其他改编版不适用。

## 输入和执行

整理用户记录为 `marker,value,unit` CSV。分数单位 `score`，受教育年数单位 `a`（也接受 `year`、年）。

| marker | 已判分任务或信息 | 接收范围 |
| --- | --- | --- |
| trail_making_score | 交替连线 | 0–1 整数 |
| cube_copy_score | 立方体复制 | 0–1 整数 |
| clock_drawing_score | 画钟 | 0–3 整数 |
| naming_score | 命名 | 0–3 整数 |
| digits_forward_score | 数字顺背 | 0–1 整数 |
| digits_backward_score | 数字倒背 | 0–1 整数 |
| vigilance_score | 持续注意 | 0–1 整数 |
| serial_subtraction_score | 连续减法 | 0–3 整数 |
| sentence_repetition_score | 句子复述 | 0–2 整数 |
| verbal_fluency_score | 词语流畅性 | 0–1 整数 |
| abstraction_score | 抽象 | 0–2 整数 |
| delayed_recall_score | 延迟回忆 | 0–5 整数 |
| orientation_score | 定向 | 0–6 整数 |
| education_years | 实际受教育年数 | 0–40 年，可含小数 |

不重复计词语流畅性，不把学习试次另计分。教育年数不能缺省为零；分项均为教育校正前得分。教育范围仅用于防误填。

```bash
python3 scripts/personal_report.py --measurements measurements.csv --out out
```

可选 `--age` 和 `--sex` 只记录输入上下文、不参与计分；年龄接受成人 18–120 岁（输入防错范围，不是论文验证范围），性别接受男、女、其他、未知及对应英文。

正常运行写 `out/report.md`、`out/result.json`。缺项、错单位、超范围、非整数或文件错误时退出 3，写 `out/problems.json` 与含论文卡片的错误报告，清除旧结果。根据 problems 的具体字段请用户核实原始施测记录，不能填零或凭印象补分。

## 输出规则

报告开头保留论文卡片，再报告原始总分、实际教育加分、校正总分和筛查切点结果。教育年数不超过 12、且原始总分低于 30 时加 1 分；校正总分低于 26 为原文切点下的筛查阳性。达到切点不排除疾病，不能从分数判断轻中重程度或具体认知域损害。分项表只用于核对输入。

原研究是加拿大老年人的英法语验证；不把人群检出率转为个人患病概率。需要实际施测时，应由相应专业人员使用适合该人的正式版本，不能把本字段表当量表发放。

每份报告保留以下边界句：

> 边界: MoCA 是认知筛查而不是诊断；低于切点不能确诊轻度认知障碍或阿尔茨海默病，达到切点也不能排除问题；不能据此判断衰老速度、个人寿命，或开始、停用、调整药物。

运行全程离线，不向用户索取论文、补充表、量表材料或代码。筛查计分不提供 `--targets` 或敏感度模型，不能把练习后得分提高当作干预效果。

来源和研究边界见 [references/claims.md](references/claims.md)，输入合同及验证范围见 [references/contract.md](references/contract.md)。
