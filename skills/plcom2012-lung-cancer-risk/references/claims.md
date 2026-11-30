# 证据核对

研究：Tammemägi 等，Selection criteria for lung-cancer screening，The New England Journal of Medicine，2013，368(8):728–736，DOI 10.1056/nejmoa1211776。PubMed PMID23425165出版类型为Journal Article、Validation Study及NIH研究资助，不是综述。

研究设计：PLCO和NLST人体随机筛查试验数据的二次分析，开发与验证风险模型并比较筛选效率；本模型比较不是原试验预设主要结局，故evidence为rct_secondary。并非随机改变个人吸烟、BMI或教育后预测干预效应。

全部样本组：表1给出原始PLCO共154,901人（胸片组77,445、常规照护组77,456），NLST共53,454人（低剂量CT组26,722、胸片组26,732）。附录表S1描述PLCO吸烟者80,375人：对照39,928（肺癌709、非肺癌39,219），胸片40,447（肺癌753、非肺癌39,694）；NLST描述样本53,202（肺癌1,916、非肺癌51,286）；PLCO胸片中符合NLST吸烟标准者15,099（肺癌529、非肺癌14,570）。这些不是所有预测变量完整者的样本数。

实际完整数据模型：正文Methods及表2–3为PLCO73,618人，推导对照36,286、验证胸片37,332；NLST验证51,033。PLCO验证中符合NLST标准14,144，不符合23,188。表4验证肺癌678、非肺癌36,654。不能把摘要80,375或53,202误记成最终完整数据推导/验证人数。正文表3与附录表S1的推导AUC置信区间不同，报告不使用这些队列误差代表个人误差；补充表S2的重分类计数不用于个人风险计算或替代完整数据集。

物种：人（human；Homo sapiens）。没有其他动物或细胞实验。

利益冲突：正文仅写作者Disclosure Forms随NEJM全文提供；已尝试该PDF及浏览器入口但被验证页阻挡，**未核对**，不能写“无”。资助：PLCO由美国NCI合同及Division of Cancer Epidemiology and Genetics内部研究项目支持；NLST的ACRIN部分由Cancer Imaging Program等合作资助，Lung Screening Study部分由NCI相关合同支持。全文未将这些资助等同于作者无利益冲突。

| 论文声称什么 | 补充材料实际有什么 | 代码/计算表实际算什么 | 同名或相近项目 |
|---|---|---|---|
| PLCOm2012估计当前和既往吸烟者六年肺癌风险 | 表S3逻辑回归系数、截距及中心化；正文表2另有完整计算规则 | 本地按表2独立实现；作者Brock表格入口已打开，但登记门槛使文件未取得，不能声称核对过表格公式 | PLCOm2011用了不同随访和变量，不能混用 |
| 模型筛选比NLST吸烟门槛识别更多后续肺癌 | 表S2重分类列联表；正文表4准确性比较 | 本技能只计算个人六年风险，不重现队列筛选、不把敏感度当个人风险 | 2014 PLCOall2014包括从未吸烟者，不能代入本模型 |
| 教育增加与较低风险相关 | 表S3写per 7 levels，但正文表2脚注明确六级及名称 | 采用正文六级，整数校验；不推断第七级 | 教育是社会经济背景代理，不是短期干预旋钮 |
| 非线性吸烟强度提高预测能力 | 表S3分别给Cox和logistic的不同中心化常数 | 只实现logistic；不取Cox系数或中心值，不直接输入包年 | PLCOm2012noRace是后续重新拟合模型，不是把族群项删除即可 |
| 验证样本区分度和校准表现 | 图S1为ROC，图S2为风险十分位误差，表S1为分组均值 | 未取得个体队列，未复现AUC或校准；不把图的队列均值当个人例子 | PLCO2012results引入CT筛查结果；Brock结节模型预测结节恶性，均非本技能 |

[NEJM更正](https://www.nejm.org/doi/full/10.1056/NEJMx130031)，2013-07-25，说明五处旧模型名称PLCOm2012应为PLCOm2011；PMC作者稿保留了这些旧误名，正文讨论前代模型时按更正识别。本更正没有提供新系数。

来源：[PMC全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3929969/)、[PubMed](https://pubmed.ncbi.nlm.nih.gov/23425165/)、[附录](https://pmc.ncbi.nlm.nih.gov/articles/instance/3929969/bin/NIHMS547647-supplement-supplement_1.pdf)。材料获取详情及数值可行性见contract.md。
