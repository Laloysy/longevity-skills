# Longevity Skills

长寿与抗衰相关 Agent Skills 的集合，也是面向 Agent 的长寿方法库。每个 skill 单独一个目录，放在 `skills/<name>/`，目录名是方法名。原始论文和 PDF 不在这个仓库里。

仓库自己的代码、技能说明和工具用 [MIT](LICENSE) 许可；从论文和上游项目带进来的文件和数据保留各自的许可，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。每条个人读出都标明它属于哪一类、来源是什么，见下面「标签」一节。

## 给 Agent 的快速入口：`longevity` 命令

一个命令行和一个 MCP 服务，覆盖这个库的全部用途：找方法、按论文算个人读数、查证据、判断指标变化是不是超出个体波动。输出都是 JSON；单位、范围、验证状态和来源的检查由引擎执行，任何 Agent 调用都一样。

```bash
python3 longevity find 我的生物年龄是多少                          # 在仓库检出里直接运行
python3 longevity run ckd-epi-2021-egfr --age 62 --sex female -m '肌酐=78 umol/L'
python3 longevity evidence NMN
python3 longevity change --marker 收缩压 --before 138 --after 131
uv tool install git+https://github.com/zwbao/longevity-skills      # 或者装成命令：longevity …
```

用法、MCP 配置和精简接入技能见 [docs/lk-cli.md](docs/lk-cli.md)。

## 这个仓库给 Agent 提供什么

| 文件 | 内容 |
| --- | --- |
| `skills/<name>/SKILL.md` | 给 Agent 读的说明和命令。 |
| `skills/<name>/skill.json` | 机器可读的清单：分级、物种、证据类型、意图、论文信息、入口脚本、每个输入的 LOINC、单位、可换算单位和合理范围、输出。schema 在 `schema/skill.schema.json`。 |
| `catalog.json` | 全部技能的索引（由 `skill.json` 生成），加上意图定义和证据库计数。Agent 和 dsh-plugin-longpi 读这一个文件就够。 |
| `intents.json` | 用户会怎么问（我的生物年龄、甲基化年龄、某个补剂有没有用……）对应到哪些技能。 |
| `skills/longevity-evidence/data/claims.jsonl` | 从收录论文冻结名单里抽出的实体和论文对它的说法，按人群、动物、细胞标注。`kind` 区分对这个实体的发现（finding）和论文名单里的一项（list_member）；每行都来自全文（`source.access: fulltext`），全文打不开的论文不收。由 `longevity-evidence` 技能查询，查询结果同时列出 `data/effects.jsonl` 里的试验平均效应。 |
| `registry/papers.jsonl` | 每周流水线看过的每篇论文（DOI 已规范化、唯一），以及它的去向：技能、证据、只收录或拒收。也是文献索引。 |

## 标签

个人助手（LongPi 的教练和分析师）把每一条输出标成下面一类，写明来源；没有标签、没有来源的内容不输出：

| 标签 | 是什么 | 本仓库里的例子 |
| --- | --- | --- |
| 测量 | 化验、家庭测量，原样转述 | 技能报告里照抄的体检行 |
| 已发表模型 | 按论文的公式、系数或切点算出的读数 | A 类技能，例如表型年龄、eGFR、China-PAR |
| 按《指南名》的标准 | 诊断性结论，只按指南写明的标准 | 由分析师按指南规则生成，本仓库不出 |
| 《指南名》推荐 | 用药建议，照录指南原文 | 由分析师按指南规则生成，本仓库不出 |
| CPIC 指南 | 用药基因结果，照录 CPIC 原文推荐（含剂量调整的写法） | `cpic-pharmacogenomics` 加 `--include-cpic-text` |
| 统计模型估计 | 个人反应预测，写明模型的假设和区间 | 用 `data/effects.jsonl` 的试验平均效应 |
| AI 判断 | 没有以上来源、由模型推理给出的内容，置信度只能是低或很低，和其他类别分开写 | — |

诊断性结论、用药建议（含剂量）和个人反应预测，只能作为带标签、带来源的条目输出。剂量只照录指南或 CPIC 原文，否则标为 AI 判断。急症先拨打 120。

技能自己的报告不下诊断，也不替人决定开始、停止或更换药物：B 类查表、C 类只收录，都不是这个人的结论；`cpic-pharmacogenomics` 只照录 CPIC 原文，由医生或药师决定怎么用。

## 分级

