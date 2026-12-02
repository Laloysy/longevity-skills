用我的血压、血脂、血糖状态、肾功能、BMI 和吸烟情况算 PREVENT 十年和三十年心血管病风险，并比较我填写的目标。

## 示例：补充表 S12A 的示例人

`measurements.csv`（这是论文补充表的示例输入，不是真人）：

```csv
marker,value,unit
TC,200,mg/dL
HDL-C,45,mg/dL
SBP,160,mmHg
BMI,35,kg/m2
eGFR,90,mL/min/1.73m²
smoker,0,1
diabetes,1,1
bp_treated,1,1
statin,0,1
```

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 50 --sex female --prior-cvd no --out out
```

报告给出（补充表 S12A、S12F 印出 14.68%、9.20%、8.06%、52.99%、35.43%、38.96%）：

| 结局 | 十年风险（模型估计） | 三十年风险（模型估计） |
|---|---:|---:|
| 全部心血管病 | 14.7% | 53.0% |
| 动脉粥样硬化性心血管病 | 9.2% | 35.4% |
| 心力衰竭 | 8.1% | 39.0% |

在测量表里加一行 `UACR,40,mg/g` 时改用加 UACR 的方程，十年全部心血管病为 16.0%（补充表 S12B 印出 15.99%）。

## 示例：比较目标

`targets.csv` 只写想比较的项，例如：

```csv
marker,value,unit
SBP,130,mmHg
TC,170,mg/dL
```

加 `--targets targets.csv` 后，报告列出每个目标单独达到和全部达到时十年全部心血管病风险的模型差，`levers.json` 另给当前值附近每单位的变化。这只是模型里的数字变化。
