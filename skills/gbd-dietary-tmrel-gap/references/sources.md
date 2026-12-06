# 原文与可访问性记录

核查日期：2026-12-04。用户说明本机没有浙江大学订阅缓存目录。全文和三份附录从作者机构存档取得，下载在工作区外临时目录，未复制PDF、全文或缓存到仓库。

## 已打开的原始材料

- [DOI / 出版社文章](https://doi.org/10.1016/S0140-6736(24)00933-4)：DOI及Lancet全文入口无法读取，ScienceDirect直接访问403。不能由此判断论文缺乏全文。
- [PubMed记录](https://pubmed.ncbi.nlm.nih.gov/38762324/)：核对作者、出版年、题名、卷期、全文链接、利益冲突和更正关系。PMC11120204入口返回验证码，未将验证码页作为全文。
- [大阪大学OUKA文章及附件清单](https://ir.library.osaka-u.ac.jp/repo/ouka/all/95715/?lang=0)：列出全文、三份补充材料，标注Version of Record及CC BY 4.0。
- [正式全文PDF](https://ir.library.osaka-u.ac.jp/repo/ouka/all/95715/Lancet_403_10440_2162.pdf)：已下载、提取并阅读研究设计、方法、结果及限制、Declaration of interests、Data sharing等。机构封面使PDF页面比正文印出页多一页。
- [附录1](https://ir.library.osaka-u.ac.jp/repo/ouka/all/95715/Lancet_403_10440_2162_Supplementary%20Materials_1.pdf)：已下载及提取；核查总目录、饮食定义表1（170–172页）、输入来源表2、饮食TMREL方法（184–185页）、表8（185–186页）、红肉图6（187页）、表S9（513–515页，饮食行在513–514）。视觉核对表8的186页和表S9的513页。机构封面及附录封面使PDF页数为印出页数加2。出版社对应mmc1.pdf直接访问403，使用机构原始文件。
- [附录2](https://ir.library.osaka-u.ac.jp/repo/ouka/all/95715/Lancet_403_10440_2162_Supplementary%20Materials_2.pdf)：已下载、提取，包含结果图S1–S4及外置结果表S1–S6的名称、说明与入口。外置表并非嵌入PDF，不把无法取得当作空表。
- [附录3](https://ir.library.osaka-u.ac.jp/repo/ouka/all/95715/Lancet_403_10440_2162_Supplementary%20Materials_3.pdf)：已下载、提取，核查作者、机构、贡献目录。不是模型参数文件。
- [更正的作者机构记录](https://research.bond.edu.au/en/publications/erratum-department-of-error-the-lancet-2024-40310440-21622203-s01/)：更正DOI 10.1016/S0140-6736(24)01458-2，说明正文图7风险类别颜色修正；未提供钙TMREL修正。更正PMC11457227入口亦返回验证码。

## 已尝试但未取得的上游数据与代码

- [GHDx代码入口](https://ghdx.healthdata.org/gbd-2021/code)：网页工具及直接下载失败（403）；Jina转文本访问最终返回[一般数据访问政策](https://www.healthdata.org/data-tools-practices/data-access)，没有可供下载的GBD 2021代码。未把该政策页称为代码。
- [GHDx来源工具](https://ghdx.healthdata.org/gbd-2021/sources)：直接访问403；没有下载底层个体或队列资料。
- [GBD 2021风险归因负担及外置表](https://ghdx.healthdata.org/record/ihme-data/gbd-2021-burden-by-risk-1990-2021)：网页工具、直接下载及Jina访问均受阻，后者返回安全验证页。附录2外置表S1–S6未下载。其目录说明分别为人群负担、排除低星级后的负担、SEV、联合PAF、部分RR、风险结局评分；不依赖这些表计算个人端点差值，不声称其中没有个人算例。
- [IHME modeling代码仓库](https://github.com/ihmeuw/ihme-modeling)：经另一篇GBD 2021作者原文定位到此仓库后尝试浅克隆；Git返回无法读取用户名，未取得仓库，不判断其是否仍公开或含何种数据。不是成功克隆或运行。
- web-access的CDP前置检查发现Node和Chrome端口，但代理连接超时。未取得授权浏览器会话；继续使用公开机构存档和静态读取。没有申请登录、发送消息或绕过访问控制。

可行性结论：本技能仅需要印出的饮食暴露定义、适用年龄及参考端点，上述原始附录已逐项给出。没有模型系数或查表缺失需要猜测。未取得的外置人口结果、底层队列和统计代码限制的是独立模型/示例核验，故保留draft；不执行GBD风险或负担模型。女性钙的冲突以来源标识保留两套印出端点，见contract.md。
