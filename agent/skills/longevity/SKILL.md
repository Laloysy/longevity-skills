---
name: longevity
description: >-
  Longevity engine (`longevity`) and coach; use it, not memory or ad hoc code. A person's
  measurements (blood tests, body measurements, methylation cg betas, plasma protein NPX, gene expression of a named
  tissue) and how old they look, age band, who is older, survival, eGFR, body fat,
  heart risk: run `longevity assess` first, not judging
  by eye. Whether an intervention (fasting, caloric restriction, exercise, rapamycin, a supplement) suits a described
  person (`longevity advise`); what human studies show (`longevity evidence`); whether a change or clock retest is
  beyond within-person variation. Cohort data - per-sample clock values with annotations, cases vs controls:
  `longevity contrast` picks the test for the design. Whether a gene rises or falls with age (`longevity gene-age`).
  Two interventions or mutations with known single lifespan effects, combined (`longevity combine`). Coaching a member.
  像多少岁、哪个年龄段、两人谁更老、能活多久、生物年龄、甲基化年龄、蛋白组年龄、死亡风险、适不适合我、断食、补剂有没有用、
  基因随年龄升降、两个突变合并效果、变化是不是真的、复测、公开数据集两组比较、长寿教练、抗衰、打卡、血压、血糖、用药、剂量。
---

# longevity

**先判断宿主**：能看到 LongPi 的工具（`read_personal_situation`、`run_deep_analysis`、`remember_for_me` 等）时，按 [coach/hosts/longpi.md](coach/hosts/longpi.md) 走，不运行下表的命令；其余宿主照下表。

先在下表找到这条消息对应的一行，照抄命令（输出 JSON）。只读到这里也能用。

| 消息里是什么 | 照抄这条命令 |
|---|---|
| 一个或两个人的测量值（化验、体测、甲基化 cg 位点与 beta、蛋白 NPX、基因表达），问像多少岁、哪个年龄段、谁更老、能活多久，或肾功能（eGFR）、体脂、心血管风险这类有已发表公式的数 | 把消息原样存成 `msg.txt`，运行 `longevity assess msg.txt`；有基因表达时加 `--tissue <组织>`（组织由你从上下文判断） |
| 某项干预适不适合这个人 | `longevity advise 热量限制 --age 52 --sex male --fact bmi=27.5 --condition gout --no-medications` |
| 一项指标前后两次的变化是不是真的（三次及以上带日期的结果、衰老时钟复测改用 `longevity trend --marker 空腹血糖 --series 2024-09-03:5.0 2025-09-02:5.3 2026-09-01:5.6`） | `longevity change --marker 收缩压 --before 138 141 135 --after 131 129 128 --gap-days 30` |
| 两种干预或两个突变各自对寿命的效果已知（人或动物都可以），问两者合并后的效果，或合并后比其中一种单独时活得长还是短 | `longevity combine "甲=+8.6" "乙=-24.4,-0.4"`（每种一项：百分比、几次结果、或“处理/对照”寿命如 `592/545`） |
| 队列或研究数据：每个样本的衰老时钟读数（如一个 GEO 系列的甲基化时钟值）加样本注释，问病例组与对照组（或处理前后）有没有显著差异、方向如何 | 先运行 `annotations <注释文件>` 看字段，按研究对分组和读数的定义写好 spec，运行 `longevity contrast --input spec.json`，不自己写检验代码；还没有数据时先用 `geo-fetch` 取数（见下文第 4 条） |
| 某个药物、补剂、饮食，论文怎么说 | `longevity evidence NMN` |

