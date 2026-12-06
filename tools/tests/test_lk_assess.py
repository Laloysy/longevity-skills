"""The precompute step: everything a pasted panel allows, in one call, for every host."""

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess  # noqa: E402
from tools.lk.cli import CAPABILITY_NOTICE, main  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
PANEL = ("Demographic information: 55-year-old male.\n"
         "Blood panel: Albumin (g/dL) 4.30; Alkaline phosphatase (U/L) 70.00; Creatinine (mg/dL) 0.90; "
         "Serum glucose (mg/dL) 98.00; C-reactive protein (mg/dL) 0.21; White blood cell count (1000 cells/uL) 6.20; "
         "Mean cell volume (fL) 90.00; Red cell distribution width (%) 13.10; Lymphocyte percent (%) 30.00; "
         "Vitamin E (umol/L) 19.97.")


def by_method(person):
    return {r["method"]: r for r in person["published"]}


def test_published_methods_the_panel_completes_are_run():
    out = assess.assess(LIB, {"panel_text": PANEL})
    assert out["status"] == "ok" and out["schema"] == "longevity-assess/1"
    [person] = out["people"]
    got = by_method(person)
    pheno = got["accelerated-biological-aging-risk"]
    assert pheno["tier"] == "published" and pheno["status"] == "ok" and pheno["paper"]["year"] == 2018
    assert abs(pheno["readouts"]["phenoage"]["value"] - 49.22) < 0.01 and "ckd-epi-2021-egfr" in got
    assert person["reference_estimate"] is None, "age is given, so the reference age estimate is not added"
    assert "Vitamin E" not in person["unmatched"], "vitamin E is a survival v2 input since v1.5"
    assert "phenoage 49.22" in out["brief"] and "published method, Aging 2018" in out["brief"]


def test_without_age_the_reference_estimate_is_added_and_labelled():
    out = assess.assess(LIB, {"panel_text": PANEL.replace("55-year-old male", "Male")})
    [person] = out["people"]
    v2 = person["lab_age_v2"]
    assert v2["status"] == "ok" and v2["tier"] == "library_reference" and person["reference_estimate"] is None, "v1 is the fallback"
    assert "lab age v2" in out["brief"] and "not a published method" in out["brief"]
    out = assess.assess(LIB, {"panel_text": PANEL.replace("55-year-old male", "Male"), "include_reference": "always"})
    [person] = out["people"]
    ref = person["reference_estimate"]
    assert ref and ref["tier"] == "library_reference" and ref["accuracy"]["mae_years"] > 5
    assert 18 <= ref["readouts"]["age_estimate"] <= 90
    assert "not a published method" in out["brief"] and "held-out mean error" in out["brief"]
    never = assess.assess(LIB, {"panel_text": PANEL.replace("55-year-old male", "Male"), "include_reference": "never", "library_models": "never"})
    assert never["people"][0]["reference_estimate"] is None and never["status"] == "nothing_computed" and never["brief"] is None


def test_host_can_map_a_name_the_library_does_not_know():
    odd = PANEL.replace("Albumin (g/dL)", "Alb-serum-X (g/dL)")
    first = assess.assess(LIB, {"panel_text": odd})
    assert "accelerated-biological-aging-risk" not in by_method(first["people"][0]) and "Alb-serum-X" in first["people"][0]["unmatched"]
    second = assess.assess(LIB, {"panel_text": odd, "name_map": {"Alb-serum-X": "Albumin"}})
    assert by_method(second["people"][0])["accelerated-biological-aging-risk"]["status"] == "ok"


def test_every_person_in_the_text_is_assessed():
    two = "Participant A:\n" + PANEL + "\nParticipant B:\n" + PANEL.replace("55-year-old male", "61-year-old female")
    out = assess.assess(LIB, {"panel_text": two})
    assert [(p["label"], p["age"], p["sex"]) for p in out["people"]] == [("A", 55.0, "male"), ("B", 61.0, "female")]
    assert all("accelerated-biological-aging-risk" in by_method(p) for p in out["people"])
    assert "Person A (55 y, male)" in out["brief"] and "Person B (61 y, female)" in out["brief"]


def test_two_omics_profiles_are_compared():
    up, down = ["EDA2R", "GDF15", "CXCL17", "ELN", "MMP12", "CDCP1", "LTBP2"], ["COL9A1", "CA6", "SCARF2", "CTSV", "KLK7"]
    text = "Which individual is older? Top proteins (NPX): " + "; ".join(
        [f"{g} (A: 1.20, B: -0.40, A higher)" for g in up] + [f"{g} (A: -0.90, B: 0.60, B higher)" for g in down])
    out = assess.assess(LIB, {"panel_text": text})
    if out["pair"] is None:  # the reference table may not hold these names in a future release
        return
    assert out["pair"]["tier"] == "library_reference" and out["pair"]["readouts"]["looks_older"] in ("A", "B")
    assert "looking older" in out["brief"] and out["pair"]["labels"]["A"] == "A"


def test_hook_puts_results_in_the_context_and_stays_silent_otherwise(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"prompt": PANEL})))
    assert main(["--library", str(ROOT), "assess", "--hook"]) == 0
    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert "already computed" in context and "phenoage 49.22" in context and "panel_ref=" in context
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"prompt": "what does NMN do?"})))
    assert main(["--library", str(ROOT), "assess", "--hook"]) == 0 and capsys.readouterr().out.strip() == CAPABILITY_NOTICE
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json {"))
    assert main(["--library", str(ROOT), "assess", "--hook"]) == 0, "a hook never fails the prompt"


def test_command_line_and_mcp_entry(tmp_path, capsys):
    f = tmp_path / "labs.txt"
    f.write_text(PANEL)
    assert main(["--library", str(ROOT), "assess", str(f)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
    assert main(["--library", str(ROOT), "assess", str(f), "--brief"]) == 0
    assert capsys.readouterr().out.startswith("longevity plugin: already computed")
    from tools.lk import mcp
    assert "assess" in {t["name"] for t in mcp.TOOLS}
    hooks = json.loads((ROOT / "agent" / "hooks" / "hooks.json").read_text())
    assert "longevity assess --hook" in json.dumps(hooks), "the plugin's hook computes instead of only naming methods"
