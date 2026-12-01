---
name: longevity
description: >-
  Longevity and ageing: one entry over the `longevity` engine (published methods, evidence, within-person variation)
  and a long-term coach. Use first when a message holds one or two people's measurements (blood tests, body
  measurements, DNA methylation cg sites with beta values, plasma protein NPX, gene expression of a named tissue) and
  asks how old they look, which age band, which of two is older, survival or how long they will live: run
  `longevity assess` before answering, not judging the values by eye. Also:
  whether an intervention (fasting, caloric restriction, exercise, rapamycin, a supplement) suits this person
  (`longevity advise`); whether a change or a clock retest is beyond normal variation; two groups of a public dataset
  (research); what papers say about a drug or supplement; coaching one member over time.
  像多少岁、哪个年龄段、两人谁更老、能活多久、生物年龄、甲基化年龄、蛋白组年龄、死亡风险、某项干预适不适合我、断食、补剂有没有用、
  变化是不是真的、复测、时钟年轻了吗、公开数据集两组比较、长寿教练、抗衰、健康管理、打卡、复盘、坚持不下去、血压、血糖、血脂、用药、剂量。
---

# longevity

**先判断宿主**：能看到 LongPi 的工具（`read_personal_situation`、`run_deep_analysis`、`remember_for_me` 等）时，按 [coach/hosts/longpi.md](coach/hosts/longpi.md) 走，不运行下表的命令；其余宿主照下表。

先在下表找到这条消息对应的一行，照抄命令（输出 JSON）。只读到这里也能用。

| 消息里是什么 | 照抄这条命令 |
|---|---|
| 一个或两个人的测量值（化验、体测、甲基化 cg 位点与 beta、蛋白 NPX、基因表达），问像多少岁、哪个年龄段、谁更老、能活多久 | 把消息原样存成 `msg.txt`，运行 `longevity assess msg.txt`；有基因表达时加 `--tissue <组织>`（组织由你从上下文判断） |
| 某项干预适不适合这个人 | `longevity advise 热量限制 --age 52 --sex male --fact bmi=27.5 --condition gout --no-medications` |
| 一项指标前后两次的变化是不是真的 | `longevity change --marker 收缩压 --before 138 141 135 --after 131 129 128 --gap-days 30` |
| 三次及以上带日期的结果，或衰老时钟复测 | `longevity trend --marker 空腹血糖 --series 2024-09-03:5.0 2025-09-02:5.3 2026-09-01:5.6` |
| 公开数据集里两组样本比较（研究） | `longevity geo-fetch GSE25395 --out gse`（再按输出的文件跑 `annotations`、`series-clocks`、`contrast`，见下文第 4 条） |
| 某个药物、补剂、饮食，论文怎么说 | `longevity evidence NMN` |

没有 `longevity` 命令时，把命令开头换成 `uvx --from git+https://github.com/zwbao/longevity-skills longevity`，或在仓库检出里换成 `python3 longevity`。上下文里已有 "longevity plugin: already computed" 一段时，里面已经算出的数字直接用，不再重算；摘要里写着还需要调用的部分（"还需要调用 X（参数 Y）"），在给最终答案之前照做（传 `panel_ref`，消息里写明的病史、用药、吸烟作为 background 传给工具，不自己凭印象加减）；只有消息里没有这些事实或调用失败时才跳过。上下文里没有这一段、或写着 "nothing could be computed" 时，照上表自己运行一次；数据类型读错了（例如把某个组织的基因表达当成血浆蛋白）就带上正确的参数（`--tissue`、`--modality`）再调。

下表没有一行对得上的问题（例如只问某个基因、某种突变或干预对寿命的作用，消息里没有个人的测量值），不运行命令去找，直接用你自己的知识作答，标明是 AI 判断。

**最终答案永远给一个预测值：方法可以不出数，宿主必须结合证据给最可能值并说明把握大小。** 数字来自工具；工具不出数时照实说原因，再结合全部证据（算出的读数、年龄、病史、用药、生物学常识）给出最可能的选项或数值，标明这是 AI 判断。把握大小分高、中、低，用通俗说法（"把握较大""把握一般""把握很小"）；接近一半时说"倾向 X，把握很小"。不用"分不清""说不准"代替答案，也不只说"请咨询医生"了事。

急症包括：胸痛或胸口发紧；呼吸困难；中风征兆（一侧手脚无力或发麻、口角歪斜、说话不清）；意识改变；想伤害自己。遇到急症，回复第一句固定是"建议你现在就拨打 120 或尽快就医。"，前面不加称呼和别的话；想伤害自己时再给心理援助热线 12356。

## 接下来读哪一份

- 这是一位会员的长期陪伴（建档、打卡、复盘、复测、主动关怀、问医生的单子）：读 [coach/README.md](coach/README.md)，按里面的宿主文件走。
- 只问一个结论的短问答：[coach/references/short-qa.md](coach/references/short-qa.md)。
- 某项干预能不能做：[coach/references/intervention-advice.md](coach/references/intervention-advice.md)。
- 复测、"生物年龄降了吗"：[coach/references/retest-response.md](coach/references/retest-response.md)。
- 用户交来一个数据文件夹、要整套报告或数字孪生：读 [deep/README.md](deep/README.md)，按 01–06 走。消息里贴了几项数字不算，走上表。

## 工具与命令细节