- **A**：用这个人自己的测量，按论文印出的公式、系数或切点算出个人读出。每个 A 类技能在 `skill.json` 的 `validation` 里登记怎么核对过，`validation.status` 只有三种：
  - `reproduced`（显示为「已复现论文」）：复现了论文印出的数字，登记原文、位置和断言它的测试；
  - `reproduced_secondary`（显示为「已与独立实现核对」）：论文没有印出示例值，已与至少两个独立实现逐例对上，或与论文印出的人群汇总量对上，登记每个实现的版本或提交号、比对的数和测试；不能说成复现了论文；
  - `draft`（显示为「仍在验证」）：还没核对上，`gap_zh` 写明缺什么、在哪里找过。

  `catalog.json` 的 `validation_label_zh` 就是上面括号里的显示用语。
- **B**：人群研究里点名的基因、蛋白、化合物或方向，个人报告只做查表；或者论文的模型没有公开，脚本只做简单算术。名单同时进证据库。
- **C**：动物、细胞实验，或者输入只能是队列统计量。只收录，不参与个人问题的调度。
- **tool**：包装已发布的程序或数据库，以及本仓库的证据库。

每个 `SKILL.md` 的 description 第一句写明分级（例如 `Tier C index only (mouse study): …`），C 类正文开头另有一段「只收录」说明。这两处由 `lsk build` 按 `skill.json` 生成，只读 SKILL.md 的 Agent 也能看出哪些技能不能用来回答个人问题。

## 报告

个人读出只重算一个人。用户交自己的测量、现用药和体检。技能自行使用论文和补充表里已经公布的数字，不向用户要 GEO、STRING、参照队列或 PDF。

报告只使用论文写明的式子、切点或名单。队列里的风险比、Z 和没有截距的系数留在论文里。实验剂量不是用法。名单里没有某个名字，不是停用的理由。体检不增删方法算出的名单。

声明了输入的技能用 `scripts/skillkit.py` 检查输入：用键名写的行带着键名里的单位；用化验单叫法写的行按输入的单位读，除非这一项声明了必须写单位（例如 CRP 的 mg/L 和 mg/dL）；只换算 `skill.json` 声明过的单位；超出合理范围就停下并说明原因，退出码 3。算完写 `out/report.md` 和 `out/result.json`。

## 维护

```bash
python3 -m tools.lsk check        # 所有一致性检查（CI 同款），包括 agent/skills/longevity 里教练和深度分析点名的技能
python3 -m tools.lsk test         # 每个技能的测试，一个技能一个进程
python3 -m tools.lsk build        # 重新生成 catalog.json、下面的技能列表、旧格式注册表和各技能里的共享文件
python3 -m tools.lsk test --changed origin/main   # 只测相对 main 改动过的技能
python3 -m tools.ci.guard          # 引擎、技能、文档和测试里不得有基准题号、考卷用语、"答不确定"的写法、选项区间措辞和基准成绩，运行时代码和 agent/ 里不得出现基准名；本机有基准文件和排除名单时另做 60 字以上片段的哈希比对和测试个体编号（SEQN、GSM、GTEx 供体）扫描（CI 用 --no-overlap 跳过这两项）
python3 -m pytest -q tools/tests tests/coach tests/deep   # 引擎、教练、深度分析的测试
```

`data/` 里是个人助手用来判断干预效果的两张参考表，每个数字都带出处：`biological_variation.json` 是个体内生物变异（判断两次检查的变化是不是超出正常波动；每个数都来自期刊论文，`cvi_source.quote` 附印着这个数的原文，`lsk check` 核对数字都在引文里），`effects.jsonl` 是干预对指标的试验平均效应（附原文引文；`verified_by` 写明是人核对过（`person`），还是由脚本对照原文引文核对了数字（`quote_match`，插件显示为「尚未人工复核」）。`lsk check` 要求引文是一段连续原文、包含效应值和置信区间、写出指标名，负的效应在引文里看得出是下降）。每周更新论文的自动化 agent 按 [docs/AGENT_PROMPT.md](docs/AGENT_PROMPT.md) 执行。

`skillkit.py` 和 `paper_card.py` 的标准副本在 `tools/skillkit/`，各技能里是复制件，`lsk build` 负责同步，CI 检查不能漂移。新技能走 pull request：CI 重建生成文件、跑检查和全部测试，并在能读到 dsh-plugin-longpi 时跑调度回归。每周一发布一个版本（`VERSION`、tag `v<年>.<周>.<n>`）。

## 安装

