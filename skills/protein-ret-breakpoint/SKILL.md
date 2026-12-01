---
name: protein-ret-breakpoint
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Compares an adult's total daily protein intake divided by body weight with the
  exploratory breakpoint reported for resistance training. Use when a person has a dietary protein
  record and body weight and wants to locate their intake relative to the study; reports uncertainty
  without prescribing supplements or predicting muscle gain.
---

# 抗阻训练总蛋白摄入断点对照

依据 Morton 等，British Journal of Sports Medicine，2018，DOI: 10.1136/bjsports-2017-097608。

用户命令：

> 用我的体重和每日总蛋白摄入记录，对照抗阻训练研究的摄入断点，说明结果和限制。

## 输入与情境

先取得同期实测体重与饮食记录中的**日均总蛋白质**，包含食物和补充剂中的蛋白。蛋白粉产品重量、单次运动后补充量和血液检查的总蛋白都不能代替。只有食物名称而没有营养素合计时，不凭印象推算；先补齐可追溯的总摄入记录。

测量文件 CSV/TSV 表头为 `marker,value,unit`：

| marker | 含义 | 单位 |
|---|---|---|
| weight_kg | 同期体重 | kg；可精确换算 g、lb |
| total_protein_g_d | 食物和补充剂所含蛋白的日均总量 | g/d |

别名行必须写单位；单位已编码的规范键缺单位时按键名读取。范围仅用于排错，见清单。

`--age` 是必填年龄（岁），仅供成人范围检查。`--sex` 可选，不改变合并断点。

`--study-context eligible` 必须有用户提供的事实支持：健康成人、未限制能量、已进行至少 6 周抗阻训练且每周至少 2 次。不能默认满足。若不满足传 `outside`，未确认传 `unknown`；脚本返回结构化问题。此声明不是医学健康评估，不将减脂限能量、患病治疗、虚弱/肌少症患者或无抗阻训练情境套入研究。

## 执行

在本技能目录运行：

```bash
python3 scripts/personal_report.py --measurements /path/to/measurements.csv --age 40 --study-context eligible --out out
```

年龄示值必须替换为真实年龄。缺失、非数值、错单位、范围错误或情境不明，退出码为 3，写 `out/problems.json` 和含论文卡片的说明报告；不补零。

有**用户主动指定**的情景摄入量或体重时，加 `--targets /path/to/targets.csv`，列与测量表相同，可只写一个输入。不要自行把论文断点设为用户目标，不要计算建议补充多少克。`out/levers.json` 给出当前比值的数学敏感度、各输入单独变化及合并情景；不预测增肌效果。

## 输出

- `out/report.md`：中文论文卡片、个人归一化摄入量、与断点的有符号差、断点位置及边界。
- `out/result.json`：三个声明的读出；错误时全部为 null。
- `out/levers.json`：敏感度与可选用户情景；输入错误时不保留旧结果。

仅在论文断点分析报告的摄入范围内比较低于、等于或高于点估计。范围外保留算术比值和距离，标注“不作研究分档”。断点的置信区间是研究估计不确定性，不能作为个人推荐区间、缺乏阈值或安全上限。年龄元回归和训练状态元回归不能用作个人增肌修正系数。

这是验证中的实现：核对常数不等于复现论文算例。详见 [产品合同](references/contract.md) 与 [材料核对](references/claims.md)。

全文和九份附件由技能作者核对，运行离线。禁止向用户索取论文、补充表、GraphPad/Stata 数据或作者代码。

每份报告必须原样保留：

> 边界: 本报告只比较总蛋白摄入与健康、未限制能量且进行抗阻训练的成人研究中的探索性断点，不是个人蛋白需要量、缺乏诊断、安全上限或增肌与延寿预测；不提供补充剂或药物剂量，不能据此开始或停用药物。
