"""PREVENT simplified-equation coefficients, frozen verbatim from the PMC supplement.

Source: Khan SS et al., Circulation 2024;149:430-449, doi 10.1161/CIRCULATIONAHA.123.067626,
Supplemental Tables (PMC10910659, file NIHMS1953934-supplement-Supplemental_Tables.xlsx),
sheets "Table S12A Base 10yr", "Table S12F Base 30yr", "Table S12B ACR 10yr" and
"Table S12G ACR 30yr", lower table "Beta coefficients for simplified PREVENT Equations",
columns C-H (Total CVD, ASCVD, Heart Failure; Women, Men). Blank cells are 0.
SOURCE_ROWS gives the spreadsheet row of every term. The same numbers are in
preventr 0.12.2 (R/sysdata.rda); tests/test_validation.py checks the outputs agree.
"""

# Term order follows the printed table. Derived terms (Table S12 intermediate table):
#   age = (age-55)/10; age_squared = age^2 (30-year models only)
#   non_hdl_c = (TC-HDL) mmol/L - 3.5; hdl_c = (HDL mmol/L - 1.3)/0.3
#   sbp_lt_110 = (min(SBP,110)-110)/20; sbp_gte_110 = (max(SBP,110)-130)/20
#   bmi_lt_30 = (min(BMI,30)-25)/5; bmi_gte_30 = (max(BMI,30)-30)/5
#   egfr_lt_60 = (min(eGFR,60)-60)/-15; egfr_gte_60 = (max(eGFR,60)-90)/-15
#   bp_tx_sbp_gte_110 = bp_tx*sbp_gte_110; statin_non_hdl_c = statin*non_hdl_c
#   age_x = age*x; ln_uacr = ln(UACR mg/g); missing_uacr = 0 when UACR is given
#   risk = exp(logodds)/(1+exp(logodds)), logodds = sum(coef*term) with constant term 1
COEFFICIENTS = {
    ('base', 10): {
        'total_cvd': {
            'female': {'age': 0.7939329, 'non_hdl_c': 0.0305239, 'hdl_c': -0.1606857, 'sbp_lt_110': -0.2394003, 'sbp_gte_110': 0.3600781, 'dm': 0.8667604, 'smoking': 0.5360739, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.6045917, 'egfr_gte_60': 0.0433769, 'bp_tx': 0.3151672, 'statin': -0.1477655, 'bp_tx_sbp_gte_110': -0.0663612, 'statin_non_hdl_c': 0.1197879, 'age_non_hdl_c': -0.0819715, 'age_hdl_c': 0.0306769, 'age_sbp_gte_110': -0.0946348, 'age_dm': -0.27057, 'age_smoking': -0.078715, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1637806, 'constant': -3.307728},
            'male': {'age': 0.7688528, 'non_hdl_c': 0.0736174, 'hdl_c': -0.0954431, 'sbp_lt_110': -0.4347345, 'sbp_gte_110': 0.3362658, 'dm': 0.7692857, 'smoking': 0.4386871, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.5378979, 'egfr_gte_60': 0.0164827, 'bp_tx': 0.288879, 'statin': -0.1337349, 'bp_tx_sbp_gte_110': -0.0475924, 'statin_non_hdl_c': 0.150273, 'age_non_hdl_c': -0.0517874, 'age_hdl_c': 0.0191169, 'age_sbp_gte_110': -0.1049477, 'age_dm': -0.2251948, 'age_smoking': -0.0895067, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1543702, 'constant': -3.031168},
        },
        'ascvd': {
            'female': {'age': 0.719883, 'non_hdl_c': 0.1176967, 'hdl_c': -0.151185, 'sbp_lt_110': -0.0835358, 'sbp_gte_110': 0.3592852, 'dm': 0.8348585, 'smoking': 0.4831078, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.4864619, 'egfr_gte_60': 0.0397779, 'bp_tx': 0.2265309, 'statin': -0.0592374, 'bp_tx_sbp_gte_110': -0.0395762, 'statin_non_hdl_c': 0.0844423, 'age_non_hdl_c': -0.0567839, 'age_hdl_c': 0.0325692, 'age_sbp_gte_110': -0.1035985, 'age_dm': -0.2417542, 'age_smoking': -0.0791142, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1671492, 'constant': -3.819975},
            'male': {'age': 0.7099847, 'non_hdl_c': 0.1658663, 'hdl_c': -0.1144285, 'sbp_lt_110': -0.2837212, 'sbp_gte_110': 0.3239977, 'dm': 0.7189597, 'smoking': 0.3956973, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.3690075, 'egfr_gte_60': 0.0203619, 'bp_tx': 0.2036522, 'statin': -0.0865581, 'bp_tx_sbp_gte_110': -0.0322916, 'statin_non_hdl_c': 0.114563, 'age_non_hdl_c': -0.0300005, 'age_hdl_c': 0.0232747, 'age_sbp_gte_110': -0.0927024, 'age_dm': -0.2018525, 'age_smoking': -0.0970527, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1217081, 'constant': -3.500655},
        },
        'heart_failure': {
            'female': {'age': 0.8998235, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.4559771, 'sbp_gte_110': 0.3576505, 'dm': 1.038346, 'smoking': 0.583916, 'bmi_lt_30': -0.0072294, 'bmi_gte_30': 0.2997706, 'egfr_lt_60': 0.7451638, 'egfr_gte_60': 0.0557087, 'bp_tx': 0.3534442, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0981511, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.0946663, 'age_dm': -0.3581041, 'age_smoking': -0.1159453, 'age_bmi_gte_30': -0.003878, 'age_egfr_lt_60': -0.1884289, 'constant': -4.310409},
            'male': {'age': 0.8972642, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.6811466, 'sbp_gte_110': 0.3634461, 'dm': 0.923776, 'smoking': 0.5023736, 'bmi_lt_30': -0.0485841, 'bmi_gte_30': 0.3726929, 'egfr_lt_60': 0.6926917, 'egfr_gte_60': 0.0251827, 'bp_tx': 0.2980922, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0497731, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.1289201, 'age_dm': -0.3040924, 'age_smoking': -0.1401688, 'age_bmi_gte_30': 0.0068126, 'age_egfr_lt_60': -0.1797778, 'constant': -3.946391},
        },
    },
    ('base', 30): {
        'total_cvd': {
            'female': {'age': 0.5503079, 'age_squared': -0.0928369, 'non_hdl_c': 0.0409794, 'hdl_c': -0.1663306, 'sbp_lt_110': -0.1628654, 'sbp_gte_110': 0.3299505, 'dm': 0.6793894, 'smoking': 0.3196112, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.1857101, 'egfr_gte_60': 0.0553528, 'bp_tx': 0.2894, 'statin': -0.075688, 'bp_tx_sbp_gte_110': -0.056367, 'statin_non_hdl_c': 0.1071019, 'age_non_hdl_c': -0.0751438, 'age_hdl_c': 0.0301786, 'age_sbp_gte_110': -0.0998776, 'age_dm': -0.3206166, 'age_smoking': -0.1607862, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1450788, 'constant': -1.318827},
            'male': {'age': 0.4627309, 'age_squared': -0.0984281, 'non_hdl_c': 0.0836088, 'hdl_c': -0.1029824, 'sbp_lt_110': -0.2140352, 'sbp_gte_110': 0.2904325, 'dm': 0.5331276, 'smoking': 0.2141914, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.1155556, 'egfr_gte_60': 0.0603775, 'bp_tx': 0.232714, 'statin': -0.0272112, 'bp_tx_sbp_gte_110': -0.0384488, 'statin_non_hdl_c': 0.134192, 'age_non_hdl_c': -0.0511759, 'age_hdl_c': 0.0165865, 'age_sbp_gte_110': -0.1101437, 'age_dm': -0.2585943, 'age_smoking': -0.1566406, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1166776, 'constant': -1.148204},
        },
        'ascvd': {
            'female': {'age': 0.4669202, 'age_squared': -0.0893118, 'non_hdl_c': 0.1256901, 'hdl_c': -0.1542255, 'sbp_lt_110': -0.0018093, 'sbp_gte_110': 0.322949, 'dm': 0.6296707, 'smoking': 0.268292, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.100106, 'egfr_gte_60': 0.0499663, 'bp_tx': 0.1875292, 'statin': 0.0152476, 'bp_tx_sbp_gte_110': -0.0276123, 'statin_non_hdl_c': 0.0736147, 'age_non_hdl_c': -0.0521962, 'age_hdl_c': 0.0316918, 'age_sbp_gte_110': -0.1046101, 'age_dm': -0.2727793, 'age_smoking': -0.1530907, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1299149, 'constant': -1.974074},
            'male': {'age': 0.3994099, 'age_squared': -0.0937484, 'non_hdl_c': 0.1744643, 'hdl_c': -0.120203, 'sbp_lt_110': -0.0665117, 'sbp_gte_110': 0.2753037, 'dm': 0.4790257, 'smoking': 0.1782635, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': -0.0218789, 'egfr_gte_60': 0.0602553, 'bp_tx': 0.1421182, 'statin': 0.0135996, 'bp_tx_sbp_gte_110': -0.0218265, 'statin_non_hdl_c': 0.1013148, 'age_non_hdl_c': -0.0312619, 'age_hdl_c': 0.020673, 'age_sbp_gte_110': -0.0920935, 'age_dm': -0.2159947, 'age_smoking': -0.1548811, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.0712547, 'constant': -1.736444},
        },
        'heart_failure': {
            'female': {'age': 0.6254374, 'age_squared': -0.0983038, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.3919241, 'sbp_gte_110': 0.3142295, 'dm': 0.8330787, 'smoking': 0.3438651, 'bmi_lt_30': 0.0594874, 'bmi_gte_30': 0.2525536, 'egfr_lt_60': 0.2981642, 'egfr_gte_60': 0.0667159, 'bp_tx': 0.333921, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0893177, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.0974299, 'age_dm': -0.404855, 'age_smoking': -0.1982991, 'age_bmi_gte_30': -0.0035619, 'age_egfr_lt_60': -0.1564215, 'constant': -2.205379},
            'male': {'age': 0.5681541, 'age_squared': -0.1048388, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.4761564, 'sbp_gte_110': 0.30324, 'dm': 0.6840338, 'smoking': 0.2656273, 'bmi_lt_30': 0.0833107, 'bmi_gte_30': 0.26999, 'egfr_lt_60': 0.2541805, 'egfr_gte_60': 0.0638923, 'bp_tx': 0.2583631, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0391938, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.1269124, 'age_dm': -0.3273572, 'age_smoking': -0.2043019, 'age_bmi_gte_30': -0.0182831, 'age_egfr_lt_60': -0.1342618, 'constant': -1.95751},
        },
    },
    ('uacr', 10): {
        'total_cvd': {
            'female': {'age': 0.7969249, 'non_hdl_c': 0.0256635, 'hdl_c': -0.1588107, 'sbp_lt_110': -0.2255701, 'sbp_gte_110': 0.3396649, 'dm': 0.8047515, 'smoking': 0.5285338, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.4803511, 'egfr_gte_60': 0.0434472, 'bp_tx': 0.2985207, 'statin': -0.1497787, 'bp_tx_sbp_gte_110': -0.0742889, 'statin_non_hdl_c': 0.106756, 'age_non_hdl_c': -0.0778126, 'age_hdl_c': 0.0306768, 'age_sbp_gte_110': -0.0907168, 'age_dm': -0.2705122, 'age_smoking': -0.0830564, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1389249, 'ln_uacr': 0.1793037, 'missing_uacr': 0.0132073, 'constant': -3.738341},
            'male': {'age': 0.7768655, 'non_hdl_c': 0.0659949, 'hdl_c': -0.0951111, 'sbp_lt_110': -0.420667, 'sbp_gte_110': 0.3120151, 'dm': 0.698521, 'smoking': 0.4314669, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.3841364, 'egfr_gte_60': 0.009384, 'bp_tx': 0.2676494, 'statin': -0.1390966, 'bp_tx_sbp_gte_110': -0.0579315, 'statin_non_hdl_c': 0.1383719, 'age_non_hdl_c': -0.0488332, 'age_hdl_c': 0.0200406, 'age_sbp_gte_110': -0.102454, 'age_dm': -0.2236355, 'age_smoking': -0.089485, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1321848, 'ln_uacr': 0.1887974, 'missing_uacr': 0.0916979, 'constant': -3.510705},
        },
        'ascvd': {
            'female': {'age': 0.7201999, 'non_hdl_c': 0.1135771, 'hdl_c': -0.1493506, 'sbp_lt_110': -0.0726677, 'sbp_gte_110': 0.3436259, 'dm': 0.7773094, 'smoking': 0.4746662, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.3824646, 'egfr_gte_60': 0.0394178, 'bp_tx': 0.2125182, 'statin': -0.0603046, 'bp_tx_sbp_gte_110': -0.0466053, 'statin_non_hdl_c': 0.0733118, 'age_non_hdl_c': -0.0534262, 'age_hdl_c': 0.0325689, 'age_sbp_gte_110': -0.0999887, 'age_dm': -0.2411762, 'age_smoking': -0.0826941, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1444737, 'ln_uacr': 0.1501217, 'missing_uacr': 0.0050257, 'constant': -4.174614},
            'male': {'age': 0.7141718, 'non_hdl_c': 0.1602194, 'hdl_c': -0.1139086, 'sbp_lt_110': -0.2719456, 'sbp_gte_110': 0.3058719, 'dm': 0.6600631, 'smoking': 0.3884022, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.2466316, 'egfr_gte_60': 0.0151852, 'bp_tx': 0.186167, 'statin': -0.0894395, 'bp_tx_sbp_gte_110': -0.0411884, 'statin_non_hdl_c': 0.1058212, 'age_non_hdl_c': -0.028089, 'age_hdl_c': 0.0240427, 'age_sbp_gte_110': -0.0912325, 'age_dm': -0.2004894, 'age_smoking': -0.096936, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1022867, 'ln_uacr': 0.1510073, 'missing_uacr': 0.0556, 'constant': -3.85146},
        },
        'heart_failure': {
            'female': {'age': 0.9145975, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.4441346, 'sbp_gte_110': 0.3260323, 'dm': 0.9611365, 'smoking': 0.5755787, 'bmi_lt_30': 0.0008831, 'bmi_gte_30': 0.2988964, 'egfr_lt_60': 0.5915291, 'egfr_gte_60': 0.0556823, 'bp_tx': 0.3314097, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.1078596, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.0875231, 'age_dm': -0.356859, 'age_smoking': -0.1220248, 'age_bmi_gte_30': -0.0053637, 'age_egfr_lt_60': -0.1610389, 'ln_uacr': 0.2197281, 'missing_uacr': 0.0326667, 'constant': -4.841506},
            'male': {'age': 0.9111795, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.6693649, 'sbp_gte_110': 0.3290082, 'dm': 0.8377655, 'smoking': 0.4978917, 'bmi_lt_30': -0.042749, 'bmi_gte_30': 0.3624165, 'egfr_lt_60': 0.5075796, 'egfr_gte_60': 0.0137716, 'bp_tx': 0.2739963, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0645712, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.1230039, 'age_dm': -0.3013297, 'age_smoking': -0.1410318, 'age_bmi_gte_30': 0.0021531, 'age_egfr_lt_60': -0.1548018, 'ln_uacr': 0.2306299, 'missing_uacr': 0.1472194, 'constant': -4.556907},
        },
    },
    ('uacr', 30): {
        'total_cvd': {
            'female': {'age': 0.5491768, 'age_squared': -0.0937311, 'non_hdl_c': 0.0359847, 'hdl_c': -0.1642965, 'sbp_lt_110': -0.1483404, 'sbp_gte_110': 0.313353, 'dm': 0.6253766, 'smoking': 0.3147172, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.1094663, 'egfr_gte_60': 0.0550705, 'bp_tx': 0.2782433, 'statin': -0.0786239, 'bp_tx_sbp_gte_110': -0.0628947, 'statin_non_hdl_c': 0.093204, 'age_non_hdl_c': -0.0710685, 'age_hdl_c': 0.0306363, 'age_sbp_gte_110': -0.0951455, 'age_dm': -0.3168231, 'age_smoking': -0.1636391, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1265483, 'ln_uacr': 0.1142251, 'missing_uacr': -0.0055863, 'constant': -1.583738},
            'male': {'age': 0.464491, 'age_squared': -0.0998895, 'non_hdl_c': 0.0757606, 'hdl_c': -0.1031778, 'sbp_lt_110': -0.1990714, 'sbp_gte_110': 0.2715816, 'dm': 0.4754637, 'smoking': 0.2069672, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.0331103, 'egfr_gte_60': 0.0540474, 'bp_tx': 0.2189911, 'statin': -0.0331044, 'bp_tx_sbp_gte_110': -0.04534, 'statin_non_hdl_c': 0.1214535, 'age_non_hdl_c': -0.0483995, 'age_hdl_c': 0.0178997, 'age_sbp_gte_110': -0.1059324, 'age_dm': -0.2492861, 'age_smoking': -0.1561543, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1012429, 'ln_uacr': 0.1007571, 'missing_uacr': 0.0572456, 'constant': -1.398727},
        },
        'ascvd': {
            'female': {'age': 0.4629669, 'age_squared': -0.0902777, 'non_hdl_c': 0.1215214, 'hdl_c': -0.1522069, 'sbp_lt_110': 0.0092679, 'sbp_gte_110': 0.3113609, 'dm': 0.581256, 'smoking': 0.263167, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': 0.0391726, 'egfr_gte_60': 0.0492959, 'bp_tx': 0.1786178, 'statin': 0.0131058, 'bp_tx_sbp_gte_110': -0.0325135, 'statin_non_hdl_c': 0.0617093, 'age_non_hdl_c': -0.0489189, 'age_hdl_c': 0.0321079, 'age_sbp_gte_110': -0.1003185, 'age_dm': -0.2684574, 'age_smoking': -0.1547301, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.1130703, 'ln_uacr': 0.0903471, 'missing_uacr': -0.0145818, 'constant': -2.178888},
            'male': {'age': 0.3995607, 'age_squared': -0.094557, 'non_hdl_c': 0.1686692, 'hdl_c': -0.1202145, 'sbp_lt_110': -0.0555561, 'sbp_gte_110': 0.2633566, 'dm': 0.4362036, 'smoking': 0.1716233, 'bmi_lt_30': 0.0, 'bmi_gte_30': 0.0, 'egfr_lt_60': -0.0775282, 'egfr_gte_60': 0.0561236, 'bp_tx': 0.1319331, 'statin': 0.0102428, 'bp_tx_sbp_gte_110': -0.0269294, 'statin_non_hdl_c': 0.0920557, 'age_non_hdl_c': -0.0297021, 'age_hdl_c': 0.0217935, 'age_sbp_gte_110': -0.0893347, 'age_dm': -0.2081467, 'age_smoking': -0.1542716, 'age_bmi_gte_30': 0.0, 'age_egfr_lt_60': -0.0597254, 'ln_uacr': 0.0684872, 'missing_uacr': 0.0193962, 'constant': -1.873449},
        },
        'heart_failure': {
            'female': {'age': 0.6319513, 'age_squared': -0.1009284, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.3787175, 'sbp_gte_110': 0.2863393, 'dm': 0.7631221, 'smoking': 0.3355843, 'bmi_lt_30': 0.0677084, 'bmi_gte_30': 0.2517238, 'egfr_lt_60': 0.1940067, 'egfr_gte_60': 0.0664006, 'bp_tx': 0.3171436, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0970661, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.0896239, 'age_dm': -0.400743, 'age_smoking': -0.2042041, 'age_bmi_gte_30': -0.0054699, 'age_egfr_lt_60': -0.13602, 'ln_uacr': 0.1486028, 'missing_uacr': 0.011608, 'constant': -2.538952},
            'male': {'age': 0.5750236, 'age_squared': -0.1062268, 'non_hdl_c': 0.0, 'hdl_c': 0.0, 'sbp_lt_110': -0.4633994, 'sbp_gte_110': 0.2742874, 'dm': 0.612208, 'smoking': 0.2614987, 'bmi_lt_30': 0.0895459, 'bmi_gte_30': 0.2632424, 'egfr_lt_60': 0.1430472, 'egfr_gte_60': 0.0535184, 'bp_tx': 0.2417468, 'statin': 0.0, 'bp_tx_sbp_gte_110': -0.0498574, 'statin_non_hdl_c': 0.0, 'age_non_hdl_c': 0.0, 'age_hdl_c': 0.0, 'age_sbp_gte_110': -0.1193827, 'age_dm': -0.316651, 'age_smoking': -0.2046122, 'age_bmi_gte_30': -0.0216878, 'age_egfr_lt_60': -0.1165637, 'ln_uacr': 0.1366452, 'missing_uacr': 0.1078355, 'constant': -2.314872},
        },
    },
}

SOURCE_ROWS = {
    ('base', 10): ('Table S12A Base 10yr', {'age': 47, 'non_hdl_c': 48, 'hdl_c': 49, 'sbp_lt_110': 50, 'sbp_gte_110': 51, 'dm': 52, 'smoking': 53, 'bmi_lt_30': 54, 'bmi_gte_30': 55, 'egfr_lt_60': 56, 'egfr_gte_60': 57, 'bp_tx': 58, 'statin': 59, 'bp_tx_sbp_gte_110': 60, 'statin_non_hdl_c': 61, 'age_non_hdl_c': 62, 'age_hdl_c': 63, 'age_sbp_gte_110': 64, 'age_dm': 65, 'age_smoking': 66, 'age_bmi_gte_30': 67, 'age_egfr_lt_60': 68, 'constant': 69}),
    ('base', 30): ('Table S12F Base 30yr', {'age': 48, 'age_squared': 49, 'non_hdl_c': 50, 'hdl_c': 51, 'sbp_lt_110': 52, 'sbp_gte_110': 53, 'dm': 54, 'smoking': 55, 'bmi_lt_30': 56, 'bmi_gte_30': 57, 'egfr_lt_60': 58, 'egfr_gte_60': 59, 'bp_tx': 60, 'statin': 61, 'bp_tx_sbp_gte_110': 62, 'statin_non_hdl_c': 63, 'age_non_hdl_c': 64, 'age_hdl_c': 65, 'age_sbp_gte_110': 66, 'age_dm': 67, 'age_smoking': 68, 'age_bmi_gte_30': 69, 'age_egfr_lt_60': 70, 'constant': 71}),
    ('uacr', 10): ('Table S12B ACR 10yr', {'age': 49, 'non_hdl_c': 50, 'hdl_c': 51, 'sbp_lt_110': 52, 'sbp_gte_110': 53, 'dm': 54, 'smoking': 55, 'bmi_lt_30': 56, 'bmi_gte_30': 57, 'egfr_lt_60': 58, 'egfr_gte_60': 59, 'bp_tx': 60, 'statin': 61, 'bp_tx_sbp_gte_110': 62, 'statin_non_hdl_c': 63, 'age_non_hdl_c': 64, 'age_hdl_c': 65, 'age_sbp_gte_110': 66, 'age_dm': 67, 'age_smoking': 68, 'age_bmi_gte_30': 69, 'age_egfr_lt_60': 70, 'ln_uacr': 71, 'missing_uacr': 72, 'constant': 73}),
    ('uacr', 30): ('Table S12G ACR 30yr', {'age': 50, 'age_squared': 51, 'non_hdl_c': 52, 'hdl_c': 53, 'sbp_lt_110': 54, 'sbp_gte_110': 55, 'dm': 56, 'smoking': 57, 'bmi_lt_30': 58, 'bmi_gte_30': 59, 'egfr_lt_60': 60, 'egfr_gte_60': 61, 'bp_tx': 62, 'statin': 63, 'bp_tx_sbp_gte_110': 64, 'statin_non_hdl_c': 65, 'age_non_hdl_c': 66, 'age_hdl_c': 67, 'age_sbp_gte_110': 68, 'age_dm': 69, 'age_smoking': 70, 'age_bmi_gte_30': 71, 'age_egfr_lt_60': 72, 'ln_uacr': 73, 'missing_uacr': 74, 'constant': 75}),
}
SOURCE_COLUMNS = {('total_cvd', 'female'): 'C', ('total_cvd', 'male'): 'D', ('ascvd', 'female'): 'E',
                  ('ascvd', 'male'): 'F', ('heart_failure', 'female'): 'G', ('heart_failure', 'male'): 'H'}

# Footnote of each S12 sheet: cholesterol mg/dl x 0.02586 = mmol/L.
MG_DL_TO_MMOL_L = 0.02586

MODELS = ('base', 'uacr')
HORIZONS = (10, 30)
OUTCOMES = ('total_cvd', 'ascvd', 'heart_failure')
OUTCOME_ZH = {'total_cvd': '全部心血管病', 'ascvd': '动脉粥样硬化性心血管病', 'heart_failure': '心力衰竭'}

# "Allowable range" column of every Table S12 sheet (rows 4-14), in the units the
# skill reads.
ALLOWED = {
    'age': (30, 79),
    'tc_mmol_l': (3.3618, 8.2752),    # 130 and 320 mg/dl x 0.02586
    'hdl_mmol_l': (0.5172, 2.5861),   # 20 and 100 mg/dl x 0.02586; +0.0001 so 100 mg/dl survives float rounding
    'sbp_mmhg': (90, 200),
    'bmi_kg_m2': (18.5, 40),          # printed "18.5 to <40 kg/m2": 40 itself is excluded
    'egfr_ml_min_1_73m2': (15, 150),
    'uacr_mg_g': (0.1, 25000),
}
BINARY_KEYS = ('smoker', 'diabetes', 'bp_treated', 'statin')
INPUT_UNITS = {'tc_mmol_l': 'mmol/L', 'hdl_mmol_l': 'mmol/L', 'sbp_mmhg': 'mmHg', 'bmi_kg_m2': 'kg/m2',
               'egfr_ml_min_1_73m2': '', 'uacr_mg_g': 'mg/g', 'smoker': '1', 'diabetes': '1',
               'bp_treated': '1', 'statin': '1', 'age': 'a'}
# The repository unit table has no GFR unit, so skill.json leaves eGFR unitless;
# the script accepts these spellings of mL/min/1.73m2 (compared after skillkit.normalize_unit).
EGFR_UNITS = ('ml/min/1.73m^2', 'ml/min/1.73m2')
# Inputs a person can write a target for; age, sex, treatment flags, diabetes and eGFR are not targets.
TARGET_KEYS = ('sbp_mmhg', 'tc_mmol_l', 'hdl_mmol_l', 'smoker', 'bmi_kg_m2', 'uacr_mg_g')

BOUNDARY = ('边界：方程在美国 30–79 岁、没有已知心血管病的成年人中推导和验证，仅适用于这一年龄段且没有已知心血管病的人，用于其他国家人群时可能偏高或偏低；这是 PREVENT 简化方程对十年和三十年首次心血管病、'
            '动脉粥样硬化性心血管病和心力衰竭的模型估计，不是诊断，也不预测个人寿命；目标情景只是模型里的数字变化，'
            '不代表干预效果，不能据此开始、停用或调整任何药物。')
