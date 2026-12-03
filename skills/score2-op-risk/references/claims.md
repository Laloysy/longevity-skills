# 证据与来源核对

**研究设计**：2021 年同行评议原创人群风险模型推导、地区校准和外部验证。
主模型来自前瞻性 CONOR 队列；部分验证数据来自随机试验，但本次论文不是随机治疗试验主要结果。
因此 evidence=cohort。PubMed 34120185、剑桥存档 Article / Peer-reviewed 元数据已核对。

**物种**：人（human / Homo sapiens）；未加入动物或细胞实验。

**全部主要样本组**（正文 Table 1）：

| 用途 | 队列/试验 | 纳入人数 | 主要终点事件 |
|---|---|---:|---:|
| 推导及内部验证 | CONOR | 28,503 | 10,089 |
| 外部验证 | ARIC | 5,153 | 427 |
| 外部验证 | CPRD | 319,390 | 31,484 |
| 外部验证 | HYVET | 3,381 | 225 |
| 外部验证 | MESA | 2,977 | 501 |
| 外部验证 | PROSPER | 3,254 | 396 |
| 外部验证 | SPRINT | 4,460 | 186 |

外部验证合计 338,615 人、33,219 事件；全部分析 367,118 人，女性 211,184、男性 155,934。
均以 ≥65 岁且无既往冠心病、卒中、外周动脉病为分析范围。
无单独病例对照组；模型对照基于随访事件。

地区死亡率转事件率的乘子数据（补充方法 p.9）另包括 CPRD 2,589,074、Swedish Patient Registry
5,252,592、Estonian biobank 67,474、HAPIEE（Lithuania + Russia）16,521，
合计 7,925,661；正文给出其中男性 4,056,218、女性 3,869,443、732,471 CVD 事件。
WHO、NCD-RisC 提供汇总死亡率/风险因素，不是上述个人验证队列。
应用演示为 ARIC+MESA 8,130；降压情景 HYVET+SPRINT 中 5,579；降脂情景 PROSPER 中 3,051。
这些是论文内部子集，不再计入总人数，也不作为个人报告的结果。

**利益冲突与资助**：正式发表版 Conflicts of interest 与接受稿 Disclosures（p.15）：R. Peters 报告 Australian NHMRC 资助；
P. Vardas 报告 Servier、Hygeia Hospital Groups LTD、ESC 个人费用；L. Pennells 获 BHF Programme Grant。
其他作者声明无潜在利益冲突。ARIC/MESA/SPRINT 获 NIH 等公共资助；HYVET 获 BHF 和 Servier International
学术资助；PROSPER 获 Bristol-Myers Squibb 的研究者发起资助。原文称资助方未参与研究的设计、完成和发表。
正式版还列出 Z.X. 获 China Scholarship Council 支持；利益冲突核心声明与接受稿相同。

## 打开过的材料

获取日期：2026-12-04。本机无用户描述的图书馆缓存。

