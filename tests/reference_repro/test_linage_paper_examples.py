"""LinAge against the numbers the authors print for two of their subjects.

Expected values come only from the paper's supplementary files:
- linAge_Example.xls (MOESM6), sheet example_males (the authors' worked example, a man): chronAge 43.1666 years,
  sum(beta_i*para_i) 7.389850952344081, DeltaAge 5.370465592344081, bioAge 48.537065592344085.
- The data matrix with LinAge (MOESM9): the same man with chronAge in whole years (43; delAge 5.40705095234407,
  linAge 48.4070509523441), and a woman (chronAge 53, delAge 3.91880108714463, linAge 56.9188010871446).

Both subjects are NHANES 1999-2000 participants, so their raw inputs (linage_paper_rows.py), the printed examples
the skill's validation points to (linage_paper_examples.json, skill.json `validation.examples_ref`) and this test with
its expected outputs all live here, in the repository's tests/reference_repro/, which no skill copy, package or plugin
carries. Nothing in skills/principal-component-clinical-aging/ gives their ages, sexes or outputs; the last test
checks that.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "skills" / "principal-component-clinical-aging"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from test_manifest import TOL, _run  # noqa: E402

ROWS = Path(__file__).resolve().parent / "linage_paper_rows.py"
EXAMPLES = Path(__file__).resolve().parent / "linage_paper_examples.json"


@pytest.fixture(autouse=True)
def _outside_evaluation_mode(monkeypatch):
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)  # the reproduction itself never runs in evaluation mode


def _rows():
    spec = importlib.util.spec_from_file_location("linage_paper_rows", ROWS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_paper_example_male_spreadsheet(tmp_path: Path):
    code, result, _out = _run(tmp_path, _rows().MALE_EXAMPLE, 43.1666, "male")
    assert code == 0
    assert result["missing_count"] == 0
    assert result["linage_delta_years"] == pytest.approx(5.370465592344081, abs=TOL)
    assert result["linage_years"] == pytest.approx(48.537065592344085, abs=TOL)
    terms = result["linage_delta_years"] - 7.46 + 0.0183 * 43.1666 * 12
    assert terms == pytest.approx(7.389850952344081, abs=TOL)


def test_paper_example_male_matrix(tmp_path: Path):
    code, result, _out = _run(tmp_path, _rows().MALE_EXAMPLE, 43, "男")
    assert code == 0
    assert result["linage_delta_years"] == pytest.approx(5.40705095234407, abs=TOL)
    assert result["linage_years"] == pytest.approx(48.4070509523441, abs=TOL)
    assert result["comorbidity_index"] == pytest.approx(0.0909090909090909, abs=TOL)
    assert result["ldl_mmol_l"] == pytest.approx(2.2152, abs=TOL)


def test_paper_example_female_matrix(tmp_path: Path):
    code, result, _out = _run(tmp_path, _rows().FEMALE_EXAMPLE, 53, "female")
    assert code == 0
    assert result["linage_delta_years"] == pytest.approx(3.91880108714463, abs=TOL)
    assert result["linage_years"] == pytest.approx(56.9188010871446, abs=TOL)
    assert result["comorbidity_index"] == pytest.approx(0.227272727272727, abs=TOL)
    assert result["self_health_index"] == 1
    assert result["healthcare_use_code"] == 2
    assert result["ldl_mmol_l"] == pytest.approx(2.7706, abs=TOL)


def test_nothing_of_the_two_subjects_ships_with_the_skill():
    shipped = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ROOT.rglob("*")
                         if p.is_file() and p.suffix in (".py", ".md", ".json", ".csv", ".txt"))
    assert ("SE" + "QN") not in shipped.upper(), "no NHANES participant id in the skill"
    examples = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    # decimals only: whole ages such as 43 occur everywhere for other reasons
    printed = {repr(v) for e in examples for v in e["values"] if isinstance(v, float)} | {"43.1666", "0.0909090909090909", "0.227272727272727",
                                                                   "2.2152", "2.7706"}
    leaked = sorted(v for v in printed if v in shipped)
    assert not leaked, f"printed values of the two subjects found in the skill: {leaked}"
    manifest = json.loads((ROOT / "skill.json").read_text(encoding="utf-8"))
    assert manifest["validation"] == {"status": "reproduced", "examples_ref": "tests/reference_repro/linage_paper_examples.json"}
    assert {e["test"].split("::")[1] for e in examples} == {
        "test_paper_example_male_spreadsheet", "test_paper_example_male_matrix", "test_paper_example_female_matrix"}
