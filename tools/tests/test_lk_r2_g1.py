"""Second review round, group G1: one person splitter, assess status and pairs, units, hook gate, input checks.
Self-made fixtures only (values made up here or built from the shipped reference tables; no benchmark text)."""

import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import aliases, assess, clinical_v2 as cv, compare, omics_labels, panel, reference  # noqa: E402
from tools.lk.cli import main  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402
from tools.lk.mcp import TOOLS  # noqa: E402

LIB = Library(ROOT)
LINAGE = "principal-component-clinical-aging"
LABS = "Albumin 45 g/L\nCreatinine 80 umol/L\nGlucose 5.2 mmol/L\nCRP 1.2 mg/L\nWBC 6 10^9/L\nMCV 90 fL\nRDW 13 %\nALP 70 U/L"
OLD_LABS = "Albumin 34 g/L\nCreatinine 150 umol/L\nGlucose 6.5 mmol/L\nCRP 9 mg/L\nWBC 8 10^9/L\nMCV 99 fL\nRDW 16 %\nALP 110 U/L"


def _cpgs(n=150, shift=0.05, seed=1):
    """Young (25) and old (70) blood profiles (beta) from the shipped methylation reference curves, on CpGs that are
    also in the direction table. Realistic values: the methylation scale gate and fit check accept them (values all
    near 0.5 are refused as not fitting the blood reference). `shift` is kept for the callers; unused."""
    import gzip
    from tools.lk import dnam_age
    tab = compare._load(LIB, "methylation")
    meta = dnam_age.load_meta(LIB)
    k = len(meta["knots"]) + 2
    rows = []
    with gzip.open(ROOT / meta["parameters"]["file"], "rt") as fh:
        next(fh)
        for line in fh:
            c, _, rest = line.partition(",")
            if c in tab:
                v = [float(x) for x in rest.split(",")]
                rows.append((v[-1], c, v[:k], v[k]))
    rows.sort(reverse=True)
    rnd = random.Random(seed)

    def prof(age):
        out = {}
        for _i, c, b, sd in rows[:n]:
            m = sum(x * y for x, y in zip(b, dnam_age.basis(age, meta["knots"]))) + rnd.gauss(0, 0.3 * sd)
            out[c] = round(2 ** m / (1 + 2 ** m), 3)
        return out
    return prof(25), prof(70)


def _block(vals):
    return "\n".join(f"{k} {v}" for k, v in vals.items())


# ---- R-P0-1: status and "already computed" only when something was computed -----------------------------------------

def test_nothing_computed_when_the_pair_could_not_be_compared():
    out = assess.assess(LIB, {"panel_text": "A: male\nAlbumin 45 g/L\nB: female\nAlbumin 40 g/L"})
    assert out["status"] == "nothing_computed" and out["pair_v2"]["status"] == "not_computed"
    assert "already computed" not in out["brief"] and "nothing could be computed" in out["brief"]


# ---- R-P0-2: one person splitter -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,labels", [
    ("Me:\nx 1\nMy wife:\nx 2", ["Me", "My wife"]),
    ("我：\nx 1\n我老公：\nx 2", ["我", "我老公"]),
    ("我爸：\nx 1\n我：\nx 2", ["我爸", "我"]),
    ("患者一：\nx 1\n患者二：\nx 2", ["患者一", "患者二"]),  # R3 L3-P2-9: the label stays as written
    ("Sample Mom:\nx 1\nSample Kid:\nx 2", ["Mom", "Kid"]),
    ("Donor OLD\nx 1\nDonor young\nx 2", ["OLD", "young"]),
    ("Participant A: x 1; y 2 Participant B: x 3", ["A", "B"]),
    ("**Person 1**：\nx 1\n**Person 2**：\nx 2", ["1", "2"]),
    ("E:\nx 1\nF:\nx 2", ["E", "F"]),
    ("丙：\nx 1\n丁：\nx 2", ["丙", "丁"]),
    ("1:\nx 1\n2:\nx 2", ["1", "2"]),
])
def test_split_people_reads_the_common_ways_of_marking_people(text, labels):
    got = panel.split_people(text)
    assert [p["label"] for p in got] == labels
    assert all(isinstance(p["offset"], int) and text[p["offset"]:].strip() for p in got)
    assert [x[0] for x in omics_labels.split_people(text)] == labels, "omics callers use the same splitter"