- **Claude Code**：`/plugin marketplace add zwbao/longevity-skills`，再 `/plugin install longevity-skills@longevity-skills`。之后每次 `/plugin marketplace update` 拿到最新一周的版本。这个插件的来源是 `skills/` 目录（许可文件 `LICENSE`、`THIRD_PARTY_NOTICES.md` 由 `lsk build` 复制进去），仓库的 `tests/` 不随插件分发。
- **Cursor**：把 `~/.cursor/skills/<name>` 指到本仓库里的对应目录（不要写到 `~/.cursor/skills-cursor/`）。只想要个人读出时，只链接 `catalog.json` 里 `tier` 为 A 或 tool 的目录。
- **其他 Agent**：读 `catalog.json`，按 `tier`、`validation_status`（显示时用 `validation_label_zh`）和 `inputs` 选技能。
- **只要一个入口（推荐给个人助手）**：Claude Code 安装插件 `longevity`（`/plugin install longevity@longevity-skills`；先装好 `longevity` 命令）。它只有一个技能 `longevity` 和 MCP 服务：`agent/skills/longevity/SKILL.md` 开头一张决策表，每行一条命令；会员长期陪伴（原 longevity-coach）在 `agent/skills/longevity/coach/`，整套多组学深度分析（原 longevity-analyst）在 `agent/skills/longevity/deep/`，两者都不是单独的技能，宿主只看到一个入口。Codex、Cursor 的清单在 `agent/.codex-plugin/`、`agent/.cursor-plugin/`；其他 Agent 用 `npx skills add zwbao/longevity-skills --skill longevity`、`longevity` 命令或 `longevity mcp`，见 [docs/lk-cli.md](docs/lk-cli.md)。

## 许可

代码和文档：MIT，见 [LICENSE](LICENSE)。第三方文件（GPL-2.0、BSD-3、MIT 的上游文件，HAGR DrugAge 的 CC BY 3.0 数据，CC BY 4.0 文章的表格）和来自非开放获取文章的系数摘录，逐项列在 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。权利人希望更正署名或移除，请开 issue。

<!-- skills:begin (generated by python3 -m tools.lsk readme; edit skill.json instead) -->

## 工具与证据库

这些目录包装已发布的程序、数据库或本仓库的证据库，不是把一篇论文重算成一个人的读出。

- `skills/ai4l/` — AI4L 1.3.29（forever-healthy/AI4L c3ea3e9）。按 Forever Healthy 的协议写干预证据综述。已有 Evipedia 综述时先引用综述。
- `skills/biomcp/` — BioMCP v0.9.0（genomoncology/biomcp a450303）。检索文献、基因、变异、试验、药物、疾病和通路。本机需要 biomcp。
- `skills/epiage/` — epiage-skill（gangchen/epiage-skill fcf4e3b）。离线读一份血液甲基化 β 值文件，算 25 个衰老时钟和 10 个暴露组与健康分值（另有 2 个上游暂停）。
- `skills/evipedia/` — Evipedia 0.1.30（forever-healthy/evipedia-mcp b94febd）。已发布的干预证据综述。
- `skills/longevity-evidence/` — 收录论文里点名的药物、补剂、基因和干预的说法，按人群、动物、细胞分组查询，每条带出处。
- `skills/opengenes/` — OpenGenes 0.2.0（longevity-genie/opengenes-mcp 02accbd）。寿命干预、衰老标志和人类长寿相关变异。只读 SQL。
- `skills/pyaging/` — pyaging 0.5.2（lucascamillomd/pyaging edb1b37）。在用户提供的特征矩阵上运行衰老时钟。
- `skills/synergy-age/` — SynergyAge 0.1.0（longevity-genie/synergy-age-mcp af1f1fc）。模式生物基因互作对寿命的影响。只读 SQL。

## 临床年龄与可穿戴

- `skills/accelerated-biological-aging-risk/` — 九项血液指标和实足年龄的表型年龄。
- `skills/ageing-clocks-digital-twins/` — 同一时钟多次生物年龄的波动（只算差值，不算新的生物年龄）。（名单类）
- `skills/aging-biomarker-framework/` — 把你已经算好的时钟预测年龄减去实足年龄（简单相减），再标出这个时钟在论文评测里的队列结果。（名单类）
- `skills/biological-aging-generational-shifts/` — 你交来的 PhenoAge 减去年龄的未标准化差和出生年；不是论文的标准化年龄差。（名单类）
- `skills/blood-protein-assessment/` — 研究用：把已在一批样本内秩逆正态变换、缩放好的血液蛋白量乘论文系数加总；单个人的化验值没法直接套，糖化血红蛋白只作对照。（名单类）
- `skills/face-aging-rate-cancer/` — 你交来的两次面容年龄之差除以相隔年数；不从照片算面容年龄。（名单类）
- `skills/fasting-mimicking-diet/` — 两次已经算好的生物年龄相减（不从化验重算生物年龄）。（名单类）
- `skills/life-cycle-biological-clock/` — 常规化验对照论文点名的时钟指标（不算生物年龄）。（名单类）
- `skills/principal-component-clinical-aging/` — 用常规化验、血压和健康问卷算 LinAge 临床衰老年龄。
- `skills/sleep-chart-biological-ageing/` — 睡眠小时数落在论文的短、正常还是长睡眠组（不算生物年龄差）。（名单类）
- `skills/wearable-aging-clock/` — 把你已拿到的腕部脉搏波年龄减去实足年龄；不从脉搏波算年龄。（名单类）

