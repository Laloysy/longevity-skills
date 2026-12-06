# 研究与来源审计

研究设计：人群前瞻性队列；Europe PMC的出版类型为research-article / journal article，非综述，期刊页标为研究。正文为BMJ 2018;361:k1651，作者Celis-Morales等。没有随机分配训练，也没有检验增强握力的治疗效果。

全部样本组：UK Biobank共招募502,628人，其中502,293人有握力数据（摘要采用这一人数）。表1描述性分析为477,074人，女性260,063、男性217,011；不是另一个独立队列。表F全因死亡Model 0–3也用这两组人数，分别5,231与8,091例死亡；Model 4排除最初两年事件后为女性259,240人/4,408例，男性215,523人/6,603例。心血管、呼吸系统及癌症模型分别排除有相关基线疾病者，样本数随结局变化。表2 office-based模型内部随机划分推导组219,087人与验证组218,852人；不能把它们当作当前握力换算器的外部验证。招募年龄40–69岁；死亡平均随访7.1年，发病平均随访6.1年。这些队列统计量不是个人风险。

物种：人（human），无动物或细胞实验。

利益冲突：作者声明本工作无任何机构支持、过去三年无可能相关机构的财务关系，亦无其他可能影响工作的关系或活动。UK Biobank获得Wellcome Trust、Medical Research Council、Department of Health、苏格兰政府、Northwest Regional Development Agency、威尔士政府及British Heart Foundation资助；论文称作者独立于资助方设计、实施、分析与解释研究。未声明本文模型相关专利。

| 论文声称什么 | 补充表里实际有什么 | 代码仓库实际算什么 | 同名的另一个项目是什么 |
|---|---|---|---|
| 握力较低与死亡及多种疾病有关 | 表F/G按5 kg降低给出HR、95% CI、P值，分性别及Model 0–4 | 正文与XML未列发布代码仓库；本技能仅换算表F全因死亡Model 4 | FNIH Sarcopenia Project提供外部肌无力阈值，非本文训练或拟合的模型 |
| 握力纳入office-based评分可提高区分能力 | 表2给C指数及变化量；表R为标准差尺度比较，没有完整预测方程 | 无可运行作者风险计算器被点名，不能重建绝对风险 | 参考文献15的office-based评分是既有方法，不能直接当本文加入握力后的模型 |
| 较年轻组的部分关联更强 | L–O给年龄组、性别、样本数、事件数、HR及交互检验，但全因死亡行存在标签/样本量疑点 | 不对这些表纠错，不实现年龄分层预测 | PURE及Tromsø为讨论引用的其他队列，不混用其系数 |

## 文件与访问记录（2026-12-03）

用户指定本机无浙大订阅缓存路径。另发现`/tmp`中已有论文相关文件；只读取、核对，不将原始缓存复制到仓库。

