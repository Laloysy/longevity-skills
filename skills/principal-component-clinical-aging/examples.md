# 例子

作者在补充材料里给了一个算例（男，43.1666 岁）：61 项代进公式，各项之和 7.389850952344081，年龄差 5.370465592344081 岁，LinAge 48.537065592344085 岁；`tests/test_paper_examples.py` 在仓库里用同一个人的原始化验值复现到 1e-9 岁（这个人是 NHANES 1999–2000 的参与者，原始值放在仓库根目录 `tests/reference_repro/`，不随技能分发）。

下面是一个虚构的人，只给了少数几项：

```csv
item,value,unit
总胆固醇,196,mg/dL
HDL-C,1.12,mmol/L
甘油三酯,1.6,mmol/L
超敏C反应蛋白,2.5,mg/L
血红蛋白,148,g/L
ALT,28,U/L
收缩压,131,mmHg
hypertension,1,
healthcare_visits_past_year,6,
```

```bash
python3 "$SKILL/scripts/personal_report.py" --measurements measurements.csv --age 60 --sex 男 --out out
```

只给了这几项时，其余 50 多项按 0 计，报告会列出这些缺项和它们权重的绝对值之和，这时的 LinAge 很不可靠。