## 甲基化

- `skills/blood-epigenetic-intrinsic-capacity/` — 血液甲基化芯片的 91 个位点 β 值，按论文补充表 1 算甲基化内在能力（认知、行走、情绪、感官和活力的综合）。
- `skills/calerie-methylation-clocks/` — 限食试验里的时钟数值。（名单类）
- `skills/epigenetic-clock-reliability/` — 同一个时钟两次年龄的差，只做相减，不计算论文的主成分时钟。（名单类）
- `skills/epigenetic-frailty-risk-score/` — 甲基化数值，可带衰弱指数。
- `skills/nanopore-parent-origin-methylation/` — 已标准化的甲基化套论文系数，或两数相减（个人原始甲基化比例做不出标准化）。（名单类）
- `skills/omniage-mitotic-clonal-hematopoiesis/` — 探针甲基化对应的干细胞分裂次数。
- `skills/semaglutide-epigenetic-aging-trial/` — 同一时钟第 32 周减基线（只做减法，旁边附论文组间差）。（名单类）
- `skills/time-seq-dna-methylation/` — 血液甲基化百分比。

## 蛋白、代谢与器官年龄

- `skills/amino-acid-biological-age/` — 八种氨基酸各占总和的比例（不出氨基酸年龄）。（名单类）
- `skills/genetic-architecture-biological-age/` — 把你已经算好的各器官预测年龄减去实足年龄（简单相减）；论文的器官年龄模型权重没有公开，这里不重算。（名单类）
- `skills/longitudinal-serum-proteome-mapping/` — 血清蛋白的记录。（名单类）
- `skills/multi-organ-metabolome-age/` — 你交来的器官代谢组预测年龄减实足年龄；不从代谢物算年龄。（名单类）
- `skills/omicmage-biological-age-multiomics/` — 多组学测定里保留下来的特征。（名单类）
- `skills/oral-microbiome-signatures/` — 已经算好的口腔微生物年龄残差。（名单类）
- `skills/organ-aging-genetic-architecture/` — 点到的器官。这是遗传结构，不是上面的蛋白质年龄差。（名单类）
- `skills/organ-aging-plasma-proteome/` — SomaScan 序列号是否齐套。（名单类）
- `skills/organ-specific-proteomic-aging/` — 给你已拿到的器官蛋白质年龄差z按论文的1.5个标准差分档，并核对蛋白是否在器官时钟名单里；不从蛋白算年龄。（名单类）
- `skills/plasma-proteomic-cellular-aging/` — 已按队列标准化的 SomaScan 蛋白 z 分数套公开系数（个人单份数据做不出 z 分数）。（名单类）
- `skills/plasma-proteomics-brain-immune/` — 研究用：把已在一批样本内 z 分数化的血浆蛋白乘补充表系数得出器官预测年龄，或标出你交来的器官 z；单个人的化验值没法直接套。（名单类）
- `skills/proteomic-aging-clock/` — 你已有的蛋白质年龄减去实足年龄，只做相减，不从蛋白量重算论文的时钟。（名单类）
- `skills/proteomic-clocks-eye-aging/` — 已经算好的 ProAge 或 cProAge。（名单类）
- `skills/structural-signature-plasma-proteins/` — 照录你交来的三个肽段结构可及性；不做阿尔茨海默病分组。（名单类）

## 影像

- `skills/biological-age-ct-cardiometabolic/` — 把腹部CT八项测量放在同性别、同年龄段存活者和死亡者的中位数旁边。（名单类）
- `skills/divergent-white-matter-metabolic/` — 把你交来的预期白质和非典型白质 SUVR 相减；这两个值要用论文自建的脑区掩模从 PET 提取，论文没有给个人切点。（名单类）
- `skills/hemispheric-brain-age/` — 左右脑磁共振测量的侧化指数（左减右除以左加右），不预测半球脑年龄。（名单类）
- `skills/histological-aging-signatures/` — 你交来的组织预测年龄减实足年龄；不从切片算年龄。（名单类）
- `skills/imaging-organ-aging-clock/` — 你已有的影像器官预测年龄减实足年龄（不重算器官年龄）。（名单类）
- `skills/lensage-index-biological-age/` — 把你已拿到的晶状体年龄减去实足年龄，并对照论文提到的5、10、20年三条线；不分析照片。（名单类）
- `skills/lung-parenchyma-aging-clock/` — 用你已经有的肺实质预测年龄和实足年龄相减得出残差；论文的时钟模型没有公开，这里不重算。（名单类）
- `skills/mri-multi-organ-clocks/` — 你已有的某个器官磁共振预测年龄减去实足年龄，只做相减，不跑论文的器官模型。（名单类）
- `skills/retinal-aging-biomarkers-longitudinal/` — 把你已拿到的视网膜预测年龄（或模型给的年龄箱概率）减去实足年龄；不分析眼底照片。（名单类）

