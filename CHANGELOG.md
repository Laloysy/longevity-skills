# 更新记录

只记录接入层、引擎和随附技能的改动；每周流水线新收录的方法见 `registry/papers.jsonl`。

## 未发布：两种干预合并后的寿命效应（`longevity combine`）

- **新命令 `longevity combine`（MCP `combine_effects`）**：两种干预或两个突变各自对平均寿命的效果已知（百分比、几次结果、或处理/对照寿命），估计两者合并后的效果。规则在看数据前登记（五个零参数候选：相乘、相加、强者遮盖、短命者主导、相乘与遮盖折中；选 MAE 最低者，与相乘之差的论文聚类 bootstrap 区间含 0 时保留相乘），验证数据为 SynergyAge 的秀丽隐杆线虫记录（1031 条、121 篇论文；果蝇、小鼠记录从不读取；DrugAge 导出无可配对的联用记录）。结果：相乘 MAE 29.5 个百分点（相加 31.8、折中 31.3、强者 37.4、短命者 43.1；参照“取平均”30.0、“无变化”48.0），“合并后是否比某一个单独更长寿”方向一致率 0.81。输出点估计、验证残差给出的 50/80/90% 误差带、对每个单独干预的 P(合并更长寿)（按事先固定的预测差距分档）和全部验证成绩；没有拟合参数。生成脚本 `tools/reference/validate_combine.py`，汇总在 `data/reference/combine_validation.json`。
- **技能文本**：决策表合并“变化/趋势”两行，新增“几种干预各自效果已知、问合并效果”一行；“没有一行对得上就凭知识作答”一段写明此类问题例外；描述加入 `longevity combine` 与“两个突变合并效果”。

## 未发布：两人存活比较的成绩按年龄差与“是否都已去世”给出；蛋白年龄的零点

- **两人存活比较的留出成绩**：以前钩子只给随机成对（多数相差几十岁、或一人仍存活）的一致率约 90%，对年龄相近、两人都已去世（“检查后谁活得更久”即“谁先去世”）的情形严重高估。新增 `tools/reference/check_survival_decedent_pairs.py`（2005–2006 留出、2001–2002 只评估，设定与采用规则运行前写定）：都已去世、年龄差 ≤5 岁时引擎只对 64% / 65%（只年龄性别 54% / 57%），P 0.9–1.0 档只对 83%。`pair_v2.check.by_age_gap` 按两人实际年龄差给出“都已去世 / 可能有人仍存活”两种成绩及按 P 分档，摘要写明此时 P 未校准、应看成绩；哪种适用由宿主按问题判断。条件于 20 年内都死亡的读法与差值逻辑回归都没有达到采用规则，未采用（数字见 docs/clinical-v2.md）。
- **蛋白年龄的零点**：按蛋白中心化（或 z 分数）的数据，0 代表中心化所在队列的平均人，单份数据推不出其年龄。输出新增 `zero_point`；90% 区间与年龄段概率按该队列平均年龄在 45–70 岁之间不确定（标准差 7.2 岁，事先写定）加宽，点估计不变；摘要告诉宿主题面或常识给出队列平均年龄 M 时年龄约为 M + `years_vs_zero_point`。

## 未发布：两人存活比较与面板读取（死亡题诊断）

- **血压单位带空格**：`mm Hg`（中间有空格）以前只读到 `mm`，血压整项被丢弃、各模型按缺失处理，还在“还需要调用”里多出无关提示；现在 `mm Hg` 与 `mmHg` 同样读取。生存模型 v2 的血压另接受 kPa（×7.50062）。
- **人的顺序按各自正文出现的位置**：标题行末尾顺带提到第二个人的标签（其下没有内容）时，以前这个人会排在第一位；现在按每人正文开始的位置排序。结果一直以真实标签作键，只是输出与摘要的先后变了。
- **淋巴细胞百分比的合理范围**：表型年龄的输入 `lymph_pct` 新增 `range_unit_stated`（1–95 %）：写明单位 % 时，急性病常见的 <5 % 不再被当作“读成了绝对计数”而拒算；不写单位时仍按 5–80 % 把关。`skill.schema.json` 增加该字段，skillkit 各副本同步。
- **钩子摘要里的两人存活比较**：分两行写，每行点名更可能的一方和它回答的问题——“检查后存活时间”（谁活得更久、谁先去世）与“去世时年龄”（谁活到更大岁数，现在年长的人占先）；两者指向不同的人时明说原因和各自对应的问法；表型年龄的 10 年死亡风险方向与生存模型 v2 相反时也明说。没有病史用药时的说明改为“没有读取文本里的病史和用药，按同龄同性别同化验的平均处理”。

