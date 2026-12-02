"""History, medicines, schooling and smoking read from a person's own free text, and how survival v2 uses them.

All texts are made up for these tests.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, clinical_v2 as cv  # noqa: E402
from tools.lk.background_text import read_background  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)


def test_reads_history_medicines_schooling_smoking():
    bg = read_background("Woman, 66. Past medical history: type 2 diabetes, hypertension, gout. Medications: metformin 500 mg "
                         "bid, lisinopril 10mg, allopurinol. Former smoker. Education: some college.")
    assert bg["conditions"] == ["type 2 diabetes", "hypertension", "gout"]
    assert bg["medications"] == ["metformin", "lisinopril", "allopurinol"] and bg["rx_count"] == 3
    assert bg["smoking"] == "former" and bg["education"] == "some_college"


def test_relatives_and_negations():
    assert read_background("Mother had a stroke at 70. Family history of cancer. History of asthma.") == {"conditions": ["asthma"]}
    assert read_background("No significant medical history. Medications: none.") == {"conditions": ["none"], "medications": ["none"], "rx_count": 0}
    assert read_background("既往史：高血压、糖尿病。用药：二甲双胍、阿托伐他汀。不吸烟。") == {
        "conditions": ["高血压", "糖尿病"], "medications": ["二甲双胍", "阿托伐他汀"], "rx_count": 2, "smoking": "never"}
    assert read_background("Fasting glucose 5.1 mmol/L, HbA1c 5.4 %") is None


def test_combined_product_and_drug_file():
    bg = read_background("Medications: Hydrochlorothiazide; Lisinopril, Aspirin (since 2019), Potassium chloride")
    assert bg["medications"] == ["Hydrochlorothiazide; Lisinopril", "Aspirin", "Potassium chloride"] and bg["rx_count"] == 3
    drugs = cv.drug_names(LIB)
    assert cv.drug_classes("Carvedilol", drugs) == {"antihypertensive"}
    assert cv.drug_classes("Hydrochlorothiazide; Lisinopril", drugs) == {"antihypertensive"}
    assert cv.drug_classes("potassium chloride", drugs) == set()          # recognised, no modelled class
    assert cv.drug_classes("zz unheard pill", drugs) is None


def _surv_text(text, **kw):
    out = assess.assess(LIB, {"panel_text": text, **kw})
    return out["people"][0]["survival_v2"]


LABS = "Albumin 4.1 g/dL, creatinine 1.1 mg/dL, glucose 101 mg/dL, RDW 13.4 %, systolic blood pressure 138 mmHg."


def test_survival_uses_text_background_and_marks_it():
    sv = _surv_text("Man, 70 years old. " + LABS + " History of heart failure; arthritis. Medications: furosemide, digoxin, "
                    "carvedilol, potassium chloride.")
    used = sv["background_used"]
    assert used["heart_failure"].startswith("given") and "[read from the text]" in used["heart_failure"]
    assert used["diabetes"].startswith("not in the list")          # the history as written is the whole list
    assert used["rx_loop_diuretic"].startswith("given") and used["rx_digoxin"].startswith("given")
    assert used["rx_count"].startswith("given")
    plain = _surv_text("Man, 70 years old. " + LABS)
    assert sv["outputs"]["survival_probability"]["10"] < plain["outputs"]["survival_probability"]["10"]


def test_only_unmodelled_history_in_text_counts_others_absent():
    sv = _surv_text("Woman, 62 years old. " + LABS + " Medical history: arthritis.")
    assert sv["background_used"]["stroke"].startswith("not in the list")


def test_caller_background_wins_over_text():
    sv = _surv_text("Man, 70 years old. " + LABS + " History of stroke.", background={"conditions": ["none"]})
    assert sv["background_used"]["stroke"].startswith("not in the list") and "[read from the text]" not in sv["background_used"]["stroke"]


def test_not_a_history_or_medicine_list():
    bg = read_background("History of present illness: chest pain for 2 days. Medications: see attached list.")
    assert "conditions" not in bg
    model, drugs = cv.survival_model(LIB), cv.drug_names(LIB)
    vals, _how, _nm, _p = cv.background_from({**bg, "_from_text": list(bg)}, model, drugs=drugs)
    assert "rx_count" not in vals, "a list with no readable medicine gives no medicine count"
    assert read_background("Her father was a smoker and had diabetes. She never smoked.") == {"smoking": "never"}
    assert read_background("He works as a high school teacher.") is None
