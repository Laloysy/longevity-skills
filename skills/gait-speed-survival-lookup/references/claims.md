# 来源与证据审计

Studenski 等，Gait speed and survival in older adults，JAMA 2011;305(1):50–58，DOI 10.1001/jama.2010.1923。卷期年2011，不按DOI中的2010定年。

研究设计：9个社区老年人队列的个体数据合并分析，观察性随访；PubMed PMID 21205966列为Journal Article及Research Support，非综述或随机试验。
全部样本：表1列CHS 5801、Iowa EPESE 2128、Health ABC 3048、Hispanic EPESE 1905、InCHIANTI 972、MrOS 5833、NHANES III 3958、PEP 491、SOF 10349；共34485人，年龄至少65岁。无单独外部验证样本，无病例对照组。MrOS仅男性，SOF仅女性；10年分析仅6队列有足够随访。步行距离转换的另一个配对测量样本为61人，不加入主样本数。
物种：人（human）；没有本文动物或细胞实验。
利益冲突：Studenski报告Merck机构资助、差旅及咨询费，Novartis和GTX咨询费、McGraw Hill版税；Perera、Inzitari、Brach报告Merck机构资助；Cawthon报告Amgen和Merck咨询费；Cauley报告Novartis咨询费及机构资助。声明列明Patel、Faulkner、Barrett-Connor、Nevitt、Visser、Badinelli、Harris、Newman、Ferrucci、Guralnik无披露；不把未在该段点名的作者推断为无利益冲突。作者单位中Chandler为Merck Research Laboratories。Merck资助此工作，审核并批准初步方案，代表审阅初稿；亦有NIA/NIH支持。

| 论文声称什么 | 正文/补充材料实际有什么 | 代码实际算什么 | 同名其他项目 |
|---|---|---|---|
| 常速步行与生存相关 | 表2列5/10年、男/女、65–74/75–84/≥85、7步速组的估计和95%CI；NE有明确脚注 | 本技能只按表2匹配，保留整数精度、非单调和NE | 无其他同名计算器作为参数来源 |
| 去除首年死亡后关联仍存在 | eTable 1列Study、Hazard Ratio、95% Confidence Interval、p-Value | 不将HR变成个人绝对风险 | 无 |
| 按族群分层关系大体相似 | eTable 2分Caucasian、Black、Hispanic，列年龄、性别、步速、5/10年估计及CI，部分NE | 不自动推断族群、不作种族修正 | 无 |
| 可估计组中位生存年数 | eTable 3列Male/Female、三年龄组、步速、中位年数和CI；NE表示随访结束死亡未达一半 | 不输出寿命；本合同不扩充到该表 | 无 |
| 亚组关联与曲线 | eFigure 1 A–M是亚组HR；eFigure 2为生存曲线及在险人数；eFigures 3/4是连续年龄5/10年概率曲线 | 不数字化曲线，不重建未使用模型 | 无 |

## 获取记录

本机无用户指定的浙大缓存。原始全文和抓取文件只在临时目录，未收入仓库。

- [JAMA文章页](https://jamanetwork.com/journals/jama/fullarticle/644554)：公开搜索索引可读正文和表1–3；直接HTTP、web open及Jina转读出现访问验证。浏览器CDP预检连接超时，未操作登录账号。
- [PMC全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3080184/)：直接访问遇验证，经Jina读取完整正文、表1–3、图注、利益冲突、资助及参考文献。数值与JAMA索引表2交叉核对。
- [Europe PMC](https://europepmc.org/articles/PMC3080184)：页面无法打开；fullTextXML服务返回500。OpenAlex DOI记录列出PMC、作者机构和Pittsburgh等开放位置；无需用这些位置替代已取得全文。
- [Supplementary Online Content](https://cdn.jamanetwork.com/ama/content_public/journal/jama/8042/jwe05155_01_05_2011.pdf)：官方CDN直接返回MissingKey，需签名。搜索发现Catholic大学图书馆代理域名下同一路径的公开索引PDF；web open成功读出全部500行，含eTables 1–3及eFigures 1–4。没有登录或下载订阅缓存。该索引地址的签名有期限，记录文件名和路径供重新查找，不把短期令牌固化为运行依赖。补充文件的表格/曲线只核对范围，不用于计算。
- 正文点名的Figure 2独立放大PDF：在JAMA文章页、PMC Online-Only Material及按标题/文件名搜索后仍未取得独立文件URL。原Figure 2及图注已读；不声称放大PDF没有参数，也不从图中重建模型。表2所需数据已全部印出，不依赖此文件。
- 正文及补充文件未列GitHub、Zenodo、OSF等本文代码或个体数据发布链接；没有可克隆的作者代码仓库，不称已复跑作者原分析。

## 原文差异

摘要称基线收集1986–2000；表1的MrOS实际列2000–2002，SOF另列1997，合同不将摘要日期当全部队列的精确范围。
摘要75岁10年连续模型范围为男性19%–87%、女性35%–91%；正文对应曲线叙述为男性18%–86%、女性34%–92%。它们不是表2年龄分组单元，因此不混用作查表验证。
本文验证只证明已发表表值可准确匹配，不代表完成独立临床验证或现代人群校准。