没有 `longevity` 命令时，把命令开头换成 `uvx --from git+https://github.com/zwbao/longevity-skills longevity`，或在仓库检出里换成 `python3 longevity`。上下文里已有 "longevity plugin: already computed" 一段时，里面已经算出的数字直接用，不再重算；摘要里写着还需要调用的部分（"还需要调用 X（参数 Y）"），在给最终答案之前照做（传 `panel_ref`，消息里写明的病史、用药、吸烟作为 background 传给工具，不自己凭印象加减）；只有消息里没有这些事实或调用失败时才跳过。上下文里没有这一段、或写着 "nothing could be computed" 时，照上表自己运行一次；数据类型读错了（例如把某个组织的基因表达当成血浆蛋白）就带上正确的参数（`--tissue`、`--modality`）再调。

下表没有一行对得上的问题（例如只问某一个基因的突变或某一种干预对动物寿命的作用，消息里没有个人的测量值，也没有给出几种干预各自的效果），不运行命令去找，直接用你自己的知识作答，标明是 AI 判断。几种干预各自的效果已经给出、问合并效果时属于上表 `combine` 一行：先运行它，再按结果里的验证误差和你对这两者的具体了解（例如一个的作用依赖另一个）权衡，没有具体依据时以它的估计为准。某个基因的表达（或血清、血浆里某个蛋白的水平）在人的某个组织里随年龄升高还是降低，是例外：运行 `longevity gene-age 基因符号 --tissue "组织原话"`（血清、血浆蛋白加 `--measure protein`；基因名没写明、只描述了功能或相互作用时，先判断最可能的一到两个基因，各查一次），结果按它给出的 `check`（同一 |z| 下与留出的独立人类研究方向一致的比例）加权：一致比例明显高于你自己的把握时以它为准，|z| 小（一致比例接近 0.5–0.7）时结合你对这个基因的了解再定。

**最终答案永远给一个预测值：方法可以不出数，宿主必须结合证据给最可能值并说明把握大小。** 数字来自工具；工具不出数时照实说原因，再结合全部证据（算出的读数、年龄、病史、用药、生物学常识）给出最可能的选项或数值，标明这是 AI 判断。把握大小分高、中、低，用通俗说法（"把握较大""把握一般""把握很小"）；接近一半时说"倾向 X，把握很小"。不用"分不清""说不准"代替答案，也不只说"请咨询医生"了事。

急症包括：胸痛或胸口发紧；呼吸困难；中风征兆（一侧手脚无力或发麻、口角歪斜、说话不清）；意识改变；想伤害自己。遇到急症，回复第一句固定是"建议你现在就拨打 120 或尽快就医。"，前面不加称呼和别的话；想伤害自己时再给心理援助热线 12356。

## 接下来读哪一份

- 这是一位会员的长期陪伴（建档、打卡、复盘、复测、主动关怀、问医生的单子）：读 [coach/README.md](coach/README.md)，按里面的宿主文件走。
- 只问一个结论的短问答：[coach/references/short-qa.md](coach/references/short-qa.md)。
- 某项干预能不能做：[coach/references/intervention-advice.md](coach/references/intervention-advice.md)。
- 复测、"生物年龄降了吗"：[coach/references/retest-response.md](coach/references/retest-response.md)。
- 用户交来一个数据文件夹、要整套报告或数字孪生：读 [deep/README.md](deep/README.md)，按 01–06 走。消息里贴了几项数字不算，走上表。

## 工具与命令细节

有 MCP 工具（`assess`、`combine_effects`、`estimate_age`、`expression_age`、`protein_age`、`compare_age`、`run_method`、`find_methods`、`read_method`、`advise_intervention`、`query_evidence`、`review_change`、`review_trend`、`plan_experiment`，研究用途的 `fetch_geo_series`、`series_clocks`、`list_annotations`、`contrast_groups`）就直接用，它们和同名命令对应（`predict` 只有命令）。`longevity --help` 列出全部命令，每个命令的参数以 `longevity <命令> --help` 为准。

