---
name: plcom2012-lung-cancer-risk
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Estimates six-year lung-cancer incidence risk with the published PLCOm2012 model from
  age, smoking history, BMI, education, self-reported race or ethnicity, and medical history. Use when
  a current or former smoker asks to calculate PLCOm2012 risk or compare specified input scenarios.
  Produces a Chinese report and machine-readable input problems, risk, and sensitivities.
---

# PLCOm2012 六年肺癌风险

用于55–74岁、当前或既往吸卷烟且没有已知肺癌的人。先确认适用条件，再读取个人资料。不要用于从未吸烟者、肺结节恶性判断或已有肺癌者。年龄范围外停止，不能自动外推。

用户命令：

> 用我的年龄、病史和吸烟史计算 PLCOm2012 六年肺癌风险，并比较我指定的情景。

## 运行

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 62 --out out
```

可加 `--targets targets.csv` 比较用户明确提供的情景。`--sex` 是可选上下文，不进模型。不要为了运行向用户索要论文、附录、作者计算表、队列数据或代码；常数已经冻结在 `scripts/presets.py`。

`measurements.csv` 用 `marker,value,unit` 三列，所需字段见 `skill.json`。下列只是**合成输入格式样例，不是论文中的个人算例**：

```csv
marker,value,unit
race_code,1,1
education_level,4,score
bmi_kg_m2,27,kg/m^2
copd,0,1
personal_cancer_history,0,1
family_lung_cancer_history,0,1
current_smoker,0,1
cigarettes_per_day_count,20,1
smoking_duration_years,27,a
quit_years,10,a
```

## 输入含义

- 族群本人自报，编码为：1白人、2黑人、3西班牙裔、4亚裔、5美洲印第安人或阿拉斯加原住民、6夏威夷原住民或太平洋岛民。不能由姓名、国籍或语言推断，无法对应时不计算。
- 教育按原文美国分类：1未高中毕业、2高中毕业、3高中后职业培训、4上过大学未毕业、5大学毕业、6研究生或专业学位。不是受教育年数；中文学历须确认对应后再填，不能自动映射。
- 病史均为0无、1有；缺失或不确定不能当作无。肺癌家族史不是所有癌症的家族史。
- 吸烟状态为0已戒烟、1当前吸烟；从未吸烟不是0。当前吸烟者距戒烟年数为0，刚戒烟者可以为0。
- 日均支数是吸烟期间的历史平均，戒烟者也须填写历史值，不填0。单位1指一天内卷烟支数计数，不接受包/日、包年或电子烟吸口数。
- 吸烟年数是累计吸烟时长，不是包年；与距戒烟年数之和不能超过年龄。`a`为年，`mo`可换算成年。

## 输出和错误

成功写入 `out/report.md`、`out/result.json`、`out/levers.json`。缺项、非数值、单位错误、编码错误、不合理范围及历史矛盾时退出3，写入 `out/problems.json` 和含论文卡片的错误报告，不保留上次的风险或情景结果。

`--targets` 与测量表同格式，可只列BMI和吸烟变量。历史变量的替换只是“假如基准资料不同”的比较；不会模拟变老或戒烟后的纵向变化。族群、教育及病史不接受为目标。联合情景有效但某个单项替换造成矛盾时，该单项结果为null并说明原因。不要生成自动优化目标，尤其不要把BMI负系数转成增重建议。

报告先放论文卡片，再报告风险、输入及情景；保留“暂定”验证状态。表2优势比测试只能核对相对效应，不能宣称个人绝对风险已复现。研究用的筛选阈值不转成今天的筛查建议。

每份报告必须保留：

> 边界: 本结果是美国既往或当前吸烟人群模型的六年肺癌发生风险估计，不是肺癌诊断、寿命预测或筛查指令；不适用于从未吸烟者或已有肺癌者，未在中国人群重新校准；情景差值不是干预的因果效果，不能据此开始或停止药物。

来源核对、材料可用性和教育等级差异见 `references/contract.md`、`references/claims.md`。
