---
name: kfre-four-variable
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. 根据年龄、性别、eGFR 和尿白蛋白/肌酐比计算四变量 KFRE
  的两年及五年肾衰竭风险，按明确指定的北美或非北美地区使用论文首选方程。适用于询问慢性肾病进展、肾衰风险或目标化验值情景的成人。
---

# 四变量肾衰竭风险方程

使用 Tangri 等，JAMA 2016，doi:10.1001/jama.2015.18202，补充 eAppendix 2 第9页加粗的首选四变量方程。见 [产品合同](references/contract.md) 和 [来源核查](references/claims.md)。

用户命令（年龄等参数替换为实际信息）：

```bash
python3 scripts/personal_report.py --measurements labs.csv --age 70 --sex male --region non-north-america --ckd-confirmed yes --kidney-replacement no --egfr-method ckd-epi-2009 --out out
```

输入表为 `marker,value,unit`，包含 eGFR（mL/min/1.73m2）和未经取对数的 UACR（mg/g 或 mg/mmol）。别名、换算、合理范围见 `skill.json`。不要用尿白蛋白浓度、尿总蛋白/肌酐比、试纸结果或肌酐直接替代。

必须核实已有慢性肾病、尚未透析或肾移植，且 eGFR 小于60。单次低 eGFR 不能确认慢性肾病。年龄接受18–110岁，这是实现的合理性检查范围，不是论文完整验证年龄区间。急性肾损伤及急性变化不应套用该慢性病方程。

必须明确选择 `--region north-america` 或 `non-north-america`；北美使用原始基线，非北美使用地区校准基线。不得根据中文、族裔或姓氏推断地区，不得选择风险较低的版本来美化结果。非北美校准不能写成中国专属验证。

研究使用 CKD-EPI 2009 肌酐 eGFR。本实现要求核实方法后传入 `--egfr-method ckd-epi-2009`；其他方法或方法不明返回问题清单。不能将现有 CKD-EPI 2021 技能的输出自动标成2009。程序不从肌酐重算 eGFR。

可加 `--targets targets.csv`，表头与测量表相同，允许只提供 eGFR 或 UACR 的目标；年龄、性别和地区固定。目标也必须在适用范围内。`levers.json` 包含当前估计、各输入敏感度、单项目标及全部目标情景，不能解释为干预收益或直接开出化验目标。

成功产生中文 `out/report.md`、`out/result.json`、`out/levers.json`。缺项、错单位、超范围或人群不适用时退出码为3，写 `out/problems.json`，报告以论文卡片开头，不保留旧计算结果。只向用户索取个人信息，不索取论文、补充表、队列数据或软件仓库；计算完全离线。

本技能仅实现四变量首选版本；六变量、八变量、pooled 版本以及北美重新校准的比较版本不在此产品范围内。所有这些方程均已在附录核查，未实现不等于未发表。

每份报告保留原句：

> 边界: 这是慢性肾病人群风险方程的估计，不是诊断、个人结局保证或治疗建议；未计入死亡的竞争风险，不能据此开始、停用或调整药物，也不能据此决定透析或移植。