@pytest.mark.parametrize("text", ["K: 4.1 mmol/L\nNa: 140 mmol/L\nP: 1.1 mmol/L", "1: Albumin 45 g/L\n2: Creatinine 80 umol/L",
                                  "Patient history: none\nPatient notes: fine"])
def test_lab_lines_are_not_people(text):
    assert [p["label"] for p in panel.split_people(text)] == [None]


def test_one_sample_with_the_same_id_at_two_values_is_refused():
    young, old = _cpgs(40)
    text = _block(young) + "\n" + _block(old)  # two samples run together without marks
    out = assess.assess(LIB, {"panel_text": text})
    m = out["methylation"][0]
    assert m["status"] == "input_problem" and m["conflicting_ids"] and "people" in m["message_zh"]
    assert out["status"] == "nothing_computed"
    direct = reference.estimate_from_payload(LIB, {"panel_text": text})
    assert direct["status"] == "input_problem" and direct["conflicting_ids"]


# ---- R-P0-3: explicit people with omics data go to the omics readers ----------------------------------------------

def test_people_with_cpg_texts_are_compared_as_methylation_not_labs():
    young, old = _cpgs()
    out = assess.assess(LIB, {"people": [{"label": "Mom", "text": _block(old)}, {"label": "Kid", "text": _block(young)}]})
    assert out["status"] == "ok" and out["people"] == [] and out["pair"]["modality"] == "methylation"
    assert out["pair"]["readouts"]["p_older_by_label"]["Mom"] > 0.5
    assert "lab age v2" not in out["brief"]


def test_people_mixing_one_lab_panel_and_one_cpg_profile():
    young, _ = _cpgs()
    out = assess.assess(LIB, {"people": [{"label": "Dad", "text": "male\n" + LABS}, {"label": "Kid", "text": _block(young)}]})
    assert [p["label"] for p in out["people"]] == ["Dad"] and out["people"][0]["lab_age_v2"]["status"] == "ok"
    assert [m["label"] for m in out["methylation"]] == ["Kid"] and out["methylation"][0]["status"] == "ok"


# ---- R-P1-1: the known-age comparison is not cut at 80 ------------------------------------------------------------

def test_known_age_above_80_uses_the_80_to_110_tail():
    out = assess.assess(LIB, {"panel_text": f"A: 85-year-old male\n{OLD_LABS}\nB: male\n{OLD_LABS}"})
    ka = out["pair_v2"]["known_age"]
    assert ka["person"] == "A" and ka["other"] == "B" and ka["p_older_by_label"]["B"] > 0.0
    assert set(out["pair_v2"]["p_older_by_label"]) == {"A", "B"}


# ---- R-P1-3: the prompt hook needs values, not ids ---------------------------------------------------------------------

def test_hook_gate_counts_values_not_names():
    young, _ = _cpgs(6)
    assert not assess.has_personal_measurements(" ".join(young) + " are in the clock?")
    assert assess.has_personal_measurements(_block(young))
    assert not assess.has_personal_measurements("cg00000029 0.5\ncg00000108 0.4")
    assert not assess.has_personal_measurements("Albumin 45 g/L, creatinine 80 umol/L")
    assert assess.has_personal_measurements("Albumin 45 g/L, creatinine 80 umol/L, glucose 5.2 mmol/L")


# ---- R-P1-5: units read the same everywhere; a published method says why it failed --------------------------------

def test_one_unit_table_for_every_reader():
    assert reference.convert("hba1c", 48, "mmol/mol") == pytest.approx(6.543, abs=0.01)
    assert reference.convert("hematocrit", 0.43, aliases.unit_key("L/L")) == pytest.approx(43)
    assert reference.convert("wbc", 6, aliases.unit_key("G/L")) == 6
    assert reference.convert("glucose", 100, aliases.unit_key("mg%")) == pytest.approx(5.55)
    assert reference.convert("hemoglobin", 14, aliases.unit_key("g/100mL")) == 14
    assert reference.convert("weight", 130, aliases.unit_key("斤")) == 65
    rows = aliases.translate_rows([{"item": "HbA1c", "value": "48", "unit": "mmol/mol"},
                                   {"item": "HCT", "value": "0.43", "unit": "L/L"}], lambda n: False)
    assert rows[0]["unit"] == "%" and float(rows[0]["value"]) == pytest.approx(6.543, abs=0.01)
    assert rows[1]["unit"] == "%" and float(rows[1]["value"]) == pytest.approx(43)


