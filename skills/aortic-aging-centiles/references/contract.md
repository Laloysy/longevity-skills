# 产品合同与可行性

1. 用户提供已有、符合预印本 AGT v1 定义的胸主动脉分段平均直径、中心线长度或弓高／弓宽中的至少一项，检查时年龄及参考分层性别。
2. 技能自带作者公开的年龄网格参数子集和百分位计算代码，不要求个人取得队列、模型对象或补充材料，计算时不联网。
3. 报告仅给出对应年龄与性别的百分位、正态等效 z 和参考 P2.5/P50/P97.5；不输出疾病概率、诊断、血管年龄、治疗或随访方案。

本次由 LONGPI_PIPELINE 授权直接实施。所选方法不是可用行为目标预测获益的风险模型，因此不提供 targets/levers。

## 动手前的核查

核查日期：2026-12-03。本机未提供浙江大学全文缓存目录，未复制缓存全文到仓库。

- medRxiv 文章页、全文及补充材料页：直接请求遇到访问验证；通过 Jina 文本转译取得全文及完整附件列表。正文同时由 Europe PMC `https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13370542/fullTextXML` 取得，覆盖 Methods、Results、图注、数据可用性及利益冲突。
- DC1：`356450_file02.docx`（Supplemental Material），medRxiv `/DC1/embed/media-1.docx?download=true` 直接请求 403；不带 query、旧 `/suppl/` 路径同样失败；Jina 返回空文档/about:blank 或 422。CDP 前置检查连接超时，无法完成浏览器下载。**未读到内容，不声明其中没有常数。**
- DC2：`356450_file03.xlsx`（Supplemental Tables），直接下载 403，但 Jina 对发布者附件的文本转译成功，取得目录与 S1–S15 的所有工作表文本；不是仅凭摘要或搜索片段。原始 xlsx 二进制没有成功下载。S6、S14 与作者 CSV 的对应关系已核对。
- DC3：`356450_file04.docx`（PMBB leadership），通过附件文本转译读到团队及贡献；Europe PMC 的 supplementaryFiles ZIP 另含 `media-3.docx` 与正文图像，不含 DC1/DC2。
- 已克隆论文指定 `cams2b/aortic_geometry_toolkit`，读取主 README、`docs/README_v1.md`、`aging_charts/README.md`、参数 CSV、`compute_centile.py`、`validate_curves.py`、相关 v1 测量代码。参考计算用的所有分布参数和插值规则均已公开，无需推断或重建。
- CT-RATE Hugging Face 数据集页已读取，实际数据需要申请同意并认证；没有下载个体 CT。PMBB 的访问要求见论文 Data Availability，个体数据需要机构申请，不是本技能的计算依赖。PheCodeX 和 riskRegression 是论文疾病分析的通用依赖，不包含本技能所需年龄曲线参数，也不用于本技能。

DC1 不可读影响完整补充方法核查，但**所选十项百分位计算没有缺少的参数**，因此可以实现并明确保留限制。未因附件不可读而推断疾病模型参数是否在该文件中。

## 冻结数据与算法

作者：Cameron A. Beeche 等；源仓库 `https://github.com/cams2b/aortic_geometry_toolkit`。
冻结提交：`1e83c6dfd061118353792ee5b72cdeb8b9c374d3`。

- `aging_charts/aorta_centile_curves.csv` 的源文件 SHA256：`bceb56de62840c5b83b5828c8d757edf8c5ed5844a2af3372e447be8f516c34d`。
- 本地 `data/reference_curves.csv` 只保留 SKILL.md 列出的十项原始行；不改数值、不重拟合、不重采样，保留原始 CSV 行字节。6500 行 = 10 项 × 2 性别 × 325 年龄网格点，18–99 岁，步长 0.25 年。子集 SHA256：`e84cff3dbfc2aa4dc008108330c4fd731f6d2f6bb457a3b6cac78bfbc434eb24`。
- 列为 `phenotype, sex, age, family, mu, sigma, nu, tau, c2.5, c5, c10, c25, c50, c75, c90, c95, c97.5`。四个参数列完整；BCCGo 不使用 tau，其 NA 不是缺参数。
- `scripts/aac_reference.py` 是作者 `aging_charts/compute_centile.py` 的逐字副本，仅文件名改变。SHA256：`5168311824c684fd6a2258c0841ecec2c9079565178cd74637e0070fda82b2d1`。上游 LICENSE 原样保留为 `references/UPSTREAM_LICENSE.txt`。
- 数据和该代码均为 CC BY-NC 4.0，许可来源是仓库 LICENSE；本技能明确署名、标明数据子集变化，不将其当作仓库自身宽松许可数据。非商业限制持续有效。

