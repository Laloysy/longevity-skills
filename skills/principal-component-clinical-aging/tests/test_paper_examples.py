"""LinAge against the numbers the authors print for two of their subjects.

Expected values come only from the paper's supplementary files:
- linAge_Example.xls (MOESM6), sheet example_males (the authors' worked example, a man): chronAge 43.1666 years,
  sum(beta_i*para_i) 7.389850952344081, DeltaAge 5.370465592344081, bioAge 48.537065592344085.
- The data matrix with LinAge (MOESM9): the same man with chronAge in whole years (43; delAge 5.40705095234407,
  linAge 48.4070509523441), and a woman (chronAge 53, delAge 3.91880108714463, linAge 56.9188010871446).

Both subjects are NHANES 1999-2000 participants. Their raw inputs are not shipped with the skill: they are in
tests/reference_repro/linage_paper_rows.py at the repository root, and this file skips when that module is absent
(an installed copy of the library). In the repository the test always runs.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_manifest import TOL, _run  # noqa: E402

ROWS = ROOT.parents[1] / "tests" / "reference_repro" / "linage_paper_rows.py"


def _rows():
    if not ROWS.is_file():
        pytest.skip("the authors' subjects are kept in the repository only (tests/reference_repro/)")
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


def test_rows_are_not_shipped_with_the_skill():
    shipped = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ROOT.rglob("*")
                        if p.is_file() and p.suffix in (".py", ".md", ".json", ".csv"))
    assert ("SE" + "QN") not in shipped.upper(), "no NHANES participant id in the skill"
    assert json.loads((ROOT / "skill.json").read_text(encoding="utf-8"))["validation"]["status"] == "reproduced"
