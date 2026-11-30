"""Raw inputs of the two subjects whose LinAge the authors print (Fong et al., Nature Aging 2024).

These are NHANES 1999-2000 participants, so they are also test individuals of a benchmark this library is evaluated
on. They are kept here, at the repository root, and not in the skill. No distribution carries tests/reference_repro/:
the wheel packs only tools/lk, skills/, data/, registry/, schema/ and a few files; the sdist excludes this directory
(pyproject.toml); the `longevity` plugin's source is ./agent and the `longevity-skills` plugin's source is ./skills
(.claude-plugin/marketplace.json). tools/tests/test_packaging.py checks all four. Nothing in skills/ names them, and
tools/ci/guard.py (local test-individual check) allows such ids only under tests/reference_repro/.

Sources, all from the paper's supplementary information (CC BY 4.0):
- measured values: the data matrix MOESM8 (NHANES SI units), the row of each subject;
- comorbidity, self-health and healthcare-use indices: MOESM9 (fs1Score, fs2Score, fs3Score), encoded as the
  answers that give them; urine ACR: MOESM9 crAlbRat;
- sex of the female subject: MOESM10 RIAGENDR = 2.
The expected outputs (the numbers the authors print) live next to this file: linage_paper_examples.json (the skill's
validation.examples_ref) and test_linage_paper_examples.py, which reads this module.
"""

# MOESM8 row SEQN 10 (male): the subject of linAge_Example.xls (MOESM6) and of MOESM9; NHANES column order.
MALE_EXAMPLE = {
    "pulse_per_min": 58, "sbp_mmhg": 142, "dbp_mmhg": 95, "bmi_kg_m2": 30.94, "iron_umol_l": 14.86,
    "tibc_umol_l": 52.98, "tsat_pct": 28, "ferritin_ug_l": 32, "folate_nmol_l": 30.6, "b12_pmol_l": 281.92,
    "cotinine_ng_ml": 374.58, "tc_mmol_l": 3.62, "hdl_mmol_l": 1.31, "wbc_10e9_l": 4.6, "lymph_pct": 41.3,
    "mono_pct": 10.5, "neut_pct": 43.8, "eos_pct": 3.4, "baso_pct": 1, "lymph_10e9_l": 1.9, "mono_10e9_l": 0.5,
    "neut_10e9_l": 2, "baso_10e9_l": 0, "rbc_10e12_l": 5, "hgb_g_dl": 15.4, "hct_pct": 46.2, "mcv_fl": 92.3,
    "mch_pg": 30.9, "mchc_g_dl": 33.5, "rdw_pct": 13.7, "plt_10e9_l": 167, "mpv_fl": 9.4, "crp_mg_dl": 0.12,
    "fibrinogen_g_l": 3.13, "hba1c_pct": 5.5, "ntprobnp_pg_ml": 39.28, "albumin_g_l": 42, "alt_u_l": 20,
    "ast_u_l": 26, "alp_u_l": 86, "urea_mmol_l": 4.6, "calcium_mmol_l": 2.35, "bicarbonate_mmol_l": 21,
    "ggt_u_l": 25, "glucose_mmol_l": 4.829, "ldh_u_l": 201, "phosphorus_mmol_l": 0.969, "tbil_umol_l": 6.8,
    "total_protein_g_l": 76, "tg_mmol_l": 0.474, "uric_acid_umol_l": 356.9, "creatinine_umol_l": 79.6,
    "sodium_mmol_l": 140.9, "potassium_mmol_l": 4.28, "chloride_mmol_l": 106.3, "globulin_g_l": 34,
    "acr_mg_g": 3.97850648787598,
    # fs1Score 0.0909090909090909 = 2/22, fs2Score 0, fs3Score 3.
    "hypertension": 1, "arthritis": 1, "huq050": 3,
}

# MOESM8 row SEQN 24 (female), printed in MOESM9.
FEMALE_EXAMPLE = {
    "pulse_per_min": 82, "sbp_mmhg": 114, "dbp_mmhg": 71, "bmi_kg_m2": 25.93, "iron_umol_l": 17.54,
    "tibc_umol_l": 66.77, "tsat_pct": 26.3, "ferritin_ug_l": 127, "folate_nmol_l": 22.2, "b12_pmol_l": 479.7,
    "cotinine_ng_ml": 255.19, "tc_mmol_l": 5.66, "hdl_mmol_l": 2.72, "wbc_10e9_l": 9.4, "lymph_pct": 39.1,
    "mono_pct": 7.4, "neut_pct": 51.6, "eos_pct": 1.5, "baso_pct": 0.6, "lymph_10e9_l": 3.7, "mono_10e9_l": 0.7,
    "neut_10e9_l": 4.9, "baso_10e9_l": 0.1, "rbc_10e12_l": 4.34, "hgb_g_dl": 14.7, "hct_pct": 42, "mcv_fl": 96.7,
    "mch_pg": 30.8, "mchc_g_dl": 31.8, "rdw_pct": 12.7, "plt_10e9_l": 331, "mpv_fl": 8.7, "crp_mg_dl": 0.08,
    "fibrinogen_g_l": 2.81, "hba1c_pct": 5.3, "ntprobnp_pg_ml": 15.27, "albumin_g_l": 47, "alt_u_l": 20,
    "ast_u_l": 18, "alp_u_l": 114, "urea_mmol_l": 3.6, "calcium_mmol_l": 2.45, "bicarbonate_mmol_l": 24,
    "ggt_u_l": 57, "glucose_mmol_l": 4.718, "ldh_u_l": 135, "phosphorus_mmol_l": 1.227, "tbil_umol_l": 6.8,
    "total_protein_g_l": 76, "tg_mmol_l": 0.847, "uric_acid_umol_l": 226, "creatinine_umol_l": 53,
    "sodium_mmol_l": 136.9, "potassium_mmol_l": 4.39, "chloride_mmol_l": 100.3, "globulin_g_l": 29,
    "acr_mg_g": 6.44030770298765,
    # fs1Score 0.227272727272727 = 5/22; fs2Score 1 = fair x 2 x (1 - 0.5 better); fs3Score 2.
    "hypertension": 1, "asthma": 1, "arthritis": 1, "thyroid_disease": 1, "osteoporosis": 1,
    "fair_general_health": 1, "better_current_health": 1, "huq050": 2,
}