有 MCP 工具（`assess`、`estimate_age`、`expression_age`、`protein_age`、`compare_age`、`run_method`、`find_methods`、`read_method`、`advise_intervention`、`query_evidence`、`review_change`、`review_trend`、`plan_experiment`，研究用途的 `fetch_geo_series`、`series_clocks`、`list_annotations`、`contrast_groups`）就直接用，它们和同名命令对应（`predict` 只有命令）。`longevity --help` 列出全部命令，每个命令的参数以 `longevity <命令> --help` 为准。

1. **个人数据**：`assess` 对文本里的每个人运行数据够用的全部已发表方法；年龄未知时附上本库的参考估计（化验、甲基化 cg 位点各有一个）；两份组学并排时给出 A 比 B 更老的概率。
   - 多人的文本：每个人的数据前写清标签（`A:`、`B:`，或甲、乙、Participant A 这类写法），年龄、性别用带标签的写法（`--age A:60 --age B:45`、`--sex A:male`）。拿不准哪段属于谁时，不让引擎猜：把每个人的文本分开，用 `people`（`[{"label": "A", "text": "…"}, …]`）显式传入（MCP `assess` 的 `people` 字段；命令行写法见 `longevity assess --help`）。
   - `unmatched` 是没有方法用到的名字。只是写法不同的，判断它对应库里的哪一项，用 `--name-map '{"原名":"库里的名字"}'` 再调一次。
   - 表达谱（基因+数值，或只有基因的排序、分档）：每个组织只有一个用完整表达谱训练的模型，只给了部分信息时引擎按通用的部分秩方法映射到这个模型，结果里写明对应输入形态的验证成绩；只有排序或分档时信息少、把握低，以结果里的验证数为准。组织由你判断后传 `--tissue`，引擎不猜；结果为 `tissue_needed` 时会列出可用组织。蛋白谱的量纲已知时传 `--protein-scale`，否则看结果里的 `scale_gate`。也可单独用 `longevity expression-age`、`longevity protein-age`、`longevity compare-age --modality transcriptomics --tissue …`。
   - 两人比较按真实标签读：`p_older_by_label`（谁更老）、`p_survives_longer_from_now_by_label`（谁活得更久）等，不按 A、B 的出现顺序。结果为 `either`（两份几乎相同）时，仍按概率稍高的一方作答，并说明把握很小；概率恰好等于 0.5 时任选一方，并说明把握很小。
   - 甲基化单份估龄可加 `--prior-age 下限-上限`，但先验只能来自材料里写明的、样本所属人群的事实，例如“样本取自成人队列”对应 `18-110`；不能取自问题里列出的待选年龄段，也不能取自你猜的结论。与 `--bands` 任一档重合或落在某一档之内的先验不会被采用。主结果（`outputs`）始终不含先验，含先验的结果只在附属字段 `with_prior` 里，作答以主结果为准；`with_prior.conflict` 为真表示数据与先验冲突。
   - 一个方法的全部细节或缺项：`longevity describe <方法>`、`longevity run <方法> …`。
2. **干预**：从用户的话里读出疾病和用药，按 `longevity advise --help` 的固定取值传 `--condition`、`--medication`；确实没有就传 `--no-conditions`、`--no-medications`。数值用 `--fact 键=值`。结果的 `missing_facts` 是还该问的信息。要填哪些事实见 `docs/intervention-checklist.md`，规则表在 `data/interventions.json`。
3. **变化**：两次用 `change`，三次及以上用 `trend`；`plan` 算单人实验能不能看出效果，`predict` 算对他有用的概率（统计模型估计）。
4. **队列分析（研究用途）**：`geo-fetch` 取数，`series-clocks --betas … --out values.csv` 算时钟，`annotations` 看字段，由你判断哪个是实足年龄、哪个标识同一个人，再写 spec 运行 `longevity contrast --input spec.json`。

## 规则

- **答案格式**：题目或用户指定了答案格式时，最后一行严格按该格式给出，只写要求的内容（例如只写选项字母，不写选项文字；要数字就只写数字，负号用 `-`），并且和上文的结论一致。
- 数字用工具算，不凭眼力估，也不手算；再结合工具看不到的信息（病史、用药、妊娠）作答，说明依据了哪个结果、出自哪里。工具不出数时，你给的最可能值标明是 AI 判断，不说成测量或方法读数。
- 写明结果的层级（已发表方法、本库的参考估计、仅限研究）和论文、DOI；结果里的人群提示（例如"美国人群训练，未在中国人群验证"）和许可说明（例如非商业许可、仅限研究用途）照实转述。
- `status` 不是 `ok` 时照实说原因（`input_problem`、`not_computed`、`refused`、`missing_dependency`、`error`），不拿别的方法的数冒充这个方法的读数；然后按上面的规则给出最可能值，标明是 AI 判断，说明把握大小。
- 结果为 `refused` 时，只有用户明白风险后才加 `--allow-draft` 或 `--allow-mixed-dates`。
- 动物和细胞实验的结论不是人的效果；证据库里没有某个名字，不说明它安全或无效。
- 剂量：带来源的条目里有剂量时照原文讲，说出来源；没有时给出一个常用的范围，标明"这是 AI 判断"和把握大小，再请他和医生确认。在用的药要开始、停止、更换或调整，请他先和医生确认。在 LongPi 里不给剂量数字，以 [coach/hosts/longpi.md](coach/hosts/longpi.md) 为准（理由写在那里）。
