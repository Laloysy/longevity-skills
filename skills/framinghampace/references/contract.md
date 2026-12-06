# FraminghamPACE 产品合同

1. 用户提供一人的已质控全血 DNA 甲基化 β 值，基础 CpG ID、数值、单位三列，覆盖作者全部背景位点；不需要个人年龄、性别或队列数据。
2. 技能使用自身冻结的作者模型权重、截距和归一化参照；不让用户找参数、补充表或申请受控队列访问，运行时不联网。
3. 报告允许给出 ElasticNet、Ridge 两个研究性衰老速度读数和输入覆盖率；不能给出临床诊断、个人寿命、疾病概率、干预效果或用药方案。

本合同依据流水线已授权范围实现，不需要另行确认。

## 可行性与材料核查（2026-12-03）

- 本机没有用户所述图书馆缓存目录，未复制缓存全文或 PDF 入库。
- [medRxiv 第二版](https://www.medrxiv.org/content/10.64898/2026.07.07.26357388v2)及其[补充材料入口](https://www.medrxiv.org/content/10.64898/2026.07.07.26357388v2.supplementary-material)：直接访问遇到 HTTP 403；CDP 连接超时，随后通过 web-access 所述 Jina 公开页面读取路径取得补充入口页面。该页 Footnotes 明确说明补充材料未包含于当前预印本，而不是说作者没有做这些分析。
- [PMC 全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC13370530/)和 [Europe PMC fullTextXML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13370530/fullTextXML)已读取。XML 不含 supplementary-material、table-wrap 或 media 元素。
- [Europe PMC supplementaryFiles](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13370530/supplementaryFiles)已完整下载并打开 ZIP 目录；只有正文图 1–5 的 JPG/GIF，共十个文件，不含补充表或方法。
- 查过 medRxiv v1/v2 supplementary-material、v2/DC1 及常见的 media-1.pdf 路径；后两类未取得材料。检索 DOI、方法名与 Supplemental Methods、Supplemental Table 4、DC1 未定位到另一份已发布的补充文件。没有把猜测的文件路径登记成实际补充文件。
- 补充方法、补充表 1–13、补充图 1 **未取得**，不能报告其列名、内容或个人示例是否存在。当前仅用作者代码与模型数据实现个人评分，不能据此声称复现了整篇论文的训练和验证分析。
- [作者仓库](https://github.com/will-marella/FraminghamPACE)已克隆并读取 README、DESCRIPTION、LICENSE、R 目录及两个 RDA 模型；固定提交见 `sources.json`。两个模型所需位点、权重、截距、固定协变量系数、归一化参照均存在且为有限数值，因此个人评分不需要猜测补充表的系数。
- 正文列出的 FHS、CARDIA、HRS、WHI 和 CALERIE 个体数据主要通过受控渠道申请；LOLIPOP 列于 GEO GSE55763。未下载这些队列，不声称复现任何队列统计量。其他时钟与细胞比例估计的比较用软件不属于本技能计算依赖。

## 参数合同

两份模型文件为 `data/WTM_FraminghamPACEa_ENET.rda`、`data/WTM_FraminghamPACEa_RIDGE.rda`。用 `rdata.read_rda` 解码；两个对象各以 `model_names[1]` 索引其字段。原始文件 SHA-256、对象名、提交及提取规则保存在 `sources.json`。

| 发布字段 | 冻结位置 | 使用方式 |
|---|---|---|
| `gold_standard_probes` | `data/model.csv: probe` | 完整、唯一的 14,465 个背景位点 |
| `gold_standard_means` | `gold_standard_mean` | 按原始向量的命名 CpG 对齐，作为目标分布 |
| `model_probes`, `model_weights` | `elasticnet_weight`, `ridge_weight` | 严格按发布顺序配对后按 CpG 保存；ElasticNet 非评分位点的单元格留空 |
| `model_intercept` | `data/parameters.json` | 两模型各自截距 |
| `age_weight`, `female_weight` | 同上 | 保留作者精度；评分时分别乘固定的 0 和 0.5 |
| `model_importance_pct` | 未复制 | 完整背景输入必然覆盖全部评分位点，覆盖率为 100%，不需要权重缺失阈值 |
| `model_means` | 未复制 | 本入口拒绝缺失，不执行作者的填补分支 |

两模型背景位点及其金标准均值已核对完全一致。每个浮点数以能往返 IEEE-754 double 的十进制表示保存，没有拟合或反推常数，没有从其他时钟借用参数。只提取计算必要的事实数据，没有复制整份模型二进制、文章正文或图像。

完整输入路径按 `R/FraminghamPACEaProjector.R`：先取背景位点，以金标准均值向量做目标分位数归一化，再计算 `intercept + sum(normalized_beta * weight) + 0 * age_weight + 0.5 * female_weight`。年龄与性别并不是个人输入。正文概括为去除年龄和性别参数；代码的实际含义是年龄不贡献、性别固定在同一个常量，不能误改成男女分别赋值，也不能漏掉固定的性别项。

目标分位数实现核对过 [preprocessCore 的 qnorm.c](https://github.com/bmbolstad/preprocessCore/blob/master/src/qnorm.c) 中 `using_target` 的等长、无缺失分支：排序目标与样本，样本相等值取平均秩；整数秩取该目标值，半整数秩取相邻两个目标值的均值。不能把整段并列秩对应的目标值都取平均。Python 代码自行实现该规则，未复制该 C 文件。

## 输入与失败合同

所有位点都是比例，单位 `1`，范围包含 0 和 1。百分比通过显式 `%` 乘 0.01 换算；基础 CpG ID 作为别名必须带单位，以防 0–1 内的低百分比被误当 β 值。带 `_beta` 的键本身声明比例语义。只采用可确定的位点 ID 与 β 值叫法，没有杜撰基因别名或 LOINC。

完整输入是本技能的适用范围，严于作者可填补部分缺失的实现。任何背景位点缺失（包括 ElasticNet 未评分的背景位点）、非有限数、错误单位或超范围输入都退出 3，生成 `problems.json`；不生成 `result.json` 并删除上次遗留得分。背景之外的额外位点不参与归一化并在报告中计数。只接受已合并重复探针的基础 ID，不把后缀丢掉后静默覆盖测量。

本方法不是个人能给每个 CpG 设行为目标的风险模型，不实现 `--targets` 或 `levers.json`。不能把可观测到的甲基化变化直接解释为可操纵的干预机制。

## 验证合同

`validation.status = draft`，`gap_zh` 以“预印本，未经同行评审”开头。已读正文、图注、作者 README 与模型文件，并查看正文图 1–5；图中是队列分布、拟合、轨迹及效应量，没有发现“完整个人 β 向量 → 印出的 PACE 值”的示例。补充材料没有随当前预印本提供，不能断言那些未读材料没有示例。

先写了 `tests/test_manifest.py`，再提取参数和实现脚本。测试核对正文印出的 1,123/14,465 位点数、发布模型中的精确常数、冻结文件哈希、将作者参照向量归一化到自身、并列秩规则、单位等价及无效输入退出码。正常输入测试检查输出有有限数、报告与 JSON 一致、比例/百分比两种输入结果相同；**未把本实现输出硬编码为预期个人得分**。位点计数和参数转录检查不是个人评分示例复现，因此 validation 不填伪造的 examples，也不标 verified。

## 授权与边界

上游模型数据、位点和系数受 [作者非商业研究许可](../data/LICENSE.framinghampace)约束；本目录随数据保留完整许可及出处。`redistributable: yes` 指按原许可用于非商业研究的再分发，不是 MIT 授权或不受限的再利用。许可明确保留商业、临床、第三方服务、专利及商标相关权利，本技能不宣称取得额外授权。

边界: 预印本，未经同行评审；这是全血甲基化的研究性衰老速度读数，不是临床诊断、个人寿命预测或治疗效果证明，不能据此开始、停止或调整药物。
