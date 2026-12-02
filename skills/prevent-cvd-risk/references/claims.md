# 证据与材料核查

- 研究设计：美国 25 个数据集的个体资料（推导 3,281,919 人，1992–2017 年）按数据集分析后荟萃合并，模型按性别分别建立、不含种族、以年龄为时间尺度并校正非心血管死亡的竞争风险；另在 21 个数据集 3,330,085 人中外部验证。原创风险模型研究，不是随机试验或综述。evidence 记为 cohort。
- 物种：人（human）。没有动物或细胞实验。
- 年份：Circulation 2024;149(6):430–449（2023-11-10 在线发表），按卷期年记 2024。
- 资助与利益冲突：正文 Sources of Funding 一节写 “None”；Disclosures 一节列出多位作者的 NIH 等基金和企业咨询费（如 Healthy.io、Novartis、Reata、Amgen、Novo Nordisk、Eli Lilly、Boehringer Ingelheim、AstraZeneca、Bayer、Travere 等），以正文逐人声明为准，不是“无利益冲突”。
- 勘误：2024 年 Circulation 149(11):e956（doi 10.1161/CIR.0000000000001230），内容未能读取；2026-10-14 HbA1c 系数勘误（doi 10.1161/CIR.0000000000001491），AHA 同日 FAQ 写明只影响 HbA1c 和全部附加项方程，基础、UACR、SDI 方程不受影响。

| 论文声称什么 | 补充材料里实际有什么 | 代码实际算什么 | 同名或相近项目区别 |
|---|---|---|---|
| 估计 30–79 岁无已知心血管病成人的十年和三十年全部心血管病、ASCVD、心力衰竭风险 | Table S12A–J：每种方程的示例输入、允许范围、中间计算、系数表和 R²；附录 4 表 S24 写出十年方程代数式，表 S25 给逐项示例 | 本技能实现 S12A/B/F/G 的简化方程（基础和加 UACR），三种结局、两种时间 | 汇集队列方程（PCE，`pooled-cohort-ascvd-risk`）只估计十年 ASCVD 且分种族；SCORE2 为欧洲地区校准；China-PAR 为中国队列 |
| 加 UACR、HbA1c、SDI 可小幅改善判别 | Table S2B、S3、S4 风险比；S12B–E、S12G–J 方程 | 只实现 UACR；HbA1c（有勘误）和 SDI（美国邮编指数）未实现 | — |
| 简化方程近似完整模型 | 各 S12 表末行 R²：十年 ≥0.9987，三十年 ≥0.976 | 报告标明“简化方程”；完整模型未公开 | — |

## 已打开的文件

- PMC 正文 <https://pmc.ncbi.nlm.nih.gov/articles/PMC10910659/>（NIH 作者稿 NIHMS1953934）：方法、结果、局限性、资助与披露。
- `NIHMS1953934-supplement-Supplemental_Tables.xlsx`：目录页和全部工作表的标题，Table S12A–J 逐格读出；参数只来自 Table S12A、S12B、S12F、S12G。
- `NIHMS1953934-supplement-Supplemental_Appendices_and_Figure.docx`：目录与附录 4；附录 4 的表 S24（代数式）和表 S25（逐项示例）用于核对。
- AHA 2026-10-14 FAQ（Wayback 存档 <https://web.archive.org/web/20261016222755/https://professional.heart.org/-/media/PHD-Files/Guidelines-and-Statements/PREVENT/PREVENT-Update-FAQ-101426.pdf>）：勘误范围。
- 期刊页 ahajournals.org（正文、补充材料、两份勘误）返回浏览器验证页，未读到；Europe PMC 接口对该文返回“不是开放获取”。
- preventr 0.12.2 源码包（CRAN）：`R/estimate_risk.R`、`R/helpers.R`、`R/prep_data_for_use.R`、`R/sysdata.rda`、`NEWS.md`、`LICENSE`，只用于对照验证。
