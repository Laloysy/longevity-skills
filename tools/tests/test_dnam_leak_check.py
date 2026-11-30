"""leak_check of the DNAm partial-age fit: the metadata report is required (synthetic ids only)."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

pytest.importorskip("numpy")
pytest.importorskip("pandas")
from tools.reference.fit_dnam_partial_age import leak_check  # noqa: E402

LOADED = {"GSE900001": {"samples": ["GSM9000011", "GSM9000012"]}}


def _layout(tmp_path: Path, report=None) -> Path:
    """<tmp>/splits/list.json and, when given, <tmp>/dnam/leak_check_report.json (the layout leak_check reads)."""
    (tmp_path / "splits").mkdir()
    exclusion = tmp_path / "splits" / "list.json"
    exclusion.write_text(json.dumps({"geo_series": ["GSE900099"], "geo_gsm": ["GSM9000999"]}))
    if report is not None:
        (tmp_path / "dnam").mkdir()
        (tmp_path / "dnam" / "leak_check_report.json").write_text(report if isinstance(report, str) else json.dumps(report))
    return exclusion


def test_missing_metadata_report_stops(tmp_path):
    with pytest.raises(SystemExit) as e:
        leak_check(_layout(tmp_path), LOADED)
    assert "leak_check_report.json" in str(e.value) and "missing" in str(e.value)


def test_unreadable_or_malformed_metadata_report_stops(tmp_path):
    with pytest.raises(SystemExit):
        leak_check(_layout(tmp_path, report="{not json"), LOADED)


def test_malformed_metadata_report_not_a_table_stops(tmp_path):
    with pytest.raises(SystemExit):
        leak_check(_layout(tmp_path, report=[1, 2]), LOADED)


def test_clean_metadata_report_passes_and_is_recorded(tmp_path):
    out = leak_check(_layout(tmp_path, report={"GSE900001": {"gsm_in_exclusion": 0, "title_matches": 0}}), LOADED)
    assert out["series"]["GSE900001"]["metadata_report"] == "clean"


def test_flagged_series_stops(tmp_path):
    with pytest.raises(SystemExit) as e:
        leak_check(_layout(tmp_path, report={"GSE900001": {"title_matches": 2}}), LOADED)
    assert "flags GSE900001" in str(e.value)


def test_series_or_sample_on_the_list_still_stops(tmp_path):
    exclusion = _layout(tmp_path, report={})
    with pytest.raises(SystemExit):
        leak_check(exclusion, {"GSE900099": {"samples": []}})
    with pytest.raises(SystemExit):
        leak_check(exclusion, {"GSE900001": {"samples": ["GSM9000999"]}})
