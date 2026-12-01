# 原文核查

研究：Tangri 等，JAMA 2016;315(2):164–174，doi:10.1001/jama.2015.18202。研究设计是31个人群队列的个体参与者数据荟萃分析与外部预测验证（原创研究，并非叙述性综述）；清单的 evidence 使用当前schema支持的 cohort，具体设计以此处为准。PubMed PMID26757465已核对。

物种：人（human，Homo sapiens）；无本文动物实验。

样本：总体721357人，23829例肾衰竭事件。北美16队列617604人，非北美15队列103753人。原始加拿大Ontario推导队列3449人属于既往研究；本次是跨国验证而非新建一个病例/对照实验。补充eAppendix 1.5完整变量分析集分别为四变量267479、六变量249231、八变量40221人，不能把总数说成每个模型的完整病例数；四变量2年31队列、5年26队列，八变量2年16队列、5年11队列。缺失情况及不同分析的事件数门槛影响样本数。

正文表1各队列人数：

| 北美队列 | 人数 | 非北美队列 | 人数 |
|---|---:|---|---:|
| AASK | 898 | CRIB | 382 |
| ARIC | 722 | GCKD | 3927 |
| BC CKD | 11131 | GLOMMS-1 | 1007 |
| CCF ACR | 4102 | Gonryo | 1088 |
| CCF DIP | 12275 | HUNT | 1060 |
| CRIC | 3099 | Maccabi | 58630 |
| Geisinger | 20720 | MASTERPLAN | 579 |
| ICES-KDT | 100569 | MMKD | 140 |
| KEEP | 16425 | NephroTest | 1317 |
| KPNW | 1486 | NZDCS | 8865 |
| MDRD | 1459 | Okinawa83 | 1698 |
| Mt Sinai BioMe | 3574 | Okinawa93 | 15162 |
| Pima | 78 | RENAAL | 1434 |
| REGARDS | 3158 | Severance | 3173 |
| Sunnybrook | 3098 | SRR CKD | 5291 |
| VA CKD | 434810 | — | — |

利益冲突：核对期刊正文 Disclosures。Tangri披露Takeda酬金及Takeda/Otsuka顾问关系；Levey、Coresh、Inker披露GFR估算相关待审专利。Chodick、Evans、Garg、Kovesdy、Heerspink、Navaneethan等披露多家药企资助、讲课/咨询或委员会报酬；Kovesdy另披露UpToDate版税。Elley和Marks披露研究基金。CKD-PC协调中心获得NKF与NIDDK资助，NKF资金来源含AbbVie、Amgen、Merck。没有将其写成“无利益冲突”，也没有把GFR专利误写成本文四变量方程专利。各队列资助明细在eAppendix 4。

| 论文声称什么 | 补充材料实际有什么 | 公开代码实际算什么 | 同名或相关方法 |
|---|---|---|---|
| 加拿大KFRE可跨国区分风险，部分地区校准改善 | eAppendix 2完整列出4/6/8变量、2/5年、原始/北美校准/非北美校准/pooled方程 | 正文提及内部标准Stata代码，无发布的代码仓库或参与者数据下载链接；本实现自行按印出参数编写 | CKD-EPI是估计GFR的方法，不是KFRE风险方程 |
| 北美通常无需重新校准，非北美可用校准版本 | 第9页加粗首选原始和非北美校准四变量行；第10页另列八变量 | 不调用在线计算器，不拟合在线输出 | 2011原始推导研究不同于2016跨国验证 |
| 分辨能力与地区校准为队列性质 | eTables 2–9列C统计量；eTable 10列Brier分数 | 不给单个人分配C统计量或研究误差 | 不能把模型情景当作药物或生活方式因果效应 |

## 已打开材料和列名

- [期刊文章页](https://jamanetwork.com/journals/jama/fullarticle/2481005)：全文、正文表1/2、图1–4、附加内容列表。
- [PMC作者稿](https://pmc.ncbi.nlm.nih.gov/articles/PMC4752167/)：全文与补充DOCX链接；DOCX下载跳转到验证页，未采用其内容。期刊同一Supplement PDF已成功完整下载、读取44页文本，并视觉核对第9页公式。
- [大学存档的出版社PDF](https://pure.rug.nl/ws/files/40940583/joi150162.pdf)：全文，注明2016-01-25在线更正；只保存在临时目录。
- [更正通知](https://jamanetwork.com/journals/jama/fullarticle/2492854)，doi:10.1001/jama.2016.0342：初始版本有署名、表1数据、研究组顺序和机构等错误，在线版本已更正。采用现行期刊页面，不从错误版补常数。
- 期刊页面只有一个Supplement PDF，含eAppendix 1–4、eTables 1–10、eFigures 1–11和参考文献，无额外xlsx、GitHub、Zenodo或OSF发布链接。
- eAppendix 1（第2–8页）：数据分析流程；队列设计列为Cohort、Study Design、Baseline Years、Country/Region、Missing Variables、Creatinine、Albuminuria、ESRD；缺失率与各模型可用人数表。
- eAppendix 2（第9–11页）：模型/时间窗/地区标签与完整表达式；第11页为按风险组和地区列出的Cox、Competing平均预测风险，无逐人输入。
- eAppendix 3（第12页）：队列缩写与引用；eAppendix 4（第13–15页）：各队列Acknowledgements/Funding。
- eTable 1（第16页）：Cohort、Diabetes、Hypertension、Serum Calcium、Serum Phosphorous、Serum Bicarbonate、Serum Albumin。
- eTables 2–7（第17–22页）：Study、Pooled、Original、Difference，按模型和2/5年分别列C统计量及区间。
- eTables 8–9（第23–24页）：Overall及年龄/性别/种族/糖尿病等亚组，4/6/8-variable与两种Difference；没有个体预测值。
- eTable 10（第25页）：按地区和模型的2/5年Original与R cal Brier scores。
- eFigures 1–2（第26–27页）：C统计量森林图；eFigure 2A另印六变量HR。
- eFigures 3–10（第28–41页）：观察/预测风险校准图，点为风险组均值；eFigure 11（第42页）：八变量地区基线。均非带有完整个人输入的数值例子。
- eReferences（第43–44页）：既往队列和方法文献；没有附加发布代码或原始数据文件。

## 限制

没有因使用方程而改善患者结局的随机试验证据；竞争死亡未计入公式，极高龄与严重合并症需特别留意该限制。不同医疗系统的肾替代治疗可及性影响研究结局。保留成人稳定CKD适用范围，不把未校准的其他地区或另一版本eGFR验证结果混入。全文未提供完整个人预测例子，故绝对风险实现为draft；表2的HR核对不是个人风险复现。
