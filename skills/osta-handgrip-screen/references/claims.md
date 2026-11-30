# 证据与材料核查

研究设计：新加坡TARGET前瞻性社区队列；基线内在能力分析为横断面，认知结局随访6个月。Europe PMC出版类型为research-article / journal article；同行评审期刊论文，2026年81卷11期。元数据和个人报告统一署名Koh等。

全部样本组：基线2291人（2022年10月至2024年10月入组，60–105岁为纳入范围），964男、1327女；1127人未符合联合筛查、1153人符合、11人无法分类，基线回归2280人。正文记895人自愿参加DXA；补表S3脚注记诊断性能分析515人，并提及2283人及8人因安全原因未作握力。S3将这部分称作“muscle mass”但括号描述的是握力，原文措辞不一致，未自行修正或把515改成895。这是同队列子样本验证，不是独立外部验证队列。6个月2231人接通随访，1228人完成全部mini-MoCA；语言流畅性1248人、定向1234人、延迟回忆1228人。表4总体模型2047人含819个插补病例；其分域行标题另列1540、1651、1542，而S13–S15标题为2047，S14/S15脚注分别799/813个插补病例，不能视为各模型完全同样的样本。S16–S19为非插补分析。

物种：人（human）；无作者自有动物或细胞实验。

利益冲突：全文声明作者无利益冲突。资助为新加坡NRF的CREATE项目以及MOH对CARE的支持；研究在Singapore-ETH Centre Future Health Technologies开展。

## 访问记录

2026-11-30核查。任务未提供可用本机缓存路径。尝试DOI入口、Oxford Academic正式页及其searchresult入口，网页重定向或访问失败；浏览器CDP依赖检查通过Node/Chrome检查但代理连接超时。找到并打开出版社Silverchair正式排版PDF，随后取得Europe PMC正式全文XML及完整补充文件包，故全文和补充材料均已实际读取，无未下载的补充文件。

