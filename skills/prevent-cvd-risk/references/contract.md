# 合同：PREVENT 简化方程

## 用户提供什么、技能自己取什么、报告能说什么

- 用户提供：年龄（30–79 岁）、模型性别、是否已有心血管病，以及总胆固醇、HDL 胆固醇、收缩压、BMI、eGFR、当前吸烟、糖尿病、是否服降压药、是否服他汀；可选尿白蛋白/肌酐比（UACR）。
- 技能自己取：冻结在 `scripts/presets.py` 的系数。不联网、不读论文附件、不从肌酐算 eGFR。
- 报告能说：十年和三十年全部心血管病、动脉粥样硬化性心血管病（ASCVD）、心力衰竭的模型估计风险；用户填写目标时的模型差。不说诊断、个人寿命、治疗获益，不给剂量或药物启停建议。

## 方程

补充表 S12 每张工作表的下半部是 “Beta coefficients for simplified PREVENT Equations (regression of log-odds of the risk from the full PREVENT model on risk factors)”。即：论文先用竞争风险模型算出风险，再对风险的对数几率做线性回归，得到可公开使用的简化方程（十年 R² 0.9987–0.9997，三十年 0.976–0.9945，见各表末行）。本技能只实现这些简化方程。

对每个性别 s、结局 o（全部心血管病、ASCVD、心力衰竭）、时间 h（10、30 年）和方程 m（基础、加 UACR）：

`logodds = Σ β[m,h,o,s][k] × x[k]`，`risk = exp(logodds) / (1 + exp(logodds))`

派生变量 x 照各表上半部 “Intermediate calculations” 的公式：

| 项 | 公式 |
|---|---|
| age | (年龄 − 55)/10；三十年方程另有 age² |
| non_hdl_c | (TC − HDL) mmol/L − 3.5 |
| hdl_c | (HDL mmol/L − 1.3)/0.3 |
| sbp_lt_110 / sbp_gte_110 | (min(SBP,110) − 110)/20；(max(SBP,110) − 130)/20 |
| bmi_lt_30 / bmi_gte_30 | (min(BMI,30) − 25)/5；(max(BMI,30) − 30)/5（只在心力衰竭方程中非零） |
| egfr_lt_60 / egfr_gte_60 | (min(eGFR,60) − 60)/−15；(max(eGFR,60) − 90)/−15 |
| dm、smoking、bp_tx、statin | 0/1 |
| bp_tx_sbp_gte_110、statin_non_hdl_c | 治疗与对应项的乘积 |
| age_× | age 与 non_hdl_c、hdl_c、sbp_gte_110、dm、smoking、bmi_gte_30、egfr_lt_60 的乘积 |
| ln_uacr、missing_uacr | ln(UACR mg/g)；有 UACR 时 missing_uacr = 0（只在加 UACR 方程中） |
| constant | 1 |

心力衰竭方程没有胆固醇和他汀项，表中为空，按 0 处理；ASCVD 和全部心血管病方程没有 BMI 项。

胆固醇换算：各表脚注 “Cholesterol (TC, HDL and calculated non-HDL-C) is converted to mmol/L from mg/dl by multiplying by 0.02586”。技能以 mmol/L 读入，mg/dL 乘 0.02586，与论文完全相同；`molar_mass` 386.65 只用于仓库的单位一致性检查（0.02586 与 1/38.665 相差 0.02%）。

UACR 换算：mg/mmol 乘 8.84 得 mg/g（肌酐摩尔质量 113.12 g/mol；与本库 `ckd-epi-2021-egfr` 一致）。

方程选择：测量表有 UACR 就用加 UACR 的方程，否则用基础方程。与 preventr 0.12.2 只给 UACR 时的自动选择相同。

## 系数出处

逐字从 PMC 作者稿补充表 `NIHMS1953934-supplement-Supplemental_Tables.xlsx`（sha256 见 `sources.json`）程序读取，未手抄：

