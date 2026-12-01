# 论文与材料核查

Simhal 等，Blood-based PhenoAge may reflect disease burden rather than biological aging in cancer，medRxiv 2026，doi:10.64898/2026.10.15.26365671。2026-10-19 发布 v1，预印本，未经同行评审。PubMed 42996315 的出版类型包括 Preprint。

研究设计：单中心回顾性手术队列，排除术前系统治疗，研究术前血检与术后总生存及复发特异性生存的关联；没有干预随机分配，也没有其他医院的独立验证队列。

全部样本组：四个来源队列 COAD 1,157、RCC 2,735、LUAD 740、TNBC 1,143。完整八项血检分别有 577、1,724、293、755 人；进一步排除 LUAD 52 人和 TNBC 230 人，最终分别为 577、1,724、241、525，合计 3,067。没有独立健康对照组。RCC 有测定 CRP 的子集 211 人，不能加到总样本量；该子集死亡 9 例、复合复发无生存终点事件 12 例。NHANES III 是参数重拟合来源，不是本研究癌症患者的对照；本文未写该次重拟合样本量，不从别的模型移植人数。COAD RSS 少一位，S2(c) 为 576 人；其他 OS/RSS 样本数见该表。图 1 五年死亡计数与 S2/S3 全随访事件数不同，不能混用。

物种：人（human），无其他动物或细胞实验。

利益冲突：GS 收到 Google、Amazon、Apple 的 gifts，并隶属 Apple，作者声明本文工作独立于该隶属关系；JRS 为 ExactRx 顾问；其余作者声明无竞争利益。资助包括 NIH/NCI 的 MSK 支持项目、Princeton Engineering Innovation Grant/Tianaderrah Foundation、MSK Office of the President、HealthTree Foundation，以及 GS 和 JRS 的所列研究资助。

论文声称什么 | 补充表实际有什么 | 公开代码实际算什么 | 同名或相关方法的区别
--- | --- | --- | ---
PhenoAge 在癌症中可能主要反映疾病负担 | S1：术前人群特征和各项中位数；S2：八项与九项对照；S3：判别能力 | 本文作者仓库当前 404，无法验证其队列分析实现 | 不能把模型年龄等同于直接测定的生物衰老
CRP 缺失，因此在 NHANES III 重新拟合八项权重 | S2(a) 列 Term、Units、Eight-component、Nine-component；八项完整权重、年龄项、截距、γ、A、c、S 均已印出 | 所引用的 BioAge 提供 Gompertz 拟合及 120 月死亡评分转年龄过程 | 不等同于九项公式删除 CRP 或把 CRP 填为常数
八项与九项排名相近 | S2(b) 列 Quantity / Value；S2(c) 列 Cancer、Endpoint、n(events)、ρ、Shift、各配方 C 及代表性双项 C | 没有公开可获取的本队列个体输入和预测结果用于复算 | 排名相近不能证明绝对年龄相同；不调用九项实现代替
单个或两个血检组件及等权和可携带相近预后信号 | S3(a) 各癌种 OS/RSS 的 C；S3(b) 成对差值和区间；S3(c) 临床模型增益及区间 | 等权和需训练折内标准化；本文 Cox 模型成品未获取 | 本技能不输出双项、等权或临床模型个人预后分数

## 材料访问记录（2026-12-01）

本机无用户所述图书馆缓存目录；没有把全文、PDF 或下载档案复制进仓库。所需常数仅抄录至 `scripts/presets.py` 和合同表。

- DOI / medRxiv 文章、全文 PDF 和 supplementary-material 页面：直接访问受到页面验证/403 阻挡。
- [PubMed 42996315](https://pubmed.ncbi.nlm.nih.gov/42996315/)：读取文献身份、作者和预印本类型。
- [PMC13738914](https://pmc.ncbi.nlm.nih.gov/articles/PMC13738914/)：HTML 直接访问遇到 reCAPTCHA；通过 [Europe PMC fullTextXML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13738914/fullTextXML) 成功取得并完整读取相同 PMC 文章的正文、Methods、参考文献和补充材料链接。
- XML 只列一个补充文件 `media-1.pdf`（Supplement 1），另有图 1–2。通过 [Europe PMC supplementaryFiles](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13738914/supplementaryFiles) 取得压缩包，全部读取其中 Supplementary Tables S1–S3，并查看图 1–2；GIF/WebP 是相同两幅图的不同格式。S2(a) 另渲染页面人工核对数字。
- [Supplement 1 原始链接](https://pmc.ncbi.nlm.nih.gov/articles/PMC13738914/bin/media-1.pdf)：直接下载遇到验证页，实际文件来自上述 Europe PMC 官方接口。没有把未打开的文件记作空表。
- [OpenAlex DOI 记录](https://api.openalex.org/works/https://doi.org/10.64898/2026.10.15.26365671)：读到 medRxiv 开放副本与预印本版本信息。
- [作者仓库](https://github.com/aksimhal/phenoage)：API 404，git 无法克隆；正文承诺发表时开放。搜索索引曾把名字显示成 phenogage，该拼写同样不可访问；本文 XML 明确链接 phenoage，以 XML 为准。
- [BioAge](https://github.com/dayoonkwon/BioAge)：成功克隆，核对 `R/phenoage_calc.R`、README 的方法来源及示例；公式和版本定位详见合同。未重跑 NHANES 拟合，未把其九项模型数据当成八项复现。

全文 XML 和补充 PDF 没有另外列出 Zenodo、OSF、附录或可直接下载的本研究病例级数据链接。本文所有实际列出的补表已经打开；作者代码不可访问的事实单独保留，不影响 S2 参数可用性的判断。