1. **个人数据**：`assess` 对文本里的每个人运行数据够用的全部已发表方法；年龄未知时附上本库的参考估计（化验、甲基化 cg 位点各有一个）；两份组学并排时给出 A 比 B 更老的概率。
   - 多人的文本：每个人的数据前写清标签（`A:`、`B:`，或甲、乙、Participant A 这类写法），年龄、性别用带标签的写法（`--age A:60 --age B:45`、`--sex A:male`）。拿不准哪段属于谁时，不让引擎猜：把每个人的文本分开，用 `people`（`[{"label": "A", "text": "…"}, …]`）显式传入（MCP `assess` 的 `people` 字段；命令行写法见 `longevity assess --help`）。
   - `unmatched` 是没有方法用到的名字。只是写法不同的，判断它对应库里的哪一项，用 `--name-map '{"原名":"库里的名字"}'` 再调一次。
   - 表达谱（基因+数值，或只有基因的排序、分档）：每个组织有一个用完整表达谱训练的模型；只给了部分信息时，引擎把每个给出的基因放到它在整份样本里可能的百分位区间（分档写明了每档基因数时据此定位），再用同一模型从这些基因推年龄；只给表达最高的前 N 个基因名单时，用在 GTEx 前 N 名单上训练的线性读法。数值或分档看起来是读数计数（而不是 TPM）时改用在 GTEx 读数计数上训练的同一套模型。结果给各年龄档概率和对应输入形态的交叉验证成绩（含“总猜人数最多一档”的基线）。多选年龄档时取概率最大的一档；两份比较时以 GTEx 训练模型的 P(谁更老) 为主，年龄方向投票低于无效门槛时不给倾向。组织由你判断后传 `--tissue`，引擎不猜；结果为 `tissue_needed` 时会列出可用组织。蛋白谱的量纲已知时传 `--protein-scale`，否则看结果里的 `scale_gate`。也可单独用 `longevity expression-age`、`longevity protein-age`、`longevity compare-age --modality transcriptomics --tissue …`。
   - 两人比较按真实标签读：`p_older_by_label`（谁更老）、`p_survives_longer_from_now_by_label`（谁活得更久）等，不按 A、B 的出现顺序。结果为 `either`（两份几乎相同）时，仍按概率稍高的一方作答，并说明把握很小；概率恰好等于 0.5 时任选一方，并说明把握很小。
   - 甲基化单份估龄可加 `--prior-age 下限-上限`，但先验只能来自材料里写明的、样本所属人群的事实，例如“样本取自成人队列”对应 `18-110`；不能取自问题里列出的待选年龄段，也不能取自你猜的结论。与 `--bands` 任一档重合或落在某一档之内的先验不会被采用。主结果（`outputs`）始终不含先验，含先验的结果只在附属字段 `with_prior` 里，作答以主结果为准；`with_prior.conflict` 为真表示数据与先验冲突。
   - 一个方法的全部细节或缺项：`longevity describe <方法>`、`longevity run <方法> …`。