作者方法在相邻年龄之间对 mu/sigma/nu/tau 分别线性插值，不外推。
选择总体固定效应参考，排除研究随机效应，不能自行补一个医院／扫描仪偏移。
所选弓高为 BCCGo，其余九项为 BCTo。Box-Cox 标准化为
`((x/mu)^nu - 1)/(nu*sigma)`，nu 为零附近使用 `log(x/mu)/sigma`。
按作者代码用 Normal 或 Student-t(tau) 的截断支持区间重新归一化 CDF；不能省略截断项。
百分位为 CDF × 100，z 是标准正态分位数，不是直接的 Box-Cox 变换值。
作者的数值常量 `_EPS=1e-7` 用于 nu 近零判断及尾部概率裁剪，因此 z 在极端尾部封顶；报告尾部用 `<0.01` / `>99.99`，不声称精确极端排名。

所有生物学参数均来自冻结 CSV；输入合理范围是产品错误保护，不是论文阈值。
十项单位均为 cm，mm → cm 因子为 0.1，按 skillkit 与 schema 单位表核对。
不使用 LOINC，以免将手工或超声单层直径误映射到 AGT 分段平均直径。
没有根据正文舍入数值反推参数。

## 测量定义与范围

十项选自可解释的一阶尺寸表型，涵盖整体、升段、弓段、降段的平均直径与中心线长度以及弓高／弓宽。
这是一阶尺寸子集，不宣称实现全部 38 项；曲率、扭率、偏心率、面积、体积及分支角不属于本版合同。
平均直径来自距离变换半径，不是主动脉最大直径；中心线长度不是端点直线距离。
升段为主动脉根部到头臂干起点，弓段为头臂干到左锁骨下动脉起点，降段至 T12。
正文还描述分支标志缺失时的几何回退分段，因此必须核对实际导出的 AGT 部位名称，不能凭报告一个“主动脉直径”猜测。

当前作者 README 明确说 2026 年 12 月的 `aorta_processor_v2.py` 与预印本不完全一致，直径改为垂直截面测量，弓高／弓宽等被移除。
这里的 `agt-preprint-v1` 指作者 README 中的 v1 (`aorta_processor.py`)，不按该文件内部旧版号“v2.1”解释。
用户未确认方法时退出 3。不要自动把 AGT v2 输出或普通 CT 报告套入该曲线。

## 复现记录

先写 `tests/test_manifest.py` 的纸面预期值测试，再加入计算代码与冻结数据。

- DC2 S6：女性 18 岁升主动脉平均直径 P2.5 = 1.41650920946926 cm、P50 = 1.91262210999604 cm、P97.5 = 2.36306555324402 cm。
- DC2 S6：女性 18 岁弓高中位数 0.274204279122914 cm。
- 正文 Results/Global aortic aging patterns：整体直径男性 18/86 岁中位数 1.83/2.70 cm，女性 1.64/2.42 cm。仅此两位小数示例用 0.005 cm 的舍入容差；S6 用 1e-10 cm。
- S6 测试同时检查给定参考值逆算到印出的 2.5、50、97.5 百分位，容差 1e-7 个百分点。
- 另遍历冻结表所有行和九个表列百分位，验证分布参数与表列输出一致；这是公开数据一致性检查，不替代论文示例或临床验证。

即使示例复现，`validation.status` 仍为 `draft`，`gap_zh` 以“预印本，未经同行评审”开头，并保留复现 examples。

## 报告边界

边界: 预印本，未经同行评审；百分位仅表示相对参考人群的位置，不是患病概率、血管年龄或诊断，不能据此开始或停止药物，也不能决定手术或复查方案。