def test_published_method_reads_ifcc_hba1c_and_hct_fraction_and_reports_specific_reasons():
    rows = [{"item": "糖化血红蛋白", "value": "48", "unit": "mmol/mol"}, {"item": "红细胞压积", "value": "0.43", "unit": "L/L"},
            {"item": "白蛋白", "value": "45", "unit": "g/L"}, {"item": "肌酐", "value": "80", "unit": "umol/L"}]
    ok = assess._published(LIB, LINAGE, {"age": 58, "sex": "male"}, rows, 30)
    assert ok["status"] == "ok"
    bad = assess._published(LIB, LINAGE, {"age": 58, "sex": "male"},
                            rows[2:] + [{"item": "糖化血红蛋白", "value": "6.1", "unit": "mmol/L"}], 30)
    assert bad["status"] == "input_problem" and "mmol/L" in bad["message_zh"] and "糖化血红蛋白" in bad["message_zh"]


# ---- R-P1-6, R-P2-7: wrong types and values are bad_input with a reason ---------------------------------------------

@pytest.mark.parametrize("payload", [
    {"panel_text": LABS, "background": {"conditions": {"a": 1}}},
    {"panel_text": LABS, "background": {"conditions": ["diabetes", 3]}},
    {"panel_text": LABS, "background": {"smoking": ["current"]}},
    {"measurements": [{"item": "Albumin", "value": [45, 46], "unit": "g/L"}]},
    {"measurements": [{"item": "Albumin", "value": "abc", "unit": "g/L"}]},
    {"panel_text": LABS, "prior_age": {"lo": 1}},
    {"panel_text": LABS, "prior_age": ["a", "b"]},
    {"panel_text": LABS, "prior_age": "115-120"},
    {"panel_text": LABS, "modality": "metabolomics"},
    {"panel_text": LABS, "value_scale": "fpkm"},
    {"panel_text": LABS, "protein_scale": "raw"},
])
def test_assess_refuses_wrong_types_with_a_reason(payload):
    with pytest.raises(LKError) as err:
        assess.assess(LIB, payload)
    assert err.value.code == "bad_input" and str(err.value)


def test_estimate_age_values_must_be_numbers():
    young, _ = _cpgs(10)
    for bad in ({**young, next(iter(young)): "abc"}, {**young, next(iter(young)): None}, {**young, next(iter(young)): [1]}):
        with pytest.raises(LKError) as err:
            reference.estimate_from_payload(LIB, {"values": bad})
        assert err.value.code == "bad_input"


# ---- R-P1-7, L-P2-14: names that start with a number; vitamin D; "Lymphocyte 30 %" ---------------------------------

@pytest.mark.parametrize("text,item", [
    ("25-羟维生素D 20 ng/mL", "25-羟维生素D"), ("25(OH)D 30 ng/mL", "25(OH)D"), ("25-hydroxyvitamin D 30 ng/mL", None),
    ("Vitamin D, 25-hydroxy: 30 ng/mL", None), ("维生素D 30 ng/mL", "维生素D"), ("Vitamin D 30 ng/mL", "Vitamin D"),
    ("总25-羟维生素D：50 nmol/L", "总25-羟维生素D"),
])
def test_vitamin_d_spellings_are_one_analyte(text, item):
    rows = panel.parse_panel(text)[0]["rows"]
    assert len(rows) == 1 and reference.analyte_for(rows[0]["item"]) == "vitamin_d_25oh"
    assert item is None or rows[0]["item"] == item


def test_other_number_names_are_not_vitamin_d_and_lymphocyte_percent_is_read():
    assert reference.analyte_for(panel.parse_panel("1,25-dihydroxyvitamin D 40 pg/mL")[0]["rows"][0]["item"]) is None
    rows = panel.parse_panel("Lymphocyte 30 %\nNeutrophil 60 %")[0]["rows"]
    assert [reference.analyte_for(r["item"]) for r in rows] == ["lymphocyte_pct", "neutrophil_pct"]


# ---- R-P1-8, R-P2-9: two-person results keyed by the real labels; near-equal wording --------------------------------