## 未发布：研究用组间比较的触发与健壮性

实测中宿主拿到"每个样本的时钟读数 + 样本注释，比较两组"这类研究请求时一次也没加载技能，而是自己写 Python 做 t 检验；提示钩子只在消息里有个人测量值时说话，对这类请求和"某干预有没有人体证据、适不适合某人"的问题一直沉默。

- **技能描述**：各项能力并列写出对应命令（`assess`、`advise`、`evidence`、`contrast`），并写明"用命令而不是凭记忆或自己临时写代码"；研究行改为"一项研究或公开数据集里两组样本的时钟读数比较，包括手里已有读数和注释的情况"。决策表这一行的命令改为 `longevity contrast --input spec.json`，第 4 条补齐字段、分组、spec 示例和不出数时的写法。
- **提示钩子**：没有个人测量值时保持沉默；纯文字请求该用哪条命令由宿主按技能描述判断，不在钩子里做关键词路由。
- **`contrast` 按注释定义分组**：没有样本编号列表时，可用 `case_where` / `control_where`（`{"字段": "取值"或[取值…]}`，不分大小写和首尾空格）与 `exclude_where` 从注释里选样本；结果的 `chosen` 写明分组条件与样本数，条件匹配不到样本时返回 `input_problem`（`empty_group`），字段名不存在时列出可用字段。MCP `contrast_groups` 同步，`case`、`control` 不再是必填。
- **`annotations`**：取值不超过 40 种的字段列出每个取值的样本数（`counts`），便于按研究的组定义写条件；找不到实足年龄字段时在 `notes` 里说明加速度类读数无法计算。
- **字段名写法**：`age_field`、`subject_field` 和分组条件的字段接受注释文件里的列名写法（`Characteristics[age]`、`FactorValue [disease state]`、`!Sample_characteristics_ch1 age`）；指定的字段不存在、或一个年龄都读不出时报错并列出可用字段，不再静默按"没有年龄"退回未校正的检验（实测中宿主传列名写法导致年龄全丢、结论翻转）。
- **`geo-fetch` 重试**：连接 NCBI/EBI 时 TLS 中断、连接重置、gzip 流被截断等传输错误每个文件最多重试 3 次（404 等不重试）；值表先写到 `.part` 再改名，传输失败不再留下半截文件。

## 未发布：干预建议修复（v1 审查 B 节）

- **倾向新增 `needs_facts`**：只要还有 avoid 或 caution 级注意事项因缺事实无法判定，就不给"可以考虑"，而是列出要补的事实。
- **证据未覆盖与注意事项分开**：规则新等级 `not_studied`（试验未纳入、说明书"未确立"、监管机构"未评估"），输出在 `evidence_gaps`，不作为禁忌；有证据未覆盖时不把试验获益推到此人身上。规则表 118 条由 caution 改为 not_studied，逐条原因写在 `change_zh`。
- **词与数值**：病史、用药接受常见中英文名称和较宽的词（stroke、diabetes、diuretic 等按 `TERMS` 展开为"有"或"可能有"）；不认识的词使整个列表按未知处理；年龄、BMI、血红蛋白、铁蛋白、血钙按有出处的阈值推出病况（规则表 `thresholds`）；男性不再追问妊娠。化验名读中文与"Fasting glucose"、PSA、eGFR、25-羟维生素 D。
- **规则语义**：雷帕霉素与达沙替尼的 CYP3A4 相互作用按说明书原文区分强效（avoid）与中效/弱效（caution）；条件收窄到引语范围；同一句 NICE 原文在热量限制和间歇性禁食下同为 avoid；队列荟萃分析不再当作随机试验证据；CALERIE 2 等随机试验的体重与心血管代谢危险因素改善记为获益；维生素 D 孕期以可耐受最高摄入量为界。详见 `docs/intervention-checklist.md` 第六、七节。
- 名称：keto、low carb、生酮可直接查到；NAD、senolytic 返回 `ambiguous` 与候选项。

## 2026.45.1

合成一个技能。实测中，宿主列表里技能太多会选错，教练和分析师两个技能互相推诿导致一次也不调用工具，经教练转一道再答题会降分；所以宿主现在只看到一个入口 `longevity`。

