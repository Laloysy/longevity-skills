# `longevity` 命令行与 MCP 服务

把这个库接到任何 Agent 上：Claude Code、Codex、Cursor、OpenCode、pi，或者只能调用工具的产品运行时。一个命令行，一个 MCP 服务，背后是同一个引擎；所有命令输出 JSON。

## 安装

三种方式任选一种：

```bash
# 1. 装成命令（推荐；库数据随包安装，之后离线可用，每次调用约 0.1 秒）
uv tool install git+https://github.com/zwbao/longevity-skills
longevity version
uv tool upgrade longevity-skills          # 以后更新

# 2. 不安装，直接运行（第一次要下载整个仓库；之后每次调用还会联网检查一次，约多 2 秒）
uvx --from git+https://github.com/zwbao/longevity-skills longevity version

# 3. 已经有仓库检出
python3 longevity version
```

- 需要 Python 3.9 及以上，只用标准库。
- 少数方法要 numpy、pandas 等包：`uv tool install 'longevity-skills[scientific] @ git+https://github.com/zwbao/longevity-skills'`。这个包没有发布到 PyPI，不要直接写 `longevity-skills[scientific]`，那会去 PyPI 找同名的包。
- 固定版本：在地址后面加发布标签，例如 `@v2026.46.0`。命令行从 2026.46.0 起才随发布带上，更早的标签里没有。

## 命令

| 命令 | 作用 |
| --- | --- |
| `longevity find 我的生物年龄是多少` | 把用户的话对到意图和方法 |
| `longevity methods [--intent ID] [--have 肌酐,白蛋白,年龄,性别] [--all]` | 列出 A 类方法。给了手上有的项目，就标出能不能算（`complete`）、还缺什么、还要问用户什么。`--all` 加上 B 类查表和工具 |
| `longevity describe ckd-epi-2021-egfr` | 输入（单位、可换算单位、范围，是否项、文件和文本参数）、输出、验证状态、论文和一行运行示例 |
| `longevity assess labs.txt` | 一次算完：读一段粘贴的化验或组学文本，找出里面的人，对每个人运行数据够用的全部已发表方法；年龄未知时附上参考估计；两份组学并排时判断谁更老。结果里的 `brief` 是给模型看的摘要。`--name-map '{"文本里的名字": "库认识的名字"}'` 让宿主对应写法不同的指标 |
| `longevity run ckd-epi-2021-egfr --age 62 --sex female -m '肌酐=78 umol/L'` | 运行方法。是否项、文件路径等参数一律用 `--answer 键=值`（例如 `--answer smoker=no`）；也可以 `--input person.json` 或 `--input -` |
| `longevity estimate-age --panel-file labs.txt` | 化验和体测像多少岁（本库在 NHANES 上拟合的参考模型，不是已发表方法） |
| `longevity estimate-age --panel-file cpgs.txt [--prior-age 18-110] [--bands 0-17,18-64,65+]` | 任意一组血液 CpG（cg 编号加 beta、百分比或 M 值，任何排列）的年龄后验：点估计、90% 区间、各年龄段概率、用到的位点数、是否 informative。主结果（`outputs`）不含先验；`--prior-age` 只能来自样本所属人群的事实（例如成人队列 18-110），加先验的结果单列在 `with_prior`，与 `--bands` 任一档重合的先验不采用。也可 `--panel-ref`。方法见 `docs/dnam-partial-age.md` |
| `longevity compare-age --panel-file two.txt` | 两份蛋白组或甲基化谁更老（方向投票）；甲基化另给两份样本各自的年龄后验和 A 更老的概率 |
| `longevity evidence NMN 雷帕霉素` | 已收录论文对这些对象的说法，按人群、动物、细胞分组，逐条带 DOI 和原文位置；同时列出试验平均效应 |
| `longevity advise 热量限制 --age 52 --fact bmi=27.5 --condition gout --no-medications` | 这项干预适不适合这个人：人体证据、逐条核对的注意事项（缺信息的标 `unknown`，并在 `missing_facts` 里列出要问的）、监测项目，以及按四条固定规则得出的倾向。不给剂量 |
| `longevity change --marker 收缩压 --before 138 --after 131` | 两次结果的变化是否超出个体正常波动 |
| `longevity trend --marker 空腹血糖 --series 2024-09-03:5.0 2025-09-02:5.3 2026-09-01:5.6` | 多次带日期的结果有没有趋势 |
| `longevity geo-fetch GSE25395 --out dir` | 研究用途。取一个公开甲基化数据集的样本注释和时钟要用的位点数值（先 NCBI GEO，取不到换 EBI 镜像） |
| `longevity series-clocks --betas m.csv --out values.csv` | 研究用途。对矩阵里每个样本算时钟，写成一张表（每行一个样本、每列一个时钟），供 `contrast` 使用。GrimAge 要每个样本的年龄和性别 |
| `longevity annotations GSE_header.txt` | 研究用途。列出一个 GEO 数据集的样本注释（series matrix 文件的表头部分，或 EBI 镜像的 sdrf 文件）：每个字段有多少样本、几种取值、示例，以及本库猜的年龄字段和个体字段 |
| `longevity contrast --input spec.json` | 研究用途。比较一项研究里两组样本的时钟读数：病例组更高、更低，还是没有显著差别。JSON 里给每个样本的读数（`values` 或 `values_file` 加 `value_column`）、两组样本编号（`case`、`control`）、论文用的度量（`measure`：`age`、`acceleration_residual`、`acceleration_difference`、`rate`），可选年龄和个体（`ages`、`subjects`，或 `annotations_file` 加 `age_field`、`subject_field`）、`design`、`alpha` 或 `threshold_text` |
| `longevity plan` / `predict` / `markers` | 一个人能不能测出某个干预的效果；哪些指标有波动数据 |
| `longevity mcp` | 以 stdio MCP 的方式提供上面的功能（`markers` 除外） |
| `longevity sources` | 引擎用到的每份数据：出处、许可、派生方式；以及参评的基准 |
| `longevity version` | 发布号、库的位置 |

