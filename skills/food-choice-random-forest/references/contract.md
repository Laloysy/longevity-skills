# 产品合同

1. 本人提供12项食物选择的0/1回答；可另交部分目标回答，不需要血检、baPWV、年龄或性别。
2. 技能使用从作者公开 RDS 原样导出的森林节点、类别水平及 cutoff；已冻结在本目录，运行无需网络、R或原始队列。全文和补充PDF只在临时目录读取，没有复制进仓库。
3. 报告只给出膳食模式、树投票比例和改变回答的分类情景；不计算个人baPWV、事件风险、寿命、营养摄入量或饮食干预效果。

## 可行性核查（2026-12-03）

Chen 等，npj Aging 12, 182 (2026)，doi:10.1038/s41514-026-00486-3。
已打开文章全文、独立表1–3、图1–3说明、唯一补充PDF全部13页
（图S1–S6、表S1–S7），克隆并阅读 Code availability 指向的
`CChen0901/Dietary-Pattern-Classification` 全部4个文件。
Data availability 明确原始受试者数据不公开，仅可合理请求；没有其他公开数据下载链接。

正文 Dietary assessment 给出主食每天至少两次、蛋白类每周至少四天、
口味类“frequently consumed”；没有更细频率，不添加。
RDS `terms` 给出精确12项顺序；`forest` 中所有500棵树、叶类别、
二元分裂掩码、左右子节点、`xlevels`、`cutoff` 均完整。
不使用S7的特征重要性作为权重；它们不是个人分类的线性系数。

## 无损格式转换

源 commit、原始RDS和导出文件SHA-256记录在 `model_provenance.json`。
`scripts/export_model.py` 使用 rdata 读取 RDS，仅提取森林；不导出模型附带的
训练标签、OOB预测或任何受试者记录。
每个内部节点存储 `[bestvar, xbestsplit, left, right]`，叶节点存储 `[0, nodepred]`。
索引保留R的一基编号；类别位掩码按原始`xlevels`顺序解释。
这里每项水平为 `['y','n']`，不是字母排序；用户1映射y、0映射n。
每棵树一票，类别标准为 `votes / ntree / cutoff` 的最大值。
cutoff从原模型读取，无拟合、反推、手动舍入或替换参数。

randomForest 在最高投票相同时随机选一个类别；本技能明确输出所有并列类别
（例如 `DP1|DP3`），避免同一人的回答因随机种子得到不同标签。
投票比例仍与原模型完全相同。参考 CRAN randomForest
`src/classTree.c::predictClassTree`、`src/rf.c::classForest`、`R/predict.randomForest.R`。

作者示例的列名与RDS有不一致：RootVegetables→Tubers，DairyProtein→Dairy，
SeafoodProtein→Seafood，SoyProtein→Soy。README有Spicy-Food，脚本注释有SpicyFood，
S7有ProcessesCarbs，模型用SpicyFoods和ProcessedCarbs。本技能在manifest声明这些别名。
原作者16列宽表要先按模型的12项选列并转成长表；本技能不把剩余4列偷偷当作输入。
论文Methods的定义及模型terms优先于README中的拼写或示例路径错误。

## 验证合同

验证状态为 `draft`，输入清单状态也为 `draft`。没有印出的个人12项输入对应的
标签/票数；查过正文表1–3及图1–3、补充图S1–S6/表S1–S7、README、
Predict_Demo.R、mock.csv、模型对象。mock.csv只有100行合成输入，没有标签答案。
原始队列不公开，无法重算论文的测试集AUC或匹配后baPWV结果。
不拿群体关联系数当作此人的血管结果；不把生成的输出充作论文期望值。

先写 `tests/test_manifest.py`，检查manifest和模型输入对应、合法输出结构、
缺项、单位、范围、小数、未知项、目标回答及旧结果清除。
另用原始RDS的randomForest预测做全输入空间一致性核查，见 `verification.md`。
这只是工程一致性证据，不能提升为“复现论文示例”。

## 情景边界

二元类别不可微分；`levers.json` 的 `sensitivity_kind=binary_answer_flip`
表示每次只翻转一项的结果及三类投票差。目标情景同理，未提供的项目保持当前值。
不计算类别编号相减，不把某类当作优化目标，也不排序“最有效”的饮食改变。

边界: 这是横断面研究的膳食模式分类，不是动脉硬度、心血管风险或寿命预测；改变回答后的分类差异不代表改变饮食的疗效，不能据此开始或停用药物。
