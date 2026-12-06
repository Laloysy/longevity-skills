---
name: fried-frailty-phenotype
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Computes the baseline Fried frailty phenotype from unintentional weight loss, two
  exhaustion responses, dominant-hand mean grip strength, BMI, height, usual-pace 15-foot walking
  time, and an already scored short Minnesota activity questionnaire. Use for
  Fried五项衰弱表型、CHS衰弱筛查、握力和步速衰弱分层.
---

# Fried 五项衰弱表型

用户命令：**用我的测量和问卷结果计算 Fried 衰弱表型，说明每项是否满足及总分分层。**

按 Fried 等（2001）CHS **基线**版本计算，不混用 FRAIL 问卷、缺陷累积指数或随访体重规则。

## 所需个人资料

提供 `marker,value,unit` CSV，以及 `--sex male` 或 `--sex female`（也接受男／女）。`--age` 可选，仅提示是否在研究实际65–101岁范围内。未知性别不能推测切点。

| marker | 内容 | unit |
| --- | --- | --- |
| unintentional_weight_loss_over10lb | 过去一年是否非自主减重**超过**10磅，不因节食或运动：是1／否0 | 1 |
| effort_response_code | 过去一周觉得做什么都费力的频度编码 | score |
| get_going_response_code | 过去一周提不起劲开始做事的频度编码 | score |
| bmi_kg_m2 | 当前BMI，保留原记录值 | kg/m^2 |
| height_cm | 站立身高 | cm |
| dominant_grip_mean_kg | 优势手三次最大用力测量的**平均**握力 | kg |
| walk_15ft_time_s | 通常速度步行15英尺（4.572米）的用时 | s |
| minnesota_activity_energy_ratio | 已评分短版明尼苏达问卷的 kcal/周数值，除以参考单位1 kcal/周所得比值 | 1 |

两道疲惫题均使用：0=很少或没有（不足1天），1=有些时候（1–2天），2=中等频度（3–4天），3=大部分时间。不是CES-D总分，也不能用一般“是否疲劳”代替。

活动量输入是有明确参考单位的无量纲比值。例如原报告383 kcal/周，输入值383、单位1；不是把kJ/周或MET分钟的数字照抄进来。须先确认该结果来自论文所用的短版明尼苏达休闲活动问卷，回顾过去两周。没有该结果时，提示补充规范问卷评分结果；本技能没有活动项目的热量权重，不能自行从时长生成，也不能用手环热量、总能量消耗或IPAQ替代。

握力按论文的Jamar手持握力计、优势手三次均值测量，不用最大一次或双手最大值。无法完成步行不能填0秒。身高接受m、mm、in；握力接受g、lb；时间接受min，均由清单中的精确因子转换。

## 执行

在技能目录执行 `python3 scripts/personal_report.py --measurements measurements.csv --sex male --age 75 --out out`。

输出 `out/report.md` 和 `out/result.json`。缺项、错误单位、非整数回答、无对应性别切点或未覆盖的BMI区间会退出3，生成 `out/problems.json` 与中文缺项报告，不输出总分。要求五项所需输入全部齐全，不把缺失项计成0。

报告先放论文卡片，再列各项、总分、分层与适用性。分类是0项、1–2项、3–5项。报告保留基线体重规则的原文差异与验证暂定说明，不输出个人结局风险或干预收益。

不要让用户找论文、附录或公共数据库；已核对的规则冻在 `scripts/presets.py`，来源见 [references/sources.md](references/sources.md)。输入和输出合同见 [references/contract.md](references/contract.md)。不提供目标情景功能：本工具是表型分类，没有改变输入导致结局改善的因果模型。

每份报告保留：

**边界: 本结果仅按 Fried 2001 基线定义计算衰弱表型，不替代临床诊断，不估计个人死亡概率或寿命，也不能据此开始或停止药物。**