| 方程 | 工作表 | 系数行 | 列 |
|---|---|---|---|
| 基础，十年 | Table S12A Base 10yr | 47–69 | C–H（全部心血管病女/男、ASCVD 女/男、心力衰竭女/男） |
| 基础，三十年 | Table S12F Base 30yr | 48–71 | 同上 |
| 加 UACR，十年 | Table S12B ACR 10yr | 49–73 | 同上 |
| 加 UACR，三十年 | Table S12G ACR 30yr | 50–75 | 同上 |

每一项的行号在 `presets.py` 的 `SOURCE_ROWS`。读出的 4 × 6 组系数与 preventr 0.12.2 `R/sysdata.rda` 中 `base_10yr`、`base_30yr`、`uacr_10yr`、`uacr_30yr` 的对应列逐个完全相等（浮点相等，无一例外）。

已知印刷问题：附录 4 表 S24 女性全部心血管病的 age × HDL 项写成 “HDL × 0.02586 × 0.02586”，同一附录表 S25 的逐项计算和 Excel 表都只乘一次 0.02586；本技能按一次换算，S25 的结果因此可复现。部分工作表的 age × HDL 项标签写作 “per 1 mml/L”，公式行写的是 /0.3，preventr 0.12.0 的更新说明也记录了这一标签笔误，不影响数值。

## 允许范围

照各 S12 工作表 “Allowable range” 列：年龄 30–79 岁、TC 130–320 mg/dL、HDL 20–100 mg/dL、SBP 90–200 mmHg、BMI 18.5 到小于 40 kg/m²、eGFR 15–150 mL/min/1.73m²、UACR 0.1–25000 mg/g。超出时退出 3，不外推。HDL 上限在 mmol/L 下写成 2.5861（2.586 加 0.0001），只为让恰好 100 mg/dL 的输入在浮点换算后不被误拒。preventr 把 SBP 上限设为 180、eGFR 上限 140、BMI 上限 39.9，比论文更严；本技能照论文印出的范围。三十年风险在 60 岁及以上时报告另附一句说明（论文局限性一节写到以年龄为时间尺度建模可能高估三十年风险；preventr 对 59 岁以上给出提示）。

## 验证与容差

1. `tests/test_manifest.py::test_printed_s12_examples`：S12A、S12F、S12B、S12G 的 Risk 行。表格显示两位小数百分比，容差 0.005 个百分点；同一单元格存储的完整数值另按 1e-9 核对，实际差在 1e-15 量级。
2. `tests/test_manifest.py::test_printed_s12a_log_odds`：S12A 的 log-Odds 行，1e-9。
3. `tests/test_manifest.py::test_printed_appendix4_table_s25`：附录 4 表 S25 印出 Sum −1.75961、Risk 0.146839 = 14.7%，按印出的位数取半个末位作容差。
4. `tests/test_validation.py`：32 个合成人（不是真人，覆盖 30 和 79 岁、两性、SBP <110 与 ≥110、BMI <30 与 ≥30、eGFR <60 与 ≥60、治疗和吸烟各状态、有无 UACR），对每个人的 6 个风险输出：取 3 位小数（preventr 的进位规则）后与 `preventr::estimate_risk()` 的输出完全相同；与 preventr 内部不取整计算的最大绝对差 5.6e-16。生成脚本 `tests/preventr_reference.R`。

## 未实现

- 加 HbA1c 的方程（S12C、S12H）和全部附加项方程（S12E、S12J）：2026-10-14 勘误（doi 10.1161/CIR.0000000000001491）更正了 HbA1c 系数，更正后的补充表只在期刊网站，网站返回浏览器验证页，未能读取；PMC 这份补充表是更正前的版本。
- 加社会剥夺指数（SDI）的方程（S12D、S12I）：SDI 是按美国邮编（ZCTA）给出的地区十分位，不是个人测量，美国以外没有对应值。
- 冠心病、卒中两个分结局（S12 各表 I–L 列）：任务范围只含全部心血管病、ASCVD 和心力衰竭。
- 论文用于推导的完整竞争风险模型（基线风险和相对风险）未公开，正文写 STATA 代码可向作者索取。