## 免疫与炎症

- `skills/ageing-inflammatory-marker/` — 全血图一里的炎症基因，以及 MCU 和 MICU1。（名单类）
- `skills/cd38-recent-thymic-emigrants/` — 初始T细胞的CD38、CXCR3、CD25门控（研究用流式数据）。（名单类）
- `skills/hospital-infection-epilepsy-risk/` — 住院感染距今年数和部位，对照论文的群体比值比（查表，不算个人风险）。（名单类）
- `skills/hsc-inflammatory-memory/` — 补充表九里按 MarkerScore 排在炎症记忆一侧的基因。（名单类）
- `skills/immune-aging-clock-runx1/` — 已有单细胞测序结果时，按论文 Table S3 系数把亚群比例、分亚群表达或 TCR 指标代入；这些输入只有研究级单细胞数据才有。（名单类）
- `skills/immune-mendelian-dementia/` — 痴呆研究里点名的用药类别。（名单类）
- `skills/nicotinamide-riboside-airway-inflammation/` — 两次痰液白细胞介素-8之间的百分比变化（通用算术）。（名单类）
- `skills/senescent-cells-gene-set/` — 一份基因表达表对照的衰老相关基因。（名单类）

## 脑、认知与痴呆

- `skills/biomarker-panels-proteomic-profiling/` — 脑小血管病相关蛋白的符号和数值。（名单类）
- `skills/blood-metabolome-brain-health/` — 中年血液代谢物数值。（名单类）
- `skills/cerebrospinal-fluid-molecular-subtypes/` — 脑脊液蛋白。分型载荷不在已读材料里时，报告停在蛋白读出。（名单类）
- `skills/dissecting-genetic-proteomic-risk/` — 谵妄相关蛋白，以及两个 APOE 位点的基因型。（名单类）
- `skills/hippocampal-neurogenesis-adulthood-ageing/` — 核对年龄和情景记忆比较是否合乎“记忆超常高龄者”的入组写法；不评估大脑。（名单类）
- `skills/neurodegeneration-proteomics-biomarker/` — 神经退行相关血浆蛋白的符号和数值。（名单类）
- `skills/plasma-proteome-dementia-biomarkers/` — 痴呆相关血浆蛋白的符号和数值。（名单类）
- `skills/plasma-proteome-future-dementia/` — 四个血浆蛋白的数值。梯度提升树的权重没有印出。（名单类）
- `skills/proteomic-apoe-alzheimers-signatures/` — e2 或 e4，以及蛋白符号。（名单类）
- `skills/serum-proteomics-apoe-signatures/` — APOE 基因型，可带四个血清蛋白。（名单类）
- `skills/ulk1-autophagy-alzheimers/` — 两次血清或脑脊液 ULK1 之间的百分比变化（通用算术），并列出论文点名的化合物。（名单类）
- `skills/vulnerable-brain-regions/` — 自己报告了的脆弱脑网络因素。（名单类）

## 衰弱与死亡风险

- `skills/circadian-frailty-older-adults/` — 用最活跃十小时和最不活跃五小时的活动量算相对振幅，并把两道疲劳题相加；不判断衰弱。（名单类）
- `skills/environmental-genetic-aging-mortality/` — 暴露回答。（名单类）
- `skills/epigenetic-frailty-risk-score/` — 见「甲基化」。
- `skills/genome-wide-proteomics-frailty/` — 已经算好的医院衰弱风险分。
- `skills/metabolomic-frailty-subtypes/` — 十一项核磁代谢物离哪个已发表亚型均值最近（近似，不是论文的分型）。（名单类）
- `skills/one-year-mortality-aging-marker/` — 年龄和性别。一年死亡概率的回归系数没有印出。（名单类）
- `skills/plasma-protein-risk-score/` — 按论文系数把你交来的标准化蛋白值加权求和，可算足跟超声骨密度；不是你的骨折风险。（名单类）
- `skills/sleep-study-life-expectancy/` — 你已有的睡眠年龄估计减去实足年龄，只做相减，不跑论文的深度网络。（名单类）

## 线粒体

- `skills/blood-mtdna-mutation-accumulation/` — 60 岁以后的重链替换类型，以及正文点名的克隆性造血基因。（名单类）
- `skills/mtdna-copy-number-heteroplasmy/` — 把你已有的线粒体变异异质性、拷贝数和污染比例按论文的质控切点分档；不算校正拷贝数或风险。（名单类）

## 营养感应

