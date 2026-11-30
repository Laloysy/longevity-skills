"""Self-made check-up reports in the layouts hospitals and labs commonly print (no benchmark text), with the values a
correct reader must extract, in the model units of tools/lk/clinical_v2 (albumin g/L, creatinine umol/L, glucose
mmol/L, urea as BUN mg/dL, hemoglobin g/dL, counts 10^9/L or 10^12/L, enzymes U/L, lipids mmol/L, CRP mg/L, HbA1c %)."""

REPORTS = [
    ("cn_paren_abbrev", """体检报告 性别：女 年龄：47岁
白细胞计数(WBC) 5.4 10^9/L
淋巴细胞百分比(LYMPH%) 33.0 %
血红蛋白(HGB) 128 g/L
血小板计数(PLT) 260 10^9/L
丙氨酸氨基转移酶(ALT) 18 U/L
白蛋白(ALB) 44.0 g/L
肌酐(CREA) 61 μmol/L
空腹血糖(GLU) 5.1 mmol/L""",
     {"wbc": 5.4, "lymphocyte_pct": 33.0, "hemoglobin": 12.8, "platelets": 260, "alt": 18, "albumin": 44.0,
      "creatinine": 61, "glucose": 5.1}),
    ("cn_glued", """性别 男  年龄 63
白细胞计数7.1 ×10^9/L
中性粒细胞百分比64.2 %
红细胞计数4.62 ×10^12/L
血红蛋白141 g/L
平均红细胞体积92.3 fL
总胆红素15.2 μmol/L
尿素6.1 mmol/L
尿酸398 μmol/L""",
     {"wbc": 7.1, "neutrophil_pct": 64.2, "rbc": 4.62, "hemoglobin": 14.1, "mcv": 92.3, "total_bilirubin": 15.2,
      "urea": 6.1 * 2.801, "uric_acid": 398}),
    ("cn_table_tabs_ranges", """项目\t结果\t单位\t参考范围
白蛋白\t42.5\tg/L\t40-55
总蛋白\t70.1\tg/L\t65-85
天门冬氨酸氨基转移酶\t31\tU/L\t15-40
γ-谷氨酰转移酶\t58\tU/L\t10-60
碱性磷酸酶\t81\tU/L\t45-125
甘油三酯\t2.31\tmmol/L\t0-1.7 ↑
高密度脂蛋白胆固醇\t0.98\tmmol/L\t1.0-1.9 ↓""",
     {"albumin": 42.5, "total_protein": 70.1, "ast": 31, "ggt": 58, "alkaline_phosphatase": 81, "triglycerides": 2.31, "hdl": 0.98}),
    ("cn_colon_semicolon", "女，58岁。白蛋白：41 g/L；肌酐：72 μmol/L；空腹血糖：6.3 mmol/L；超敏C反应蛋白：2.4 mg/L；糖化血红蛋白：6.1 %",
     {"albumin": 41, "creatinine": 72, "glucose": 6.3, "crp": 2.4, "hba1c": 6.1}),
    ("cn_markdown_table", """| 项目 | 结果 | 单位 |
| --- | --- | --- |
| 红细胞压积 | 41.3 | % |
| 平均红细胞血红蛋白含量 | 29.8 | pg |
| 平均红细胞血红蛋白浓度 | 331 | g/L |
| 红细胞体积分布宽度 | 13.1 | % |
| 单核细胞百分比 | 7.2 | % |""",
     {"hematocrit": 41.3, "mch": 29.8, "mchc": 33.1, "rdw": 13.1, "monocyte_pct": 7.2}),
    ("cn_vitals_one_line", """男 45岁
血压 128/82 mmHg
身高 175 cm 体重 72 kg
腰围 86 cm  脉搏 68 次/分""",
     {"sbp": 128, "dbp": 82, "height": 175, "weight": 72, "waist": 86, "pulse": 68}),
    ("cn_abbrev_space", """空腹血糖 GLU 5.6 mmol/L
总胆固醇 TC 5.2 mmol/L
肌酐 CREA 88 umol/L
尿素氮 BUN 5.4 mmol/L""",
     {"glucose": 5.6, "total_cholesterol": 5.2, "creatinine": 88, "urea": 5.4 * 2.801}),
    ("us_conventional_ranges", """Male, 52 years old
Albumin 4.4 g/dL (3.5-5.0)
Creatinine 1.02 mg/dL (0.7-1.3)
Glucose 101 mg/dL (70-99) H
BUN 16 mg/dL (7-20)
Total Cholesterol 212 mg/dL
Triglycerides 168 mg/dL
HDL Cholesterol 44 mg/dL""",
     {"albumin": 44, "creatinine": 1.02 * 88.4, "glucose": 101 * 0.0555, "urea": 16, "total_cholesterol": 212 * 0.02586,
      "triglycerides": 168 * 0.01129, "hdl": 44 * 0.02586}),
    ("uk_si", """Female 66
Haemoglobin 131 g/L
White cell count 6.3 x10^9/L
Platelets 1,050 x10^9/L
Sodium 139 mmol/L
Potassium 4.4 mmol/L
eGFR >90""",
     {"hemoglobin": 13.1, "wbc": 6.3, "platelets": 1050, "sodium": 139, "potassium": 4.4}),
    ("en_colon_bullets", """- Albumin: 46 g/L
- Creatinine: 79 umol/L
- C-reactive protein: 0.8 mg/L
- Lymphocyte %: 29 %
- Mean cell volume: 89 fL
- Red cell distribution width: 12.6 %
- Alkaline phosphatase: 66 U/L""",
     {"albumin": 46, "creatinine": 79, "crp": 0.8, "lymphocyte_pct": 29, "mcv": 89, "rdw": 12.6, "alkaline_phosphatase": 66}),
    ("en_inline_sentence", "My recent results: albumin 45 g/L, creatinine 80 umol/L, glucose 5.2 mmol/L, CRP 1.1 mg/L.",
     {"albumin": 45, "creatinine": 80, "glucose": 5.2, "crp": 1.1}),
    ("en_ifcc_hba1c", """HbA1c 42 mmol/mol
Fasting glucose 6.0 mmol/L
Weight 165 lb
Height 68 in""",
     {"hba1c": 42 * 0.09148 + 2.152, "glucose": 6.0, "weight": 165 * 0.45359237, "height": 68 * 2.54}),
    ("en_equals", "Albumin=4.2 g/dL; Creatinine=0.85 mg/dL; Glucose=88 mg/dL; WBC=5.9 10^3/uL; RDW=13.4 %",
     {"albumin": 42, "creatinine": 0.85 * 88.4, "glucose": 88 * 0.0555, "wbc": 5.9, "rdw": 13.4}),
    ("cn_hb_mmol", """血红蛋白 8.6 mmol/L
白细胞 6.0 ×10⁹/L
血小板 210 ×10⁹/L""",
     {"hemoglobin": 8.6 * 1.611, "wbc": 6.0, "platelets": 210}),
    ("en_spaced_columns", """Test                Result   Units      Ref range
Albumin             43       g/L        35-50
ALT                 25       U/L        7-56
AST                 22       U/L        10-40
GGT                 30       U/L        8-61
Total bilirubin     11       umol/L     3-21""",
     {"albumin": 43, "alt": 25, "ast": 22, "ggt": 30, "total_bilirubin": 11}),
    ("cn_fullwidth", """性别：男　年龄：５９岁
白蛋白：４３．０ g/L
肌酐：９１ μmol/L
葡萄糖：５．９ mmol/L""",
     {"albumin": 43.0, "creatinine": 91, "glucose": 5.9}),
    ("en_traditional_bp", """Blood pressure: 142/88 mmHg
Pulse 74 bpm
BMI 27.1 kg/m2""",
     {"sbp": 142, "dbp": 88, "pulse": 74, "bmi": 27.1}),
]