def test_pair_v2_uses_real_labels():
    out = assess.assess(LIB, {"people": [{"label": "Dad", "text": "male\n" + OLD_LABS}, {"label": "Me", "text": "male\n" + LABS}]})
    pv = out["pair_v2"]
    assert pv["people"] == ["Dad", "Me"] and set(pv["p_older_by_label"]) == {"Dad", "Me"}
    assert pv["p_older_by_label"]["Dad"] > 0.5 and not any(k.startswith("p_A") for k in pv)
    surv = assess.assess(LIB, {"people": [{"label": "Dad", "text": "65 year old male\n" + OLD_LABS},
                                          {"label": "Me", "text": "35 year old male\n" + LABS}]})["pair_v2"]
    assert set(surv["p_survives_longer_from_now_by_label"]) == {"Dad", "Me"}


def test_identical_people_and_profiles_lean_to_neither():
    out = assess.assess(LIB, {"panel_text": f"A: male\n{LABS}\nB: male\n{LABS}"})
    assert out["pair_v2"]["p_older_by_label"]["A"] == 0.5 and "almost the same" in out["brief"]
    young, _ = _cpgs(80)
    out = assess.assess(LIB, {"panel_text": f"Sample A:\n{_block(young)}\nSample B:\n{_block(young)}"})
    ro = out["pair"]["readouts"]
    assert ro["looks_older"] == "either" and ro["looks_older_label"] is None and "almost the same" in out["brief"]
    assert "Leans to A" not in out["brief"]


# ---- L-P1-5: the person's own age and sex ----------------------------------------------------------------------------

@pytest.mark.parametrize("text,age,sex", [
    ("My wife is 62. Albumin 43 g/L", None, None),
    ("I have a 10-year-old son. Albumin 43 g/L", None, None),
    ("我爸爸80岁去世。我的化验：白蛋白 43 g/L", None, None),
    ("Mother: breast cancer at 50. I am 45. Albumin 43 g/L", 45, None),
    ("I'm 52, male. Albumin 40 g/L", 52, "male"),
    ("我今年45岁，女。白蛋白 43 g/L", 45, "female"),
    ("I am 70 kg. Albumin 40 g/L", None, None),
])
def test_relatives_do_not_set_the_persons_sex_and_first_person_ages_are_read(text, age, sex):
    p = panel.parse_panel(text)[0]
    assert p["age"] == age and p["sex"] == sex


# ---- L-P2-1: a word in the unit's place is reported, not guessed -------------------------------------------------

def test_unit_words_are_reported():
    out = assess.assess(LIB, {"panel_text": LABS.replace("45 g/L", "45 bananas").replace("80 umol/L", "80 mgdl")})
    probs = {q["message_zh"] for q in out["people"][0]["problems"]}
    assert any("bananas" in m for m in probs) and any("mgdl" in m for m in probs)
    assert panel.parse_panel("Glucose 5.2 fasting")[0]["rows"][0]["unit"] == ""


# ---- L-P2-2: exit code and a reason for an omics text that gives nothing -------------------------------------------

def test_nothing_computed_exits_3_and_short_gene_lists_say_why(tmp_path, capsys):
    f = tmp_path / "one.txt"
    f.write_text("Albumin 45 g/L\n", encoding="utf-8")
    assert main(["--library", str(ROOT), "assess", str(f)]) == 3
    assert json.loads(capsys.readouterr().out)["status"] == "nothing_computed"
    assert main(["--library", str(ROOT), "assess", str(f), "--brief"]) == 3
    capsys.readouterr()
    genes = "\n".join(f"GENE{i}X {0.01 * i - 0.3:.3f}" for i in range(25))
    out = assess.assess(LIB, {"panel_text": genes, "tissue": "whole_blood"})
    assert out["status"] == "nothing_computed" and out["omics"] and "not computed" in out["brief"]
    out = assess.assess(LIB, {"panel_text": "\n".join(f"GENE{i}X {0.01 * i - 0.3:.3f}" for i in range(30))})
    assert out["omics"] and out["omics"][0]["status"] == "not_computed" and "tissue" in out["omics"][0]["message_zh"]


# ---- L-P2-3: few CpGs are not labs; labs next to CpGs are still read ---------------------------------------------

def test_few_cpgs_are_not_labs_and_mixed_text_reads_both_parts():
    out = assess.assess(LIB, {"panel_text": "cg00000029 0.5\ncg00000108 0.9\n" + LABS})
    assert all(not r.startswith("cg") for r in out["people"][0]["unmatched"]) and out["people"][0]["lab_age_v2"]["status"] == "ok"
    assert any("CpG" in n for n in out["notes"])
    young, _ = _cpgs(60)
    out = assess.assess(LIB, {"panel_text": "male\n" + LABS + "\n" + _block(young)})
    assert out["people"] and out["people"][0]["lab_age_v2"]["status"] == "ok"
    assert out["methylation"] and out["methylation"][0]["status"] == "ok"