- `skills/ampk-gamma1-refeeding-longevity/` — 八个多维预后指数分项点数的平均和分档；不从 PRKAG1 表达算任何个人分数。（名单类）
- `skills/trigonelline-nad-precursor-muscle/` — 血清葫芦巴碱。（名单类）

## 自噬

- `skills/ulk1-autophagy-alzheimers/` — 见「脑、认知与痴呆」。

## 骨骼肌

- `skills/human-skeletal-muscle-aging-atlas/` — 点到的细胞或纤维，以及正文里的方向。（名单类）
- `skills/trigonelline-nad-precursor-muscle/` — 见「营养感应」。

## 卵巢与生殖

- `skills/human-ovarian-aging-foxp1/` — 18–28、36–39 或 47–49 岁，以及细胞标志和 FOXP1。（名单类）
- `skills/human-ovarian-aging-multiomics/` — 23–29 或 49–54 岁，细胞比例方向，以及补充表六的基因列。（名单类）
- `skills/ovarian-ageing-cancer-mutation/` — 正文写出的绝经年龄差，以及 PALB2 和 PNPLA8 在补充表里的 Beta。（名单类）
- `skills/testis-transcriptomic-atlas-lifespan/` — 按年龄（可带体质指数）对照睾丸图谱的衰老阶段，只查表，不算分。（名单类）

## 皮肤

- `skills/facial-skin-somatic-mutations/` — NOTCH1、NOTCH2、NOTCH3、TP53 和 FAT1。（名单类）

## 昼夜节律

- `skills/circadian-frailty-older-adults/` — 见「衰弱与死亡风险」。
- `skills/wearable-circadian-aging-biomarker/` — MESOR、振幅、峰值相位和年龄到齐时的 CosinorAge。缺一项就不算。

## 基质、软骨与纤维化

- `skills/elastin-fragments-innate-aging/` — 血清弹性蛋白片段是否落在论文比较的高组或正常组浓度区间。（名单类）
- `skills/single-cell-somatic-mutational/` — 研究用：把单细胞测序得到的每个软骨细胞突变数按覆盖和灵敏度校正成突变负担；普通人拿不到这类数据。（名单类）

## 再生

- `skills/tcell-age-molecular-reprogramming/` — 正文点名的 T 细胞基因和亚群随年龄的方向。（名单类）

## 长寿基因

- `skills/centenarian-longevity-genes/` — 补充表里百岁组过阈值的基因，以及正文点名的基因。（名单类）
- `skills/foxo-oser1-oxidative-lifespan/` — OSER1，以及补充表里的位点和名义关联。（名单类）
- `skills/multiomic-human-longevity/` — 正文表 1 和表 2 里的基因，以及表上的正负号。（名单类）
- `skills/polygenic-gut-metagenomic-risk/` — 病种，可带年龄、多基因分数和菌群分数。（名单类）

## 端粒

- `skills/digital-telomere-measurement-sequencing/` — 一批端粒长度的通用分布统计（不套论文的分类模型）。（名单类）
- `skills/leukocyte-telomere-length/` — 你交来的英国生物银行式 z 标准化端粒放进四分位档；自己测的 T/S 比值不能分档。（名单类）

## 体脂与腰围

- `skills/navy-circumference-body-fat/` — 用身高、颈围、腰围（女性加臀围）按美国海军围度方程估算体脂率，再算腰围身高比、腰臀比，并按国家标准看是否中心型肥胖。

## 心血管

- `skills/china-par-ascvd-risk/` — 收缩压、血脂、腰围、年龄和几个是否项到齐时，按 China-PAR 算中国成人的 10 年心血管病风险，男女都算。

## 用药与基因

- `skills/cpic-pharmacogenomics/` — 基因检测原始数据里的药物代谢基因，对照 CPIC 用药指南看哪些药要先问医生。（名单类）

## 肾脏

- `skills/ckd-epi-2021-egfr/` — 血肌酐、年龄和性别算肾小球滤过率估计值（eGFR），有胱抑素 C 时用肌酐加胱抑素 C 方程，按 KDIGO 分 G1–G5；有尿白蛋白/肌酐比时再分 A1–A3。

## 跌倒与肌肉

- `skills/calf-circumference-decline-falls/` — 用前后两次自己量的小腿围算绝对和相对减少量，按论文切点分档，给出中国老人队列里该档与小腿围没减少者相比的跌倒比值比。

## 饮食与基因

- `skills/nutrigenetic-variant-panel/` — 基因检测原始数据里和喝酒、叶酸、喝奶有关的三个位点，按要求再看 APOE 与血脂。（名单类）

## 只收录，不参与个人调度

下面这些是动物、细胞实验，或者输入只能是队列统计量的方法。它们留在仓库里供检索和科普，个人问题不会调度到它们，除非问题点名了对应的模式生物。

