"""data/benchmarks.json: every skill or source it names exists; the DrugAge check is recorded."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCHMARKS = json.loads((ROOT / "data" / "benchmarks.json").read_text(encoding="utf-8"))["benchmarks"]
SOURCES = {s["id"] for s in json.loads((ROOT / "data" / "sources.json").read_text(encoding="utf-8"))["sources"]}
CATALOG = {s["name"] for s in json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))["skills"]}
SKILL_DIRS = {p.parent.name for p in (ROOT / "skills").glob("*/skill.json")}


def test_library_overlap_keys_are_existing_skills_or_source_ids():
    for b in BENCHMARKS:
        for key in b["library_overlap"]:
            assert key in SOURCES or (key in CATALOG and key in SKILL_DIRS), (b["id"], key)
        for key in b.get("held_out_skills", {}):
            assert key in CATALOG and key in SKILL_DIRS, (b["id"], key)
        for key in b["answer_sources"]:
            assert key in CATALOG and key in SKILL_DIRS, (b["id"], key)


def test_clock_benchmark_names_the_epiage_skill():
    """The clock contrasts are scored with the clocks of the epiage skill: the overlap entry names that skill."""
    entry = next(b for b in BENCHMARKS if b["id"] == "agingagentbench")
    assert "epiage" in entry["library_overlap"] and "epiage" in SKILL_DIRS
    assert "epiage-clocks" not in entry["library_overlap"]


def test_drugage_check_is_recorded_with_quotes():
    entry = next(b for b in BENCHMARKS if b["id"] == "longevitybench")
    check = entry["drugage_check"]
    assert "not a data source or an answer source" in check["conclusion"]
    assert check["checked_on"] and len(check["quotes"]) >= 2 and check["checked_against"]
    assert "longevitybench" in entry["library_overlap"], "the skill holding the DrugAge table is listed"
    assert "longevitybench" not in entry["answer_sources"] and "longevitybench" not in entry.get("held_out_skills", {})