# ---- L-P2-4, R-P2-11: wording -------------------------------------------------------------------------------------

def test_brief_wording_for_the_tail_and_what_is_still_needed():
    out = assess.assess(LIB, {"panel_text": "male\n" + OLD_LABS})
    b = out["brief"]
    assert "cannot tell" not in b and "population age distribution" in b
    out = assess.assess(LIB, {"panel_text": "65 year old male\n" + LABS})
    assert "还需要调用" in out["brief"] and "Still needs a call" in out["brief"] and "most likely case" in out["brief"]


# ---- R-P2-5: "none" and words the model does not use ----------------------------------------------------------------

def test_none_means_empty_and_known_unmodelled_words_do_not_void_the_list():
    rows = [{"item": "Albumin", "value": 42, "unit": "g/L"}]
    none = cv.survival(LIB, rows, 65, "male", {"conditions": ["无"], "medications": ["none"]})
    said = cv.survival(LIB, rows, 65, "male", {"conditions": ["none"], "medications": ["没有"]})
    assert none["outputs"]["survival_probability"] == said["outputs"]["survival_probability"]
    # E3-P1-5 (third round): an empty list is "not known", not "none"
    empty = cv.survival(LIB, rows, 65, "male", {"conditions": [], "medications": []})
    assert empty["outputs"]["survival_probability"] != none["outputs"]["survival_probability"]
    gout = cv.survival(LIB, rows, 65, "male", {"conditions": ["gout", "diabetes"]})
    assert gout["background_used"]["diabetes"].startswith("given") and not gout["problems"]
    assert any("gout" in n and "not part of this model" in n for n in gout["not_modelled"])
    from tools.lk import advise
    assert advise.read_terms("conditions", ["没有"])["unrecognised"] == []


# ---- R-P2-6: labels without regard to case; three people; any CLI label -------------------------------------------

def test_person_facts_ignore_case_three_people_and_cli_labels(tmp_path, capsys):
    out = assess.assess(LIB, {"panel_text": f"A: male\n{LABS}\nB: female\n{LABS}", "person_facts": {"a": {"age": 50}, "b": {"age": 70}}})
    assert [p["age"] for p in out["people"]] == [50, 70]
    out = assess.assess(LIB, {"panel_text": f"A: male\n{LABS}\nB: male\n{LABS}\nC: female\n{LABS}"})
    assert out["pair_v2"] is None and any("three or more" in n for n in out["notes"])
    f = tmp_path / "p.json"
    f.write_text(json.dumps([{"label": "Mom", "text": "female\n" + LABS}, {"label": "Dad", "text": "male\n" + OLD_LABS}]), encoding="utf-8")
    assert main(["--library", str(ROOT), "assess", "--people", str(f), "--age", "Mom:60", "--age", "Dad:70"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert {p["label"]: p["age"] for p in got["people"]} == {"Mom": 60, "Dad": 70}


# ---- R-P2-8: LinAge notes -----------------------------------------------------------------------------------------

def test_linage_readout_says_what_was_computed_and_counted_as_zero():
    rows = [{"item": k, "value": v, "unit": u} for k, v, u in [
        ("总胆固醇", 5.1, "mmol/L"), ("HDL-C", 1.12, "mmol/L"), ("甘油三酯", 1.6, "mmol/L"), ("白蛋白", 44, "g/L"),
        ("肌酐", 88, "umol/L"), ("空腹血糖", 5.6, "mmol/L")]]
    r = assess._published(LIB, LINAGE, {"age": 60, "sex": "male"}, rows, 30)
    assert r["status"] == "ok" and any("counts each missing one as 0" in n for n in r["notes"])
    if "ldl_mmol_l" in r["readouts"]:
        assert any("Friedewald" in n for n in r["notes"])


# ---- interface ------------------------------------------------------------------------------------------------------

def test_mcp_schemas_take_people_for_estimate_age_and_prior_age_for_assess():
    tools = {t["name"]: t for t in TOOLS}
    assert "people" in tools["estimate_age"]["inputSchema"]["properties"]
    assess_props = tools["assess"]["inputSchema"]["properties"]
    assert "prior_age" in assess_props and "methylation" in assess_props["modality"]["enum"]