- [期刊 DOI 页面](https://doi.org/10.1093/eurheartj/ehab312)：已请求，直接访问受限；搜索索引可见正文表 2。
- [Oxford article 页面](https://academic.oup.com/eurheartj/article/42/25/2455/6297711)：默认页面被 Cloudflare 拦截；随后成功读取期刊公开 [CDN 正文页](https://oup.silverchair-cdn.com/article-minimal/6297711)，获取唯一附件 ZIP 的完整下载链接。
- [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8248997/)：直接请求触发浏览器验证；随后经 Jina 读取完整正文和原 HTML，核对终点、表 1–2、图 3、图摘要及资助/数据可用性声明。
- Europe PMC `PMC8248997/fullTextXML`：HTTP 500；未声称成功读取 XML。
- [剑桥存档条目](https://www.repository.cam.ac.uk/items/b5df96f3-8918-4416-8890-a6d7fcda0c48)：已读取，明确列出 Accepted version、Supporting information 两个文件。
- [接受稿全文，30 页](https://api.repository.cam.ac.uk/server/api/core/bitstreams/6574c989-c67b-4849-b366-de9f54f9a5a3/content)：已下载并读取。
  SHA256 `356c0507b422895b6666f11b2bf95705681af66e5db6a98019ba950279494efa`。
- [完整补充材料，38 页](https://api.repository.cam.ac.uk/server/api/core/bitstreams/9b6ae3ce-c7a3-4cdc-90e2-4222adf48505/content)：已下载并读取，关键表 3 亦渲染核对。
  SHA256 `5ad3f620754bbf244b93ccf9d09b31b9d157edd625a0580b1d76782e8dc9b973`。

- 期刊 CDN 唯一附件 `ehab312_supplementary_data.zip`：已下载并打开唯一成员
  `ehab312-suppl_data/Supplementary material_20210604_v2.docx`；完整下载链接及 SHA256 见 sources.json。
  正式文件包含 Methods、方法表 1–3、方法图 1–2、表 S1–S7、图 S1–S10；已提取全部表格及嵌入图。
  五年/十年风险图的 EMF 文本记录已读取，S7/S9 图亦作图像核对。表 1–3 的全部参数与示例矛盾均与剑桥版相同。

原始 PDF/DOCX/ZIP 留在临时下载目录，不复制到技能仓库。期刊正式正文和补充文件未发布 GitHub、Zenodo 或 OSF 模型代码/数据。
Data availability 明确为向各队列提出合理请求并获批准后提供，非公开下载数据。
R 3.5.2 是分析软件版本，不是代码发布地址；没有声称克隆作者代码。
正式版正文 Figure 3 是十年风险图；其 S7 是风险分布、S8 是五年风险图、S9 是固定 non-HDL/SBP 的情景曲线、S10 是十年风险及区间。
剑桥版 S7 对应正式 S9，剑桥 S8 对应正式 S10。因此两版图号不可混用。
五年图确实有印刷格值，但没有提供运行个体连续方程所需的五年基线常数；本技能不从图反推参数，也不新增五年查表方法。

## 表格目录与实际列

下列页码按剑桥 PDF；正式 DOCX 的表号、列名及表内数值已逐项核对一致。

| 定位 | 已读列/内容 | 用途 |
|---|---|---|
| 正文表 1 | 推导与六验证组、人数、国家、风险因素均值、事件、死亡 | 样本说明 |
| 正文表 2 | Predictor、Men/Women coefficients (95% CI)、subdistribution hazard ratios | 核对系数与每 10 mmHg 标度 |
| 补充方法表 1 p.12 | Region；Men/Female 各 Scale 1、Scale 2 | 四地区校准常数 |
| 补充方法表 2 p.13 | 步骤；公式、中心化值、baseline survival、meanLP | 风险计算及中心化 |
| 补充方法表 3 p.14 | Individual risk factor levels；sex-specific coefficients；calculation | 更精确系数、基线和印刷示例 |
| 补充方法图 1–2 pp.15–16 | 模型开发、校准流程示意 | 图 2 常数与表 2–3 不一致，未使用 |
| S1 p.17 | Endpoints included、ICD10-codes、exclusions | 结局定义 |
| S2 p.18 | Countries、age/sex-standardized CVD mortality rates、year collected | 原始地理组 |
| S3 p.19 | Age group；low/moderate、high/very-high；men/women | 人群死亡率转事件率乘子，不再乘到个人风险 |
| S4 p.20 | Age group；Men/Women multipliers | 心衰次要结局，本技能未使用 |
| S5 p.21 | Agegroup、Region、Sex、SBP、Smoking、TC、HDL、Diabetes、Expected incidence | 地区重校准依据，非个人已知答案 |
| S6 p.22 | Cohort、ASCVD、SCORE2-OP C-statistic/CI | 外部比较 |
| S7 p.23 | Cohort、Harrell's C、1-year time-dependent ROC、longer follow-up ROC | 性能说明 |
| S1–S8 figures pp.24–35 | 地区图、年龄交互、内部/外部校准、发生率、风险图与不确定性 | 检查印刷示例和适用范围；剑桥图 S7（正式图 S9）未给完整 TC/HDL 输入 |

## 声称、材料与实现对照

| 论文声称什么 | 补充表实际有什么 | 作者代码实际算什么 | 同名/相近项目 |
|---|---|---|---|
| 估算老年人五年及十年首次 CVD | 个人计算表完整提供十年参数；五年基线未在已取得的个人计算表列出 | 未发布可核对代码链接 | SCORE2 是 40–69 岁的另一模型；不能混用 |
| 男女四地区校准 | 表 1 完整参数，但表 3 低风险示例采用另一套参数 | 不用第三方实现补空缺 | 早期 SCORE O.P. 是死亡终点模型，不是 SCORE2-OP |
| 心衰终点可用乘子 | S4 有乘子，但方法表 2 符号有疑问 | 未实现 | 不把 CVD 主要终点解释为含非致死心衰 |
| 可结合试验效应估算治疗获益 | Methods 1.6 有外部试验相对效应 | 本实现仅作测量替换情景 | 不等于 SCORE2-Diabetes 或中国人群校准模型 |

摘要中的外部验证事件句有排版缺失；人数和事件采用正文 Results 与 Table 1。
补充 ARIC 描述开头提 visit 6/横断面，后文和正文明确当前使用 visit 5 基线及随访；
本技能按正文的纵向模型验证描述，不把 ARIC 的这处不一致当成新横断面设计。