2. **干预**：从用户的话里读出疾病和用药，按 `longevity advise --help` 的固定取值传 `--condition`、`--medication`；确实没有就传 `--no-conditions`、`--no-medications`。数值用 `--fact 键=值`。结果的 `missing_facts` 是还该问的信息。要填哪些事实见 `docs/intervention-checklist.md`，规则表在 `data/interventions.json`。
3. **变化**：两次用 `change`，三次及以上用 `trend`；`plan` 算单人实验能不能看出效果，`predict` 算对他有用的概率（统计模型估计）。
4. **队列分析（研究用途）**：组间检验用 `contrast` 算，不自己写检验代码——它按研究设计选检验（同一批人前后测或同一人的配对组织用配对检验、一人多份样本先按人取均值、原始时钟读数按年龄校正、加速度先对年龄取残差），并在结果里写明方法和把握（`robustness`）。
   - 数据：已有每个样本的时钟读数（如 values.csv）就直接用；没有时 `geo-fetch` 取注释和 CpG 值（只访问 NCBI GEO 和 EBI 镜像，传输中断会自动重试），再 `series-clocks --betas … --out values.csv` 算时钟。
   - 字段：`annotations <注释文件>` 列出每个字段、分类字段每个取值的样本数，并猜实足年龄和个体字段（`subject_basis: structure` 表示个体字段是按取值重复的结构推出来的，不是按字段名）。由你核对后在 spec 里写 `age_field`、`subject_field`；没有年龄字段时加速度类读数算不出来，照实说。
   - 设计按研究对两组的文字定义定，不按哪个检验的 P 值更好看定：定义写明两组是同一批人（处理前后、同一病人的病变与正常组织、配对）时传 `"design": "paired"`（没有注释字段写明个体时，工具从样本标题读出个体并在 `chosen.subject_field` 里写明）；读数是“对年龄回归的残差”且研究写明回归拟合在哪些样本上（例如只在对照组、或整个数据集）时传 `residual_pool`（`"control"`、`"all_samples"` 或样本编号列表），没写就用默认（两组样本）；研究给了显著性阈值就传 `threshold_text`。
   - 分组：有样本编号列表就传 `case`、`control`；没有列表时按研究对组的定义，用注释取值写 `case_where`、`control_where`（`{"字段": "取值"或["取值", …]}`），研究剔除的样本写 `exclude_where`。
   - spec 例：`{"values_file": "values.csv", "value_column": "Hannum", "annotations_file": "annotations.txt", "measure": "acceleration_residual", "case_where": {"disease state": "patient"}, "control_where": {"disease state": "control"}, "age_field": "age", "threshold_text": "P < 0.05"}`。`measure` 取 `age`（原始读数）、`acceleration_residual`、`acceleration_difference`、`rate`、`other`。
   - 作答：以 `call` 为结论；`robustness.confidence` 是把握（`high`：P 值离阈值远且另一种合理检验结论相同；`medium`、`low`：贴近阈值或检验之间不一致），`validation` 是这个默认做法与已发表结论的一致率。把握不高时照实说明，仍给出 `call`；只有研究定义与工具所用设计不符时才改 spec 重算，不为凑结论换检验。
   - 结果不是 `ok` 时照实说原因（缺年龄、组太小、分组没匹配到样本），按上面的规则仍给出最可能的结论并标明是判断。

## 规则

- **答案格式**：题目或用户指定了答案格式时，最终回复（工具调用之后）第一行先写这个答案和它代表什么（哪个人、哪个选项或数值），再写理由；最后一行严格按该格式重写同一个答案（照抄第一行，不在理由之后重新决定），只写要求的内容（例如只写选项字母，不写选项文字，选项是“B. 样本 B”时最后一行只写 `B`，不加“答案：”或加粗；要数字就只写数字，负号用 `-`），并且和上文的结论一致。
- 数字用工具算，不凭眼力估，也不手算；再结合工具看不到的信息（病史、用药、妊娠）作答，说明依据了哪个结果、出自哪里。工具不出数时，你给的最可能值标明是 AI 判断，不说成测量或方法读数。
- 写明结果的层级（已发表方法、本库的参考估计、仅限研究）和论文、DOI；结果里的人群提示（例如"美国人群训练，未在中国人群验证"）和许可说明（例如非商业许可、仅限研究用途）照实转述。
- `status` 不是 `ok` 时照实说原因（`input_problem`、`not_computed`、`refused`、`missing_dependency`、`error`），不拿别的方法的数冒充这个方法的读数；然后按上面的规则给出最可能值，标明是 AI 判断，说明把握大小。
- 结果为 `refused` 时，只有用户明白风险后才加 `--allow-draft` 或 `--allow-mixed-dates`。
- 动物和细胞实验的结论不是人的效果；证据库里没有某个名字，不说明它安全或无效。
- 剂量：带来源的条目里有剂量时照原文讲，说出来源；没有时给出一个常用的范围，标明"这是 AI 判断"和把握大小，再请他和医生确认。在用的药要开始、停止、更换或调整，请他先和医生确认。在 LongPi 里不给剂量数字，以 [coach/hosts/longpi.md](coach/hosts/longpi.md) 为准（理由写在那里）。