`--input` 的 JSON（以 China-PAR 为例，`describe` 会列出一个方法要的全部是否项）：

```json
{"age": 60, "sex": "male",
 "measurements": [{"item": "收缩压", "value": 130, "unit": "mmHg", "date": "2026-10-01"},
                  {"item": "总胆固醇", "value": 210, "unit": "mg/dL", "date": "2026-10-01"},
                  {"item": "高密度脂蛋白胆固醇", "value": 55, "unit": "mg/dL", "date": "2026-10-01"},
                  {"item": "腰围", "value": 80, "unit": "cm", "date": "2026-10-01"}],
 "arguments": {"treated": "no", "smoker": "no", "diabetes": "yes", "north": "yes", "urban": "yes", "family_history": "no"}}
```

`contrast` 按研究设计选检验：两组是同一批人的两次测量，用配对 t 检验；一个人在同一组有多份样本，先按人取平均；原始时钟读数且年龄已知，用带年龄的回归检验组别项；其余用 Welch t 检验。残差和差值两种度量必须有每个样本的年龄，没有就返回 `not_computed`，不猜。哪个注释字段是年龄、哪个字段标识个体，由调用方看过 `annotations` 的结果后指定；没指定时本库会猜，并在结果里标 `guessed`。

全局选项 `--eval <基准>`（或环境变量 `LONGEVITY_EVAL`）进入评测模式：握有该基准答案的技能被隐藏并拒绝运行，结果里带 `evaluation` 字段。架构说明见 [architecture.md](architecture.md)。

退出码：0 成功；2 用法错误；3 输入没通过检查，或者运行了但一个读数也没算出（`not_computed`）；4 拒绝运行；5 缺依赖；1 其他错误。除了 `--help`，所有输出都是 JSON。

## 引擎替所有宿主执行的规则

- 运行 A 类方法、B 类查表和工具，结果标签分别是「已发表模型」「论文查表（不是对这个人运行论文模型）」「工具」。C 类只收录，拒绝运行。
- 仍在验证（`draft`）的 A 类方法默认拒绝，加 `--allow-draft` 才运行，结果标明仍在验证。
- 测量的采样日期不一致，或者只有一部分写了日期，默认拒绝（`--measurements-file` 里的日期列也算），加 `--allow-mixed-dates` 才运行。
- 声明了输入的方法，由引擎先用库里的 skillkit 对上每一行、按声明的系数换算单位、检查合理范围，再交给脚本；不通过就返回原因，不计算。
- 每个结果都带发布号、方法的分级和标签、验证状态和论文。

宿主自己要做的只有一件事：确认交给引擎的数值确实是这个人、这一次的测量。

## MCP

先装好 `longevity` 命令（见上），再把它配进宿主：

```json
{"mcpServers": {"longevity": {"command": "longevity", "args": ["mcp"]}}}
```

- 在仓库检出里可以不安装：`{"command": "python3", "args": ["<仓库路径>/longevity", "mcp"]}`。
- 也可以用 `uvx`（`{"command": "uvx", "args": ["--from", "git+https://github.com/zwbao/longevity-skills", "longevity", "mcp"]}`），但第一次启动要下载整个仓库，可能超过宿主的启动等待时间。

工具名和 LongPi 的原生工具一致：`find_methods`、`read_method`、`run_method`、`query_evidence`、`review_change`、`review_trend`，另有 `plan_experiment`（`plan` 和 `predict`）。一次算完用 `assess`，干预建议用 `advise_intervention`；研究用途的队列分析是 `fetch_geo_series`、`series_clocks`、`list_annotations` 和 `contrast_groups`。服务是单线程的，一次运行最长 180 秒。

## 精简接入技能

`agent/skills/longevity/SKILL.md` 是唯一的技能：开头一张决策表（每行一条可以照抄的命令）和"最终答案永远给一个预测值"的规则，告诉 Agent 用 `longevity` 命令或 MCP 工具，而不是逐个读库里的全部技能目录。会员长期陪伴在 `coach/`，整套深度分析在 `deep/`，按需加载，不单独注册成技能。

- Claude Code：先装好 `longevity` 命令，再 `/plugin marketplace add zwbao/longevity-skills`，安装插件 `longevity`（`/plugin install longevity@longevity-skills`）。这个插件只含这一个技能和 MCP 配置；原来的 `longevity-skills` 插件（全部技能）不变。
- 其他 Agent：`npx skills add zwbao/longevity-skills --skill longevity`，或者把 `agent/skills/longevity/` 复制到 Agent 的技能目录。
