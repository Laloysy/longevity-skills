# 来源核对记录

核对日期：2026-12-04。机器无用户所述订阅缓存目录。全文下载只存于仓库外临时目录，未复制论文PDF或全文到仓库。

- [DOI](https://doi.org/10.1093/gerona/56.3.m146)及[Oxford Academic文章页](https://academic.oup.com/biomedgerontology/article/56/3/M146/545770)：网页工具可读出版社的简化页、摘要与出版元数据；直接HTML访问返回Cloudflare验证页，带`login=false`也未得到全文。浏览器CDP依赖检查连接超时，未使用登录会话。可读页面未列独立补充文件，不能据此断言受限页面没有其他内容。
- [Universidade Federal de Pelotas托管的公开期刊PDF](https://dms.ufpel.edu.br/static/bib/fried_frailty.pdf)：完整下载并提取阅读，含M146–M156正文、Tables 1–8、Figures 1–4、参考文献及M156文内Appendix；末张M157只有页眉。附录另渲染图像核对不等号、小数和列对应。
- [PubMed PMID 11253156](https://pubmed.ncbi.nlm.nih.gov/11253156/)：2001年3月，出版类型Journal Article、Research Support, U.S. Gov't, P.H.S.，为原创人体研究而非综述；核对作者与书目信息。

全文没有点名独立Supplementary Table、eMethods、额外附录下载、GitHub、Zenodo、OSF或其他代码／数据发布链接，因此没有已发现但未下载的此类文件；不能将这一记录写成“已检查出版社受限页面上的全部附件”。本技能依赖的所有分类表均在已打开的PDF内。

## 已读材料和列

| 材料 | 内容／列 | 用途 |
| --- | --- | --- |
| 表1，M148 | Characteristics of Frailty、Cardiovascular Health Study Measure、Presence of Frailty | 五项操作定义与分层 |
| 表2，M150 | 总体、无衰弱、中间状态、衰弱、趋势P、年龄调整P | 人群描述，非个人计算 |
| 表3，M151 | Total、Men、Women，各项频率与满足项数 | 人群频率；性别表头人数存在不一致，见claims |
| 表4，M151 | 年龄组、人数、总体比例、两队列各男女比例 | 人群分层，非个人风险 |
| 表5，M151 | 三种表型与各类功能困难分布 | 共病／失能概念界限 |
| 表6，M152 | 三种表型、人数、各结局3年及7年比例 | 队列结局，不用于个人预测 |
| 表7，M153 | 结局、参照、两种表型、3年／7年、未调整／调整HR和CI | 关联验证，不重建风险模型 |
| 表8，M154 | 两队列／仅队列1、未调整／调整OR与CI | 进展关联，非个人计算 |
| 图1–4 | 假设循环、测量时点、共现图、生存曲线 | 背景与验证；没有完整个人算例 |
| 附录，M156 | Weight loss、Exhaustion、Physical Activity、Walk Time、Grip Strength | 所有冻结切点与题目定义 |

活动算法引用34（Taylor等，1978问卷论文）与45（Siscovick等，1997 CHS活动研究）是参考文献，不是本文发布的补充材料。本技能没有采用这些文献的未核对权重，也未声称读过或复现这些上游算法。