- **唯一的技能** `agent/skills/longevity/SKILL.md`：描述中英双语，覆盖四项能力（一两个人的测量值问年龄、年龄段、谁更老、存活 → `longevity assess`；干预适不适合 → `longevity advise`；变化是否超出波动、时钟复测；公开数据集两组比较）和会员长期陪伴。正文开头一张 6 行决策表，每行一条可照抄的命令。新增规则：最终答案永远给一个预测值，方法没出数时照实说原因，再给最可能的选项或数值和一句把握大小。
- **会员陪伴** `coach/`：迁入 longevity-coach 0.4.0（main，3c2f6fb）的人设、示例、references、hosts、data、schema、api、templates、scripts，原 SKILL.md 改为 `coach/README.md`（无 frontmatter，不再是单独的技能）。固定说法、三条底线、主动关怀、提问库全部保留，另加"短时衰老时钟变化"的固定说法。
  - 新增 `references/short-qa.md`（以 expqa 分支为底，第 1 步是 `longevity assess`；补了 LongPi 分支：深度分析发起前不自己运行命令，用 LongPi 的方法库工具或钩子预计算结果）。
  - 新增 `references/retest-response.md`（取自 pr4 分支，删去外部排名和商业措辞；三道门补出处 Sehgal 等，Nat Med 2026，doi 10.1038/s41591-026-04562-9，已在 Crossref 核对标题和作者）。
  - 重写 `references/intervention-advice.md`：先排除就医需要 → 按 `docs/intervention-checklist.md` 填事实 → `longevity advise` → 按 `lean`、`checks`、`missing_facts`、`monitoring` 讲；剂量口径与 `coach/README.md` 的底线一致；保留先生活方式后补剂、何时停。
  - `scripts/noise.py` 改为转发到引擎 `tools/lk/noise.py`（算法本来就是从它原样移植的，原测试在 `tools/tests/test_lk_noise.py`）；文档里的命令改为 `longevity change / trend / plan / predict`。
  - `hosts/standalone.md` 的后台、方法库、证据部分改为本仓库的 `longevity` 命令和 `../deep/`；`hosts/longpi.md` 的禁令扩到"深度分析发起前不运行 `la.py`、`longevity` 命令或任何分析脚本"，并加短问答和干预两行。
  - 提问库的目的 `follow_up` 改名为 `check_in`（含 proactive.md）。
  - 对话评测移到 `agent/evals/`（`longevity` 插件的根目录，`claude plugin eval` 从这里读）；测试在 `tests/coach/`（文件名加 `coach_` 前缀，避免和深度分析的测试重名）。
- **深度分析** `deep/`：迁入 longevity-analyst 0.8.0（只用 main，3b5fee8；不含 expae、pr3 的考题层）的 workflows 01–06、references、scripts（la.py 与 lalib）、data、schema；原 SKILL.md 改为 `deep/README.md`（无 frontmatter）。方法库默认取本仓库根目录，`LONGEVITY_SKILLS_HOME` 仍可覆盖，仓库外再找随 `longevity` 命令安装的库副本；`la.py init` 不再必须传 `--longevity-skills`。身份核对的取值 `cannot_tell` 改名为 `unconfirmed`。测试和公开示例数据在 `tests/deep/`（examples 共约 15 MB，不进插件目录）。
- **去掉考题层**：引擎 `compare` 的 `independent_check` 不再写基准小样本的正确率；`estimate-age` 的说明不再提基准名。引擎和技能里没有题号、选项字母映射、考卷措辞或随访时间点输入。
- **CI 守卫** `tools/ci/guard.py`（测试 `tools/tests/test_ci_guard.py`）：在 `agent/ tools/ data/ tests/` 禁止基准题号、病例集名、考卷用语、`week_6`、`follow_up`、"输出不确定"一类的指令和取值；本机有基准文件时，对整个仓库做 60 字以上片段的哈希比对和 canary 检查，不打印、不写入题库内容。CI 跑前一项和 `tests/coach`、`tests/deep`。
- **清单**：`agent/.codex-plugin/plugin.json`、`agent/.cursor-plugin/plugin.json` 新增，版本和 `VERSION` 一起由 `python3 -m tools.lsk build` 维护；`longevity` 插件在 marketplace 里标为推荐入口。
- `longevity advise --help` 因帮助文字里的 `%` 崩溃，已修。
