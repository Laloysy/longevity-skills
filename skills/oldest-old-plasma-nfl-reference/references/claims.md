# 来源审计

核查日期：2026-12-04。Lorenz 等，medRxiv 2026，v1（2026-10-19）；预印本，未经同行评审。PubMed PMID 42996243标注Journal Article及Preprint；本文为原创队列随访，不是随机试验或综述。

- **设计**：三个超高龄队列的前瞻性全因死亡随访及观察性中介分析。
- **全部分析人群**：荷兰100-plus自报认知健康且知情人确认的百岁者255人；丹麦1915 West百岁队列128人；丹麦1905九旬队列176人，合计559。丹麦为复现队列，非病例对照的健康对照。荷兰MMSE可用249、GFAP252，完整多变量比较246；原入组及缺失处理详见补充方法。丹麦1915 West有135份血样、128份完整临床资料；1905队列180份血样、176份完整资料。
- **物种**：人（human）；没有本文自己的小鼠或细胞实验。
- **利益冲突**：正文Competing interests声明无利益冲突。资助包括BrightFocus、VUmc foundation、Surf Sara、ABOARD/ZonMw/Health~Holland等，以及丹麦国家研究基金、NIA和VELUX；资助者未参与研究设计、分析或写作。

## 实际打开的来源及可达性

1. DOI解析及medRxiv正文直连：Cloudflare 403；浏览器CDP检查连接超时。medRxiv补充材料页搜索索引列出唯一文件`Supplementary Material (Extended Data Methods, Tables and Figures)[supplements/365798_file02.docx]`。未将索引代替补充文件正文。
2. [PMC全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC13738850/)及[Europe PMC全文XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13738850/fullTextXML)：均已读取全文、正文表1–2、图注及代码/数据声明。
3. [PMC Supplement 1（media-1.docx）](https://pmc.ncbi.nlm.nih.gov/articles/instance/13738850/bin/media-1.docx)：PMC直接下载遇验证；通过[Europe PMC补充文件服务](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13738850/supplementaryFiles)取得完整DOCX。外层ZIP传输在后续图文件处超时，但首个DOCX条目已完整结束；提取出的DOCX内部所有ZIP条目CRC检查通过，已读取所有表及扩展方法、图注。未依赖EMF图片提取计算常数。原DOCX SHA256：`6621ad4be08fb12576b1fa58be2a5e2662374271be08ea483a7e9dfc104333a7`。原文件只保留临时目录，不复制进仓库。
4. 正文和补充DOCX关系链接已检查：未列GitHub、Zenodo、OSF或已释放数据/代码仓库。补充表6提到的source CSV未附独立链接；正文明确数据受隐私限制、分析R代码均向通讯作者申请，未读取这些非公开内容。它们不参与本查表实现。

## 补充文件逐表核对

唯一DOCX内的Extended Data Methods 1.1–1.4.5已读，包含招募、血浆采样、试剂、认知与ADL工具、缺失值处理、Cox、中介、RMST、MFP及统计功效。

| 表 | 实际列名/内容 | 本技能使用 |
|---|---|---|
| Extended Data Table 1 | 各指标；Tertile 1/2/3，Upper limit, median (min, max) | 三队列NfL上限与实测范围 |
| Table 2 | Predictor；Observed HR per SD (95% CI)；P；ρ² (age, sex)；Min. detectable HR per SD, 80%/90% power | 不转为个人结果 |
| Table 3 | Selected power；HR (95% CI)；P-value | 功能形式敏感性，不是完整预测系数 |
| Table 4 | Model；NfL HR per SD (95% CI)；P；Attenuation vs M1 (%) | 不重算中介或风险 |
| Table 5 | Mediator；PNDE HR；TNIE HR；Proportion mediated %；Mediation，各含CI | 群体中介分析 |
| Table 6 | Exposure；Mediator；N；PNDE；TNIE；Proportion mediated；Mediation | 非NfL生物标志物，非个人模型 |
| Table 7 | Model Specification；P-value (vs Ref)；ΔAIC (vs Ref) | 模型比较，不是预测参数 |
| Table 8 | Plasma NfL (pg/mL)；每个时间窗RMST (95% CI)、Δ (months)、S(τ), % (95% CI) | 全部22行冻结，保留3个时间窗；荷兰/丹麦百岁1、2、3年，九旬2、4、6年 |
| Table 9 | Measure (Theoretical Range)；Imputation Status；N (%)；Observed range (min,max)；Observed Median (IQR) | 缺失处理审计 |
| Table 10 | Predictor；HR (95% CI)；P-value | 交互检验，不可推断个体ADL效应 |

扩展图1为非NfL标志物KM曲线；图2为调整HR森林图；图3为指标与临床评分分布。均在同一DOCX中，图注已核对；计算和测试不数字化EMF图像，也不从曲线取常数。

## 声称与实现分开

| 论文声称 | 补充材料实际内容 | 作者代码实际可核查内容 | 同名/相关研究 |
|---|---|---|---|
| NfL与死亡关联在调整认知和ADL后仍存在 | 表1可分档；表8可阅览固定协变量画像的预测值 | 仅按需申请；未取得，不能声称重跑作者程序 | Kaeser等2021丹麦NfL研究是既往研究，未借用其常数 |
| NfL在更长时间窗的预后分离更明显 | 表8给RMST及S(τ)，不是完整预测模型 | 未发布全部样条和协变量系数 | Lorenz等2025关于AD病理的论文不能代替本篇 |
| AD相关标志物未提供一致死亡预测信息 | 表3有探索性pTau-181倒数形式，但注释明确不可作为可靠关联证据 | 无法核对内部拟合流程 | 不将NfL作为AD诊断工具 |

需保留的差异：正文泛称临床与血样同日，补充方法/表9显示荷兰217人同日，另38人间隔中位3.1个月。表9的BI最小值1与表1分档中0.0不同，本技能不计算BI。正文方法提到P90作为预测点，表8实际仅丹麦九旬印出71.4（P90）；实现严格按表中现有行，不补造另两队列P90。原表队列均值画像与个人输入始终分开，正文约70/42/19%的示例不替换表8更细的69.5/41.6/19.2%。