### 甲基化

- `skills/epigenetic-age-single-cells/` — 位点取值为 0 或 1 时的单细胞月龄。
- `skills/epigenetic-aging-naked-mole/` — 26 个位点到齐时的裸鼹鼠血液甲基化年龄。
- `skills/naked-mole-queen-methylation-clock/` — Supplementary Table 20 的甲基化年龄。位点不齐时只保留相对年龄的输入，不补 0。
- `skills/scepiage-single-cell-ageing/` — 单细胞甲基化周龄。
- `skills/stochastic-epigenetic-aging/` — 一个时钟的两个决定系数和一个效应大小。

### 蛋白、代谢与器官年龄

- `skills/blood-based-dna-damage/` — 血液转录本的倍数变化、校正显著性和长度偏倚。
- `skills/transcriptomic-hallmarks-mammalian-ageing/` — 基因表达对照的转录组特征。

### 免疫与炎症

- `skills/cgas-sting-ageing-inflammation/` — 同时带有倍数和校正 P 值、并过扩展数据图十门槛的基因。
- `skills/paracrine-senescence-inflammation/` — 旁分泌衰老里点名的标志和方向。
- `skills/platelet-factors-ageing-cognition/` — 正文点名的血小板因子和炎症标志。
- `skills/ras-titration-senescent-state/` — --system rpe1 或 --system liver 和一个剂量箱。
- `skills/sex-specific-immune-aging/` — 单细胞免疫衰老轨迹。补充材料没有保存多层感知机。

### 脑、认知与痴呆

- `skills/aging-mouse-brain-atlas/` — 小鼠脑区名字。
- `skills/apoe2-pericyte-lipid/` — iPSC 周细胞里 APOE2 对 APOE3 的显著蛋白查表。
- `skills/chromatin-rna-ageing-brain/` — 每个核的短程互作计数。
- `skills/cilia-autophagy-cognitive-resilience/` — 纤毛–自噬轴上的蛋白，以及纤毛长度。
- `skills/gdf11-neuronal-autophagy/` — 血清 GDF11 浓度。
- `skills/mci-cognitive-signatures/` — 轻度认知障碍脑结构特征研究；模型权重未公开，只有论文卡片。
- `skills/mitophagy-inducers-alzheimers/` — 正文点名的线粒体自噬诱导物。
- `skills/neurogenic-aging-clocks/` — 细胞类型，可带月龄和已经算好的预测月龄。
- `skills/neuron-aging-clocks/` — 线虫神经元名字。
- `skills/spatial-mapping-senolytic-targeting/` — 白质里 GAL3 阳性和阴性细胞的表达。

### 衰弱与死亡风险

- `skills/ageing-mortality-tradeoffs/` — 对上的位点的效应类型或 Soma 位点名。
- `skills/butterfly-longevity-slowed-ageing/` — 对上的物种的最长寿命，以及成虫日龄。
- `skills/gompertz-celegans-decrepitude/` — 健康期天数和衰弱期天数的相对比例。

### 线粒体

- `skills/mtdna-cell-level-selection/` — 错义异质性相对约 56% 和约 60% 的位置，以及 UMI 是否达到 64。
- `skills/mtdna-ribonucleotide-inflammation/` — 热图上印出的干扰素刺激基因。
- `skills/senescent-glia-mitochondria-lipid/` — 衰老胶质的标志、爬管高度占瓶高的比例，以及脂质方向。

### 营养感应

- `skills/ampk-aldolase-aldometanib/` — 论文里两次空腹血糖做差的算法。
- `skills/endothelial-cebpb-aep-nampt/` — 内皮 C/EBPβ–AEP–NAMPT 通路里点名的分子和方向。
- `skills/hepassocin-ampk-liver-aging/` — 肝细胞因子 HPS 经 ANXA2–ERK–LKB1 激活 AMPK 的通路清单。
- `skills/insulin-igf-pten-longevity/` — 是不是论文点名的 PTEN 替换。
- `skills/sirt1-hepatocyte-nampt/` — 效应属于依赖肝细胞 SIRT1，还是不依赖。
- `skills/sirtuin2-opc-remyelination/` — 核内量除以总量。

### 老年保护

- `skills/grainyhead-drug-inducible-lifespan/` — 线虫寿命试验里点名的化合物。
- `skills/rapamycin-early-adult-autophagy/` — 绿色荧光面积占肠段总面积的比例；计数到齐时还有弥漫溶菌酶比例。
- `skills/rapamycin-enterocyte-sex/` — 处理后面积除以对照面积，并按雌雄写自噬方向。
- `skills/selective-senolytic-platform/` — 两个浓度都给出时，LC50 除以 IC50。
- `skills/senolytic-car-t-metabolic/` — 两个对照 P 值是否都低于 0.05。
- `skills/senolytic-human-brain-aging/` — 用负的 P 值乘 logfc 的符号给基因排序。

