---
name: finland-efi
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Recalculates the Finnish 53-item electronic frailty index and research categories from
  reviewed, time-aligned binary EHR deficit states. Use for a person with an item assessment following
  the paper's coding table. Does not extract raw clinical text, diagnose frailty, or predict
  individual event probabilities.
---

# 芬兰电子衰弱指数

用户命令：「用我已经核对的病历条目算芬兰电子衰弱指数。」

先读 [输入合同](references/contract.md) 和 [条目核对表](references/items.md)。
原表细则已经随技能提供，不让用户下载论文、附录、模型或芬兰队列。
用户提供的是自己的条目评估，不是队列统计量。

## 核对输入

- 用首次进入病历系统起三个日历年的同一基线窗口，逐项核对 53 项。
  前 44 项必须有明确的 0/1 评估；其中 10 项来自已核对的文本条件。
  仅第 35–44 项也可使用表中原词 `No problem` 或 `Problem present`。
- 第 45–53 项是化验**缺陷状态**，不是化验原值。按附录阈值及时间规则
  核对后填 0/1。不可用的化验整行省略；不能把漏填、未知或无法解释的值当正常。
  不能用单次正常化验覆盖基线期曾记录的异常。
- 只接受 CSV/TSV，表头 `marker,value,unit`，状态单位 `1`。
  `marker` 用核对表的键或 manifest 的别名。不要直接输入 HbA1c、CRP 等原值。
- 前 44 项任何一项尚未核对，就先补齐对应记录；绝不自动补 0。
  第 11、16 项名称与 ICD 编码疑似错置，保留原表映射，必须按编号和代码核对；
  不凭中文疾病名代填，不能自行“修正”作者的表。
- 年龄须在研究范围内。性别不另加权；血红蛋白、肌酐须预先按原表的性别阈值编码。
- 不将原始病历自由文本交给通用语言模型自动评分并声称复现作者 NLP。
  没有可靠的条目评估时说明尚不能计算。

## 运行

```bash
python3 scripts/personal_report.py --measurements reviewed-items.csv --age 65 --out out
```

读取 `out/report.md` 和 `out/result.json`。退出码 3 时读取 `out/problems.json`，
告诉用户具体哪个条目、单位或年龄需要核对；错误时不保留旧的数值结果。
不要把缺失化验直接列成必须补做的检查。

接受同格式的 `--targets targets.csv`，仅用于已评估且原表标为可重置的条目。
永久诊断及未评估化验不能设目标；分母固定。
`out/levers.json` 给出条目变化的数学敏感度及联合、单项目标情景。
可重置不代表能治疗或应改变；这不是处方、近期效果估计或患者目标建议。

## 报告

中文报告以论文卡片开始，显示预印本状态、缺陷数、可用条目数、0–100 eFI、
研究分档及不可用化验。分档按未舍入指数计算。
不得把 HR/OR/IRR、C-index、模型误差或队列比例当作个人概率。
原样保留：

> 边界：本报告是预印本方法的研究性重算，不是衰弱诊断、个人死亡或发病概率，不复现病历文本提取模型；不能据此开始、停止或调整药物。目标情景只表示同一组条目下的数学变化，不代表干预效果。

研究设计、样本与来源审计见 [claims.md](references/claims.md)。
验证仅涵盖附录逐项编码与程序行为；完整个人算例及 NLP 未复现，始终按 draft 解读。
