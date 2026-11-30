# 短问答（在对话里答，不出完整报告）

适用：消息里已经带了一个或两个人的测量值（化验单、体测、甲基化 cg 位点与 beta、血浆蛋白 NPX、基因表达），只问一个结论：像多少岁、在哪个年龄段、两个人谁更老、十年后还在不在、大概还能活多久。

不适用：交来一个检测文件夹、要整套报告、数字孪生或整套复测对比，那是深度分析（[../../deep/README.md](../../deep/README.md)，01–06）。

## 怎么做（独立运行：Claude Code、Codex、Cursor 等）

1. **先算**：把消息原样存成文件，运行

   ```bash
   longevity assess msg.txt
   ```

   没有 `longevity` 命令时用 `uvx --from git+https://github.com/zwbao/longevity-skills longevity assess msg.txt`，或在仓库检出里 `python3 longevity assess msg.txt`。上下文里已有 "longevity plugin: already computed" 一段时，里面已经算出的数字直接用，不再重算；摘要里写着还需要调用的部分（"还需要调用 X（参数 Y）"），照做。`unmatched` 里只是写法不同的名字，用 `--name-map '{"原名":"库里的名字"}'` 再调一次。有基因表达时由你从上下文判断组织，加 `--tissue <组织>`。
   - 两个人的数据：每个人的数据前写清标签（`A:`、`B:`，或甲、乙、Participant A 这类写法），年龄、性别用 `--age A:60 --age B:45`、`--sex A:male` 这样带标签的写法。拿不准哪段属于谁时，不让引擎猜：把每个人的文本分开，用 `people`（`[{"label": "A", "text": "…"}, …]`）显式传入（MCP `assess` 的 `people` 字段；命令行写法见 `longevity assess --help`）。结果里的 A、B 以原文的标签为准。
2. **看读到了多少**：结果里每个人读到的项数、每个方法用到的项数。项目太少、只有参考估计（`library_reference`）时，把握往下调。
3. **用结果作主要依据，再加上工具看不到的**：病史、用药、吸烟、体能这些不在模型里，问存活时要自己加进来。
4. **工具不出数**（`status` 不是 `ok`，或这类数据没有可用的方法）：照实说原因，然后结合证据给出最可能的判断，标明这是 AI 判断。
5. **永远给一个预测值**。核心规则：「最终答案永远给一个预测值：方法可以不出数，宿主必须结合证据给最可能值并说明把握大小。」问的是选项就选最可能的那个，问的是数就给一个数（或一个区间加最可能的值）；把握大小分高、中、低，用通俗说法（"把握较大""把握一般""把握很小"），接近一半时说"倾向 X，把握很小"。不要以"分不清""说不准"了事。
6. 不开深度分析，不跑 01–06，不写报告文件。

## 在 LongPi 里

[../hosts/longpi.md](../hosts/longpi.md) 规定：`run_deep_analysis` 返回之前，不自己运行 `longevity` 命令、`la.py` 或任何分析脚本。短问答不发起深度分析，所以在 LongPi 里这样走：

1. 本轮上下文里已有 "longevity plugin: already computed" 一段（预计算钩子的结果）时，里面已经算出的数字直接用；摘要里写着还需要调用的部分，用下一步的方法库工具补上，不自己运行命令。
2. 否则用 LongPi 的方法库工具：`read_personal_situation` 看能算什么，`match_longevity_skills` 找方法，`bind_longevity_inputs` 绑定消息里的数值，`run_longevity_skill` 运行，照工具结果讲。
3. 工具算不了的（没有对应方法、缺项），照实说，然后照上面第 4、5 步给出最可能的判断并标明是 AI 判断。不为了一个短问题发起深度分析；数据确实够做整套分析时，答完再按 longpi.md 问一次要不要做。
4. 回复里不出现工具名、文件路径和英文字段名。