- [出版社文章页](https://academic.oup.com/biomedgerontology/article/81/11/glag211/8771243)
- [Europe PMC全文XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13641826/fullTextXML)
- [Europe PMC补充文件包](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13641826/supplementaryFiles)：含`glag211_supplementary_data.docx`及正文图1的webp/gif；DOCX中两张图也逐张查看。
- [PubMed记录](https://pubmed.ncbi.nlm.nih.gov/42647189/)，PMCID PMC13641826。
- PMC HTML入口遇到浏览器检查；ETH Research Collection条目打开失败。未依赖这些失败入口抽取常数。

所有原文件仅临时保存在仓库之外；未将全文缓存复制进仓库。XML列出的补充文件只有上述DOCX（两个标签指向同一文件）。正文与DOCX未发布GitHub、Zenodo、OSF或其他分析代码/数据仓库；Data availability写明去标识数据需向CARE合理请求并获许可，本任务没有联系作者或索取数据。引用文献和补表S5参考文献不是本文发布的代码/数据附件。

## 声称与实际材料

| 论文声称什么 | 补充材料实际有什么 | 本文公开代码实际算什么 | 同名或相近方法的区别 |
|---|---|---|---|
| OSTA与低握力组合识别possible osteosarcopenia | S2列参照诊断定义，S3列性能；个人筛查公式与阈值在正文Methods | 未发布分析代码；未声称复现作者代码 | 原始OSTA研究、AWGS2019共识为参考；本技能只用本文印出的实现，不移植其他版本 |
| 联合筛查与较低基线IC、后续较差认知有关 | S7–S11为各IC域关联；S12为mini-MoCA预测均值及边际效应；S13–S19为分域和敏感性回归 | 无公开个体数据或模型成品 | 不等于临床骨肌减少症诊断，不等于痴呆预测器 |
| 正文报敏感度92.3%、特异度71.4%、ROC 82.0% | S3给92.3%、71.4%、ROC area 0.82；患病率22.7%、PPV48.6%、NPV96.9%，各有95%CI；脚注n=515 | 不重建混淆矩阵，不反推计数 | 不将性能或人群患病率写成个人概率 |

## 逐表阅读清单及列名

| 材料 | 列名或内容 | 是否为筛查参数来源 |
|---|---|---|
| 正文Methods，Possible osteoporosis / Possible sarcopenia / Possible osteosarcopenia | 连续OSTA公式、三个分档、男女握力切点、优势手均值、逻辑AND | 是，全部需要的常数均齐全 |
| 正文Table 1 | Domain; Component; 0 (Loss in IC); 1 (Intact IC) | 否 |
| 正文Table 2 | Characteristic; Total; No possible osteosarcopenia; Possible osteosarcopenia; p-Value | 否，汇总人群值 |
| 正文Table 3 | Intrinsic capacity score; Coefficient; 95% CI; p-Value | 否，关联模型 |
| 正文Table 4 | 各认知结局和变量; Coefficient; 95% CI; p-Value | 否，关联模型 |
| Supplementary Text | Methods; Study Design; Participants and Setting; Data Collection; Sample Size and Power Analysis | 用于适用年龄与测量情境 |
| S1 | Item No; Recommendation; Page no | 否，STROBE清单 |
| S2 | Condition; Measurement Method; Diagnostic Criteria | 否，DXA参照定义；握力用maximum |
| S3 | Measure; Estimate; 95% CI | 否，诊断性能汇总 |
| S4 | Characteristic; Total; Participants completed mini-MOCA test; Participants did not complete mini-MOCA test; p-value | 否，完成与未完成者比较 |
| S5 | Type; Covariates; Literature | 否，协变量及其文献 |
| S6 | Characteristic; Total; No Osteosarcopenia; Possible Osteosarcopenia; p-value | 否，基线额外描述 |
| S7 | Locomotion capacity (Intact); Odd Ratio; 95% CI; p-value | 否 |
| S8 | Sensory capacity (Intact); Odd Ratio; 95% CI; p-value | 否 |
| S9 | Psychological capacity (Intact); Odd Ratio; 95% CI; p-value | 否 |
| S10 | Vitality capacity (Intact); Odd ratio; 95% CI; p-value | 否 |
| S11 | Cognition capacity (Intact); Odd Ratio; 95% CI; p-value | 否 |
| S12 | Baseline cognitive capacity; Possible osteosarcopenia status; Predicted mean of mini-MoCA score; Marginal effects | 否，没有个人年龄、体重、握力输入 |
| S13 | Delay recall domain; Coefficient; 95% CI; p-value | 否 |
| S14 | Language fluency domain; Coefficient; 95% CI; p-value | 否 |
| S15 | Orientation domain; Coefficient; 95% CI; p-value | 否 |
| S16 | Total cognition function及各分域; Coefficient; 95% CI; p-value | 否，非插补敏感性分析 |
| S17 | Delay recall domain; Coefficient; 95% CI; p-value | 否，非插补 |
| S18 | Language fluency domain; Coefficient; 95% CI; p-value | 否，非插补 |
| S19 | Orientation domain; Coefficient; 95% CI; p-value | 否，非插补 |
| 正文Figure 1及Figures S1–S2 | 按基线认知/联合筛查四组展示mini-MoCA、延迟回忆、定向的回归组合效应，含坐标轴数值 | 否，未给筛查所需个人输入 |

## 限制与不一致

研究排除严重认知障碍，DXA是自愿参加，认知随访缺失较多；可能有选择偏倚、误分类及反向因果。观察关联不能解释为通过增重或提高握力可按某个幅度改善认知。

正文与S2的握力汇总分别为优势手均值和最大值；这是筛查与参照诊断的差别，不能混用。正文“above”描述阴性握力时未明确等号，实际按阳性的严格`<`及联合定义“All others”处理等于切点的情况。

正文Table 1将PHQ-9的≤5列入loss而Methods叙述相反；步速0.8 m/s的等号在表与段落亦不同。本技能不实现这些IC域，因此不选择性修补。正文和表4联合mini-MoCA效应可描述人群比较，但不将其挪用为本筛查的算例。S12均值/边际效应与表4不是一套可直接逐项替换的个人预测常数；本技能不拟合其输出。
