"""The data-source manifest, the benchmark registry and evaluation mode."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk.cli import main  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402

SOURCES = json.loads((ROOT / "data" / "sources.json").read_text())["sources"]
BENCHMARKS = json.loads((ROOT / "data" / "benchmarks.json").read_text())["benchmarks"]


def test_every_listed_source_exists_and_pinned_files_are_unchanged():
    assert len({s["id"] for s in SOURCES}) == len(SOURCES)
    for s in SOURCES:
        path = ROOT / s["path"]
        assert path.exists(), s["path"]
        for field in ("what_zh", "source", "licence", "derived_by", "tier"):
            assert s.get(field), (s["id"], field)
        if s.get("sha256"):
            assert hashlib.sha256(path.read_bytes()).hexdigest() == s["sha256"], f"{s['path']} changed: update data/sources.json with it"


def test_every_reference_file_is_listed():
    listed = {s["path"] for s in SOURCES}
    for path in (ROOT / "data" / "reference").iterdir():
        if path.suffix != ".md":
            assert f"data/reference/{path.name}" in listed, f"{path.name} is not in data/sources.json"
    for name in ("data/effects.jsonl", "data/biological_variation.json", "data/readout_noise.json"):
        assert name in listed


def test_benchmarks_name_real_skills_and_sources():
    catalog = {s["name"] for s in json.loads((ROOT / "catalog.json").read_text())["skills"]}
    ids = {s["id"] for s in SOURCES}
    for b in BENCHMARKS:
        assert set(b["answer_sources"]) <= catalog, b["id"]
        assert {k for k in b["library_overlap"]} <= ids | catalog, b["id"]


def test_evaluation_mode_holds_out_answer_sources(monkeypatch, capsys):
    assert Library(ROOT).excluded() == [] and "opengenes" in Library(ROOT).skills
    monkeypatch.setenv("LONGEVITY_EVAL", "longevitybench")
    lib = Library(ROOT)
    assert lib.evaluation == "longevitybench" and set(lib.excluded()) == {"opengenes", "synergy-age"}
    assert "opengenes" not in lib.skills and lib.stamp()["evaluation"] == "longevitybench"
    with pytest.raises(LKError) as err:
        lib.skill("synergy-age")
    assert err.value.code == "excluded_for_evaluation"
    assert "ckd-epi-2021-egfr" in lib.skills, "methods that do not hold the answers stay available"
    monkeypatch.setenv("LONGEVITY_EVAL", "not-a-benchmark")
    assert Library(ROOT).evaluation is None
    monkeypatch.delenv("LONGEVITY_EVAL")
    assert main(["--library", str(ROOT), "--eval", "longevitybench", "version"]) == 0
    assert json.loads(capsys.readouterr().out)["evaluation"] == "longevitybench"
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    assert main(["--library", str(ROOT), "sources"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out["sources"]) == len(SOURCES) and {b["id"] for b in out["benchmarks"]} >= {"longevitybench", "agingagentbench"}