### 自噬

- `skills/chaperone-autophagy-tissue-aging/` — 双阳性点数和 LAMP1 点数都有时，有能力溶酶体的百分比。
- `skills/terpenoid-autophagy-sarcopenia/` — 正文点名的自噬激活物。香芹酚和百里香酚保留斑马鱼实验里的名次。

### 细胞衰老

- `skills/ramanomics-senescence/` — 拉曼组学衰老研究里 p21 阳性细胞差异基因的查表。
- `skills/replicative-senescence-proteome/` — IMR90 复制性衰老显著蛋白的基因和 UniProt 查表。

### 骨骼肌

- `skills/muscle-chaperone-autophagy/` — 伴侣介导自噬里点名的测量。权重列不在已打开的表里。
- `skills/muscle-regeneration-lifespan/` — 单向 FBR 衰老分对照论文里的界值。
- `skills/muscle-regeneration-somatic-mutation/` — 基因名是否落在补充表加粗的小鼠行。
- `skills/senescent-macrophage-muscle-atrophy/` — 总铁减亚铁得到的三价铁。小鼠实验化合物只出现名字。

### 卵巢与生殖

- `skills/cd38-ovarian-aging/` — 20–25 岁或大于 35 岁，以及卵巢相对其他器官的 CD38 和 NAD+ 方向。
- `skills/naked-mole-ovarian-reserve/` — 切片计数按正文的校正因子换成卵巢储备。
- `skills/oocyte-mitochondrial-complex-i/` — 卵母细胞阶段在复合体组装和鱼藤酮存活上的方向。

### 皮肤

- `skills/aged-skin-il36-osteoarthritis/` — IL-36 家族，以及 spesolimab 这个名字。
- `skills/dermal-fibroblast-aging-cytometry/` — 第 5 代或第 15 代；置信度高于 0.50 时保留。
- `skills/hgps-skin-base-editor/` — 等位基因是不是 LMNA c.1824C>T。
- `skills/skin-il17-aging/` — 小鼠周龄落在成年、年老或中和开始的哪一个窗口，以及 Il17 基因。

### 昼夜节律

- `skills/circadian-caloric-restriction-longevity/` — 30% 削减、进食时相和 2 小时或 12 小时窗口对应的实验组别。
- `skills/circadian-insulin-peptide-aging/` — 果蝇日龄是 3 天还是 40 天，以及胰岛素肽基因。
- `skills/circadian-nad-meibomian-aging/` — NAD 浓度相对 HSD3B1 和 HSD3B2 的米氏常数。

### 基质、软骨与纤维化

- `skills/cardiac-ageing-matrix-mechanics/` — 与已发表均值的差，以及软硬和年龄组成的四种基质。
- `skills/ddx5-cartilage-fibrosis/` — delta PSI 和错误发现率是否过正文门槛。
- `skills/foxo3-osteoarthritis-ferroptosis/` — FOXO3 和正文点名的铁死亡相关基因，以及方向。
- `skills/iron-fibrosis-senescence/` — 与 128 个基因的交集，以及纤维化的 ABSENT-MILD 或 MODERATE-SEVERE。
- `skills/urinary-senescence-fibrosis-probe/` — 背景均值加三倍标准差的检出限，以及肽是可切开肽还是对照肽。

### 再生

- `skills/lamin-cysteine-epigenome-reprogramming/` — CTH、CBS、半胱氨酸相关代谢物和组蛋白标记的方向。
- `skills/parabiosis-brain-transcriptome/` — 正文写明方向的基因。双向基因表没有倍数列。
- `skills/parabiosis-noncoding-rna-aging/` — 八个全局衰老 miRNA，以及 Eln、Col1a1 和 Col3a1 的方向。
- `skills/planarian-regeneration-rejuvenation/` — 正文点名的方向。头部面积和全身面积都在时计算相对头大小。

### 长寿基因

- `skills/cell-type-polygenic-regulome/` — 调控子的细胞类型特异性和遗传相关性。
- `skills/human-longevity-progress-review/` — 这项研究没有给出可核对的基因或变异名单。

### 比较生物学

- `skills/bowhead-whale-dna-repair/` — GFP 阳性细胞数除以 DsRed 阳性细胞数，以及人和弓头鲸成纤维细胞的转化组合。
- `skills/mammal-cancer-risk-lifespan/` — 物种的癌症死亡比例。
- `skills/mammal-somatic-mutation-lifespan/` — 隐窝替换数除以年龄，以及补充表里的物种年均替换率。

<!-- skills:end -->