- 出版社文章页：[BMJ全文](https://www.bmj.com/content/361/bmj.k1651)，Web工具不可访问，curl返回403。浏览器CDP预检发现Chrome但proxy连接超时，未能执行浏览器回退。
- [PMC文章页](https://pmc.ncbi.nlm.nih.gov/articles/PMC5939721/)在Web工具中为验证码页；curl返回200并不能证明全文可用。
- [Europe PMC页面](https://europepmc.org/articles/PMC5939721)的Web访问失败，但[fullTextXML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5939721/fullTextXML)请求返回200，读取了完整XML并核对题名、DOI、方法、结果、表1–2、图说明、利益冲突、数据共享和补充材料节点。
- [Glasgow机构仓储页面](https://eprints.gla.ac.uk/159303/)明确标记Published Version；其[期刊PDF](https://eprints.gla.ac.uk/159303/13/159303.pdf)与本地`bmj-k1651-author.pdf`题名、作者、卷页相符。已读取全文文本并核对图1图像。PDF SHA256：`ba32a61ef5364026746ba64ba8ab4aa2acc951103dfd8cc2c6ff329745e590e5`。
- XML只列一个补充文件`celc039411.ww1.pdf`，标为Supplementary tables。[PMC文件链接](https://pmc.ncbi.nlm.nih.gov/articles/PMC5939721/bin/celc039411.ww1.pdf)及[Europe PMC supplementaryFiles接口](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5939721/supplementaryFiles)记录在此。此次重新请求接口超时；本地已有该接口格式的ZIP及同名PDF，已实际打开完整26页PDF的文本、确认A–R均在其中，另渲染第6页目视核对表F。补充PDF SHA256：`9acf3c8981ecb21026f0af21eaa9052e05fcbf80749e4e8b7830facab4ff57a4`。不能再称“补表A–R未打开”。原PDF不随技能分发，只转录计算需要的两行数值。
- Data sharing说明原始UK Biobank数据需要申请，无额外数据。全文未点名GitHub、Zenodo或OSF发布代码/数据，故无可克隆仓库；没有把申请制原始队列当作计算依赖。

## 补表逐项检查

| 表/页 | 列名及内容 | 本技能用途 |
|---|---|---|
| A / 1 | Sex, Age group, Q1 (Lowest), Q2, Q3, Q4 (Highest)；kg阈值 | 未使用；有区间重叠及间隙 |
| B / 1 | Sex, Normal, Weakness | 未使用；男性两列均印≥26 |
| C / 1 | Age categories, Women, Men；mean (SD) | 未使用；不将人群均值自动作为用户参照 |
| D / 2–3 | 女性描述特征；Q4, Q3, Q2, Q1，均值/SD或百分比/人数 | 样本审计 |
| E / 4–5 | 男性描述特征；同D | 样本审计 |
| F / 6–7 | Women/Men各有Total N, Number of deaths, HR (95% CI) by 5-kg lower grip strength, P-value；Model 0–4 | 采用全因死亡Model 4的HR及CI，与图1核对 |
| G / 8–9 | 与F相似，Number of events；病因别发病 | 未纳入个人输出 |
| H / 10–11 | 女性死亡；Total N, Number of deaths, Q4 (Highest), Q3, Q2, Q1, Trend HR, P-Value | 未使用四分位模型 |
| I / 12–13 | 女性发病；Number of events，其余同H | 未使用 |
| J / 14–15 | 男性死亡；同H列 | 未使用 |
| K / 16–17 | 男性发病；同I列 | 未使用 |
| L / 18 | 女性/男性死亡，年龄组≤55、56–65、>65；Total N, Number of deaths, HR (95% CI) 5-kg lower grip strength, P-interaction | 记录年龄交互及表格疑点，不采用 |
| M / 19 | 女性/男性发病，年龄组、Total N, Number of events, HR (95% CI), P-interaction | 未使用 |
| N / 20 | Landmark死亡；同L列 | 不采用有歧义的年龄分层行 |
| O / 21 | Landmark发病；同M列 | 未使用 |
| P / 22–23 | FNIH阈值分组死亡；Women/Men, Total N, Number of deaths, HR (95% CI), P-value | 未使用分类模型 |
| Q / 24–25 | FNIH阈值分组发病；Number of events，其余同P | 未使用 |
| R / 26 | Handgrip strength, Systolic blood pressure, Total physical activity；HR (95% CI), P-value，按1 SD变化 | 未使用标准差比较模型 |

## 不一致及处理

表A女性56–65岁Q1为<19而Q2为18–22，存在重叠；一些相邻区间对连续值有间隙。表B男性Normal与Weakness均印≥26；正文Results的弱握力≤阈值也与摘要的<以及图3/4参照组≥冲突。本技能不采用这些分档，未擅自改写阈值。

表L/N全因死亡行的女性总人数加总对应表F的男性人数，男性列则对应女性人数；不能只凭这一迹象交换HR。表N部分样本数/事件数还与未做landmark表L相同。因此不用这些表生成年龄专属系数。

表R全因死亡握力HR为1.52，正文相应叙述为1.48；心血管死亡分别1.59与1.57，未混入全因死亡5 kg模型。正文模型调整清单与补表脚注还有教育程度的列举差别，保持文献差异，不重建原始多协变量拟合。

这些差异不影响选用的图1/表F全因死亡Model 4两组数字，两处已一致核对。报告明确其为关联换算、使用跨年龄系数，并不宣称整套论文结果已复现。
