# 工程核对记录

日期：2026-12-03。这是原模型推理一致性核对，不是论文印出的示例复现，
也不是第二套独立训练/独立临床验证；`validation.status`保持`draft`。

从公开RDS生成全部2^12=4096种二元组合，用
`randomForest::predict(..., type="vote", norm.votes=FALSE)`取得原始树票数，
与本技能逐例三类票数比较。结果：4096种组合全部一致，票数不一致为0。
存在5种最高票并列组合；本技能保留所有并列类别，R默认随机打破并列。
没有把这些运行产生的票数冻结成“论文已印出的期望值”。

核查环境：Ubuntu 24.04.4，R 4.3.3，randomForest 4.7-1.1。
RDS无损导出使用rdata 1.1.0；导出器不参与个人报告运行。
作者README列R 4.4.2及randomForest 4.7-1.2；本次实际使用版本如上，
未声称完全复刻作者环境。模型RDS保持原样，SHA-256见model_provenance.json。
RDS中训练响应长度为926；这是模型对象元数据，不是论文明确印出的训练样本数。
论文只印80%/20%分层划分，不强行按1155×0.8断言924人。

复核命令（R须已安装randomForest）：

```bash
python3 scripts/verify_upstream.py --model /path/to/Prediction_Model
```

只为核对使用的R及rdata置于临时目录；个人报告脚本运行仅用Python标准库。
`tests/test_manifest.py`检查输入合同、结果格式、目标回答、非法数据处理和旧输出清理，
没有编造个人输入对应的论文预测数。
