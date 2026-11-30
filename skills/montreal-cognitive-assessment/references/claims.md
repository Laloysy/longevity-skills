# 来源核对与研究边界

- 研究设计：原创测量工具开发及病例/对照验证研究，非随机试验、非纵向风险预测。PubMed / Europe PMC（PMID 15817019）的出版类型含 Evaluation Study、Journal Article 和研究资助类别；manifest 用 method。
- 全部样本组：早期开发为 46 名记忆门诊患者与 46 名同社区健康对照，用于修改项目；最终验证为轻度认知障碍 94 人、轻度阿尔茨海默病 93 人、社区健康老年对照 90 人，合计 277 人。来自 Jewish General Hospital 和 University of Sherbrooke Neuro Rive-Sud 两中心；原文未逐中心列全组人数，不虚构拆分。26 人子样本用于重测；对照中 51 人接受神经检查及 CT，均属于前述组内子集，不另加总。早期开发与验证样本是否重叠未明确，不宣称完全独立外部验证。
- 物种：人（human）；没有动物或细胞实验。
- 利益冲突：五页原文未见独立利益冲突声明，不能写成“声明无冲突”。正文明确量表由作者 ZN 开发。第 695 页列加拿大卫生研究院、Société Alzheimer Rive-Sud、Alzheimer Society of Canada、Valorisation Recherche Québec 和加拿大临床认知研究中心联盟资助，并列 Chertkow 及 Cummings 的研究支持；未发现印出的专利、雇佣或收费声明。

## 阅读材料记录

核查日期：2026-11-30。用户注明本机无浙江大学订阅缓存路径。

1. [DOI / Wiley文章页](https://doi.org/10.1111/j.1532-5415.2005.53221.x)：已打开文章元数据和摘要页。`agsjournals.onlinelibrary.wiley.com/doi/full/...` 返回 403，另一 `/full` 路径重定向摘要；可访问页面未列 Supporting Information / Supplementary 文件链接。没有将受限全文页面误记为已读取全文。
2. [Concordia大学作者实验室公开原文PDF](https://www.concordia.ca/content/dam/artsci/research/caplab/docs/Nasreddineetal2005.pdf)：下载并完整阅读 695–699 页，目视核对第 697 页教育校正中的小于号。全文含 Table 1、Figure 1、Figure 2，无附录或单列补充表；未点名 GitHub、Zenodo、OSF 或其他代码/数据仓库。PDF 和提取文本只存临时目录，未复制进仓库。
3. [PubMed](https://pubmed.ncbi.nlm.nih.gov/15817019/) 及 [Europe PMC元数据](https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:15817019%20AND%20SRC:MED&format=json&resultType=core)：核对作者、期刊、卷期年 2005、出版类型；Europe PMC `hasSuppl=N`。这是附加检索依据，不代表可证明不存在任何未公开材料。
4. [2019年勘误](https://agsjournals.onlinelibrary.wiley.com/doi/10.1111/jgs.15925)：已打开全文，仅更新通讯作者联系信息和 ORCID，无评分修订。
5. 正文唯一工具网址 [mocatest.org](https://www.mocatest.org/) 现转到 [MoCA官网](https://mocacognition.com/)；已打开 [Paper页面](https://mocacognition.com/paper/)，点击完整量表下载转到登录页。未取得当前施测表/说明，不将其冒充2005年附录，也未使用其新版本规则。技能只加总已判定任务分，计算依赖的常数全在2005年正文，不依赖受限施测材料。

## 四列核对

| 论文声称什么 | 补充表里实际有什么 | 代码仓库实际算什么 | 同名的另一个项目是什么 |
| --- | --- | --- | --- |
| 第697页提供各任务满分、教育加分条件，第698页提供总分切点 | 原文及可访问文章页未列补充表；所用参数直接见正文 | 论文未指向代码仓库；本技能汇总已判分任务并应用校正和切点 | 现代MoCA各种语言及Basic、Blind、电话版不能互换 |
| 最终三组比较验证简短筛查的识别能力 | Table 1是正文人口学表，不是计分表；列为组别、年龄及教育均值/标准差、女性人数/比例 | 不用组均值、敏感度或特异度计算个人概率 | 不实现MMSE，也不把MMSE得分换算为MoCA |
| Figure 1呈现两量表组均值，Figure 2呈现总分散点 | 两幅图在正文，无十三项完整个体记录或逐题判分示例 | 可复现印出的分项满分合计，不可复现未提供的完整患者答案 | 后续语言适配和诊断分期研究不是此篇2005年方法 |

## 原文内部差异与限制

摘要把AD组概括为MMSE至少17分；第696页正文说明有3人例外。本技能以正文为准，不据摘要排除这3人，也不要求用户提供MMSE。
第698页结果段明确25或以下落在切点下；讨论中较宽泛的“超过26”措辞不改变结果段边界：26不算筛查阳性。
教育与语言、门诊样本构成影响解释；原研究不提供中文人群校准，也不提供全样本年龄极值。满分不能保证没有疾病，低分不能区分MCI与AD。
