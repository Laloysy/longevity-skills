"""Intervention advice: cautions checked against a person's facts, and a lean derived by fixed rules."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import advise  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402

LIB = Library(ROOT)
SRC = {"title": "fixture", "year": 2020, "doi": None, "pmid": None, "url": "https://example.org", "kind": "guideline"}
FIXTURE = {"interventions": [
    {"id": "caloric_restriction", "names_en": ["caloric restriction", "calorie restriction"], "names_zh": ["热量限制"], "kind": "lifestyle",
     "status": {"text": "fixture"},
     "human_evidence": [{"claim_zh": "示例", "design": "RCT", "direction": "benefit", "source": SRC, "quote": "q", "verified": True}],
     "cautions": [
         {"level": "avoid", "applies_when": [{"field": "bmi", "op": "<", "value": 18.5}], "reason_zh": "体重过低", "source": SRC, "quote": "q"},
         {"level": "avoid", "applies_when": [{"field": "pregnant", "op": "is", "value": True}], "reason_zh": "妊娠", "source": SRC, "quote": "q"},
         {"level": "caution", "applies_when": [{"field": "medication", "op": "has", "value": "insulin"}], "reason_zh": "低血糖风险", "source": SRC, "quote": "q"},
         {"level": "caution", "applies_when": [{"field": "age", "op": ">=", "value": 65}, {"field": "condition", "op": "has", "value": "sarcopenia"}],
          "reason_zh": "老年肌少症", "source": SRC, "quote": "q"},
         {"level": "caution", "applies_when": [{"field": "other", "op": "text", "value": "history of syncope"}], "reason_zh": "其他", "source": SRC, "quote": "q"}],
     "monitoring": [{"what": "体重", "why": "防止过度下降", "source": SRC}]},
    {"id": "rapamycin", "names_en": ["rapamycin", "sirolimus"], "names_zh": ["雷帕霉素"], "kind": "drug", "status": {"text": "fixture"},
     "human_evidence": [], "cautions": [], "monitoring": []},
    {"id": "fisetin", "names_en": ["fisetin"], "names_zh": ["漆黄素"], "kind": "supplement", "status": {"text": "fixture"},
     "human_evidence": [{"claim_zh": "示例", "design": "RCT", "direction": "no_effect", "source": SRC, "quote": "q", "verified": True}],
     "cautions": [], "monitoring": []}]}


@pytest.fixture(autouse=True)
def table(monkeypatch):
    monkeypatch.setattr(advise, "load_table", lambda lib: FIXTURE)


def run(**payload):
    return advise.advise(LIB, payload)


def test_lean_follows_the_fixed_rules():
    everything_known = dict(intervention="热量限制", age=52, bmi=27.5, pregnant=False, conditions=[], medications=[])
    ok = run(**everything_known)
    assert ok["status"] == "ok" and ok["lean"] == "reasonable_to_consider" and ok["missing_facts"] == []
    assert [c["applies"] for c in ok["checks"]] == ["not_checkable"], "cautions that do not apply are not listed; the uncheckable one is shown"
    thin = run(**{**everything_known, "bmi": 17.9})
    assert thin["lean"] == "not_advised" and thin["checks"][0]["reason_zh"] == "体重过低" and thin["checks"][0]["applies"] is True
    on_insulin = run(**{**everything_known, "medications": ["insulin"]})
    assert on_insulin["lean"] == "clinician_first"
    old = run(**{**everything_known, "age": 70, "conditions": ["sarcopenia"]})
    assert old["lean"] == "clinician_first", "a rule with two conditions applies only when both hold"
    assert run(**{**everything_known, "age": 70})["lean"] == "reasonable_to_consider"
    assert run(intervention="sirolimus", conditions=[], medications=[])["lean"] == "clinician_first", "a prescription drug always goes to a clinician"
    assert run(intervention="漆黄素")["lean"] == "insufficient_human_evidence"


def test_missing_facts_are_reported_not_assumed():
    out = run(intervention="calorie restriction", age=40)
    assert out["lean"] == "reasonable_to_consider" and set(out["missing_facts"]) == {"bmi", "pregnant", "medications"}
    unknown = [c for c in out["checks"] if c["applies"] == "unknown"]
    assert len(unknown) == 3 and any("缺少" in c for c in out["caveats_zh"])
    assert "conditions" not in out["missing_facts"], "the sarcopenia rule cannot apply at 40, so its condition is not asked for"


def test_facts_are_read_from_a_pasted_report():
    text = "52-year-old male. BMI 17.2 kg/m2; LDL (mg/dL) 130; Glycohemoglobin (%) 5.6"
    out = run(intervention="热量限制", panel_text=text)
    assert out["facts_used"]["age"] == 52 and out["facts_used"]["bmi"] == 17.2 and out["facts_used"]["hba1c"] == 5.6
    assert abs(out["facts_used"]["ldl"] - 3.362) < 0.01, "mg/dL is converted to mmol/L"
    assert out["lean"] == "not_advised"


def test_names_vocabulary_and_unknown_interventions():
    assert run(intervention="16:8 calorie restriction plan", bmi=25)["intervention"]["id"] == "caloric_restriction"
    missing = run(intervention="冷水浴")
    assert missing["status"] == "not_in_table" and "library_evidence" in missing and "rapamycin" in missing["interventions_in_table"]
    with pytest.raises(LKError):
        run(intervention="热量限制", conditions=["made_up_condition"])
    with pytest.raises(LKError):
        run()
    out = run(intervention="热量限制", bmi=25)
    assert "不给剂量" in out["caveats_zh"][0] and out["monitoring"][0]["what"] == "体重" and out["library_evidence"]["counts"] is not None


def test_command_line_and_mcp_entry(capsys):
    from tools.lk.cli import main
    assert main(["--library", str(ROOT), "advise", "热量限制", "--age", "52", "--fact", "bmi=17", "--no-conditions", "--no-medications", "--pregnant", "no"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["lean"] == "not_advised" and out["missing_facts"] == []
    from tools.lk import mcp
    tool = next(t for t in mcp.TOOLS if t["name"] == "advise_intervention")
    assert "gout" in tool["inputSchema"]["properties"]["conditions"]["items"]["enum"]
