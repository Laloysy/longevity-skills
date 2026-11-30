---
name: longevity
description: >-
  Published longevity and ageing methods, an evidence store and within-person variation data behind one command
  (`longevity`) or MCP server. Use whenever a question gives a person's blood tests or body measurements, in any
  language (English report or NHANES-style names such as "Albumin (g/dL)", "Lymphocyte percent (%)", "White blood cell
  count (1000 cells/uL)" are accepted): phenotypic or biological age, 5/10/15/20-year mortality risk and model survival
  (PhenoAge Gompertz model; needs age), which of two people has higher mortality risk, eGFR and kidney stage, China-PAR
  10-year cardiovascular risk, body fat from tape measurements, methylation or proteomic clocks, the age band of a
  bulk RNA-seq profile (any GTEx tissue), age from a plasma Olink profile, which of two omics profiles looks older. Also: what papers say
  about a drug, supplement, diet or gene (NMN, rapamycin, fasting); whether an intervention (caloric restriction,
  fasting, exercise, rapamycin, supplements) suits a given person; whether a lab change is real or within normal
  variation; and (research) whether a clock readout differs between two groups of a public methylation dataset.
  生物年龄、表型年龄、死亡风险、肾小球滤过率、心血管风险、体脂率、甲基化年龄、补剂或药物证据、某项干预适不适合我、指标变化是不是真的。
---

# longevity

不要自己按记忆套公式，也不要逐个读库里的技能目录：用下面的工具或命令，结果里有论文、验证状态和来源。

## 怎么调用

有 MCP 工具（`assess`、`expression_age`、`protein_age`、`compare_age`、`run_method`、`find_methods`、`read_method`、`advise_intervention`、`query_evidence`、`review_change`、`review_trend`、`plan_experiment`，研究用途的 `fetch_geo_series`、`series_clocks`、`list_annotations`、`contrast_groups`）就直接用。没有就用命令行，按顺序试：

1. `longevity …`（已安装）。没有的话可以先装：`uv tool install git+https://github.com/zwbao/longevity-skills`
2. `uvx --from git+https://github.com/zwbao/longevity-skills longevity …`（不安装；第一次要下载）
3. 在仓库检出里：`python3 longevity …`

输出都是 JSON。`longevity --help` 列出全部命令。

## 步骤

1. **有个人数据就先 `assess`**：`longevity assess 化验.txt`（或把文本传给 MCP 的 `assess`）。它对文本里的每个人运行数据够用的全部已发表方法；年龄未知时附上参考估计；两份组学并排时判断谁更老。如果上下文里已经有"longevity plugin: already computed"这段，就不用再算，直接用里面的数字。
   - 结果的 `unmatched` 是没有方法用到的名字。只是写法不同的，判断它对应库里的哪一项，用 `name_map` 再调一次。
   - 文本里有表达谱（基因+数值、按表达量分档的基因、或前 N 基因名单）时，组织由你从上下文判断后传 `--tissue`（MCP 的 `tissue`），引擎不猜；结果为 `tissue_needed` 时会列出可用组织。蛋白谱的量纲已知时传 `--protein-scale`，否则看结果里的 `scale_gate`。也可单独用 `longevity expression-age`、`longevity protein-age`、`longevity compare-age --modality transcriptomics --tissue …`。
   - 要一个方法的全部细节或缺项说明：`longevity describe <方法>`、`longevity run <方法> …`。
2. **问某项干预适不适合这个人**：`longevity advise 热量限制 --age 52 --fact bmi=27.5 --condition gout --no-medications`。从用户的话里读出疾病和用药，按命令帮助里的固定取值传入；没有就明确传"无"。结果的 `missing_facts` 是还该问用户的信息。
3. **查证据**：`longevity evidence NMN`。
4. **看变化**：`longevity change --marker 收缩压 --before 138 --after 131`；有多次带日期的结果用 `longevity trend`。
5. **队列分析（研究用途）**：比较一个公开数据集里两组样本的时钟读数。`longevity geo-fetch <GSE> --out dir` 取数，`longevity series-clocks --betas … --out values.csv` 算时钟，`longevity annotations <注释文件>` 看字段，自己判断哪个是实足年龄、哪个标识同一个人，再 `longevity contrast --input spec.json`。

## 规则

- 用工具算出的数字，不凭眼力估，也不手算；再结合工具看不到的信息（病史、用药、妊娠）作答，并说明依据了哪个结果、出自哪里。
- 回答时写明结果的层级和标签（已发表方法、本库的参考估计、仅限研究），以及论文和 DOI。
- `status` 不是 `ok` 时照实转告原因（`input_problem`、`not_computed`、`refused`、`missing_dependency`、`error`），不要换别的方法或自己估算来代替；算不了就说算不了。
- 结果为 `refused` 时，只有用户明白风险后才能加 `--allow-draft` 或 `--allow-mixed-dates`。
- 动物和细胞实验的结论不是人的效果；证据库里没有某个名字，不说明它安全或无效。
- 不给剂量，不替用户决定开始、停止或更换药物；出现急症（胸痛、呼吸困难、意识改变等）先让用户拨打急救电话（中国大陆 120）或立即就医。
