---
name: prevent-cvd-risk
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. Estimates the AHA PREVENT 10-year and 30-year risk of total cardiovascular
  disease, atherosclerotic cardiovascular disease and heart failure from age, sex, cholesterol, blood
  pressure, treatment, diabetes, smoking, eGFR and BMI, optionally with urine albumin-to-creatinine
  ratio, in adults aged 30–79 without known cardiovascular disease. Use for PREVENT、AHA
  心血管风险、心衰风险、三十年心血管风险 and user-specified target scenarios.
---

# PREVENT 心血管风险

用户命令：「用我的血压、血脂、血糖状态、肾功能、BMI 和吸烟情况算 PREVENT 十年和三十年心血管病风险，并比较我填写的目标。」

适用于 30–79 岁、没有已知心血管病（冠心病、卒中、心力衰竭等）的成年人。先确认年龄、模型性别（male/female）和有没有已知心血管病；不确定时先问清，不默认「没有」。

测量文件 CSV/TSV 表头为 `marker,value,unit`：

| marker | 含义 | unit | 必填 |
|---|---|---|---|
| tc_mmol_l | 总胆固醇 | mmol/L（也收 mg/dL） | 是 |
| hdl_mmol_l | HDL 胆固醇 | mmol/L（也收 mg/dL） | 是 |
| sbp_mmhg | 收缩压 | mmHg | 是 |
| bmi_kg_m2 | 体重指数 | kg/m2 | 是 |
| egfr_ml_min_1_73m2 | 估算肾小球滤过率 | mL/min/1.73m² | 是 |
| smoker | 当前吸烟 1，否 0 | 1 | 是 |
| diabetes | 糖尿病 1，没有 0 | 1 | 是 |
| bp_treated | 正在服用降压药 1，否 0 | 1 | 是 |
| statin | 正在服用他汀 1，否 0 | 1 | 是 |
| uacr_mg_g | 尿白蛋白/肌酐比 | mg/g（也收 mg/mmol） | 否 |

eGFR 填已测得的值；只有肌酐时先用 `ckd-epi-2021-egfr` 算出 `egfr_cr` 再填，本技能不从肌酐计算 eGFR。填了 UACR 就改用加 UACR 的方程。各项允许范围照补充表 S12 印出的范围，超出时退出 3，不外推。是否用药、糖尿病、吸烟未知时不能填 0。中文化验单别名和单位换算见 `skill.json`。

执行（参数替换为用户数据）：

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 50 --sex female --prior-cvd no --out out
```

目标文件用相同表头，只填想比较的收缩压、总胆固醇、HDL、吸烟、BMI 或 UACR，加 `--targets targets.csv`；不生成默认目标。年龄、性别、降压药、他汀、糖尿病和 eGFR 不能作为目标。成功时输出 `report.md`、`result.json` 和 `levers.json`，退出 0；缺项、单位错误、超出范围或已有心血管病时退出 3，输出 `problems.json`、不含风险值的 `result.json` 和报告。

所有系数已冻结在 `scripts/presets.py`，不需要用户提供论文或附件。报告从论文卡片开始，使用中文，并原样保留：

> 边界：方程在美国 30–79 岁、没有已知心血管病的成年人中推导和验证，仅适用于这一年龄段且没有已知心血管病的人，用于其他国家人群时可能偏高或偏低；这是 PREVENT 简化方程对十年和三十年首次心血管病、动脉粥样硬化性心血管病和心力衰竭的模型估计，不是诊断，也不预测个人寿命；目标情景只是模型里的数字变化，不代表干预效果，不能据此开始、停用或调整任何药物。

报告只陈述模型估计，不给剂量、不建议开始或停用药物、不给个人治疗阈值。PREVENT 与汇集队列方程（PCE）、SCORE2、China-PAR 是不同模型，不能互换。

## 出处与验证

论文：Khan SS 等，Circulation 2024;149:430–449，doi 10.1161/CIRCULATIONAHA.123.067626。系数逐字取自 PMC 作者稿（PMC10910659）补充表 `Supplemental_Tables.xlsx` 的 Table S12A（基础方程十年）、S12F（基础方程三十年）、S12B（加 UACR 十年）、S12G（加 UACR 三十年）下半部 “Beta coefficients for simplified PREVENT Equations” 表；每个系数所在的工作表、行和列记在 `scripts/presets.py` 的 `SOURCE_ROWS`、`SOURCE_COLUMNS`。这些数与 R 包 preventr 0.12.2（`R/sysdata.rda`）逐个相同。

验证：复现 S12A/B/F/G 印出的示例风险和附录 4 表 S25 的逐项计算（`tests/test_manifest.py`）；32 个合成人（不是真人）与 preventr 0.12.2 `estimate_risk()` 的 3 位小数输出和其内部不取整输出逐项比对（`tests/preventr_comparison.csv`、`tests/test_validation.py`，生成脚本 `tests/preventr_reference.R`）。

未实现：加 HbA1c 的方程和全部附加项方程（HbA1c 系数 2026-10-14 有勘误 doi 10.1161/CIR.0000000000001491，勘误后的补充表在期刊网站，未能取得）；加社会剥夺指数（SDI，按美国邮编给出的地区指数）的方程；冠心病、卒中两个分结局。论文用于推导的完整竞争风险模型未公开，补充表给的是对它的回归近似（R² ≥ 0.97）。方法、出处和容差见 [合同](references/contract.md) 与 [核查记录](references/claims.md)。
