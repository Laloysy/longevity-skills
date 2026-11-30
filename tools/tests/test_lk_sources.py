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


@pytest.fixture(autouse=True)
def _restore_evaluation_env():
    """`--eval` writes $LONGEVITY_EVAL into os.environ directly (cli), which monkeypatch does not track: put it back."""
    import os
    saved = os.environ.get("LONGEVITY_EVAL")
    yield
    if saved is None:
        os.environ.pop("LONGEVITY_EVAL", None)
    else:
        os.environ["LONGEVITY_EVAL"] = saved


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
    assert lib.evaluation == "longevitybench"
    assert set(lib.excluded()) == {"opengenes", "synergy-age", "principal-component-clinical-aging"}
    assert "opengenes" not in lib.skills and "evaluation" not in lib.stamp(), "the evaluation's name is not stamped on output"
    with pytest.raises(LKError) as err:
        lib.skill("synergy-age")
    assert err.value.code == "excluded_for_evaluation"
    assert "ckd-epi-2021-egfr" in lib.skills, "methods that do not hold the answers stay available"
    monkeypatch.setenv("LONGEVITY_EVAL", "not-a-benchmark")
    with pytest.raises(LKError) as err:
        Library(ROOT).evaluation
    assert err.value.code == "unknown_benchmark" and err.value.exit_code == 2
    monkeypatch.delenv("LONGEVITY_EVAL")
    assert main(["--library", str(ROOT), "--eval", "longevitybench", "version"]) == 0
    got = capsys.readouterr()
    assert "evaluation" not in json.loads(got.out) and "evaluation mode" in got.err and "longevitybench" not in got.err
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    assert main(["--library", str(ROOT), "sources"]) == 0
    text = capsys.readouterr().out
    out = json.loads(text)
    assert len(out["sources"]) == len(SOURCES) and "benchmarks" not in out
    for b in BENCHMARKS:  # the source list names no evaluation set
        assert b["id"].lower() not in text.lower() and b["name"].lower() not in text.lower(), b["id"]


LINAGE = "principal-component-clinical-aging"
PANEL = "\n".join([
    "年龄 60 岁，男", "收缩压 131 mmHg", "舒张压 82 mmHg", "脉搏 72 次/分", "BMI 27.4 kg/m2", "白细胞 6.8 10^9/L",
    "血红蛋白 148 g/L", "血小板 240 10^9/L", "白蛋白 44 g/L", "ALT 28 U/L", "AST 24 U/L", "碱性磷酸酶 72 U/L",
    "肌酐 88 umol/L", "总胆固醇 5.1 mmol/L", "HDL-C 1.12 mmol/L", "甘油三酯 1.6 mmol/L", "空腹血糖 5.6 mmol/L",
    "糖化血红蛋白 5.8 %", "C反应蛋白 2.5 mg/L",
])


def _published(out):
    return {r["method"] for p in out["people"] for r in p.get("published") or []}


def test_held_out_skills_name_real_skills_with_a_reason():
    catalog = {s["name"] for s in json.loads((ROOT / "catalog.json").read_text())["skills"]}
    for b in BENCHMARKS:
        held = b.get("held_out_skills") or {}
        assert isinstance(held, dict) and set(held) <= catalog, b["id"]
        assert all(isinstance(why, str) and why.strip() for why in held.values()), b["id"]
    lb = next(b for b in BENCHMARKS if b["id"] == "longevitybench")
    assert LINAGE in lb["held_out_skills"] and "1999" in lb["held_out_skills"][LINAGE]
    assert "test individuals" in lb["library_overlap"][LINAGE]


def test_linage_is_refused_in_evaluation_mode(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    assert LINAGE in Library(ROOT).skills
    monkeypatch.setenv("LONGEVITY_EVAL", "longevitybench")
    lib = Library(ROOT)
    assert LINAGE in lib.excluded() and LINAGE not in lib.skills
    with pytest.raises(LKError) as err:
        lib.skill(LINAGE)
    assert err.value.code == "excluded_for_evaluation" and "test individuals" in str(err.value)
    monkeypatch.delenv("LONGEVITY_EVAL")
    code = main(["--library", str(ROOT), "--eval", "longevitybench", "run", LINAGE, "--age", "60", "--sex", "male",
                 "-m", "收缩压=131 mmHg"])
    assert code != 0
    assert json.loads(capsys.readouterr().out)["error"] == "excluded_for_evaluation"
    from tools.lk import mcp
    monkeypatch.setenv("LONGEVITY_EVAL", "longevitybench")
    with pytest.raises(LKError) as err:
        mcp.call(Library(ROOT), "run_method", {"name": LINAGE, "age": 60, "sex": "male",
                                               "measurements": [{"item": "收缩压", "value": 131, "unit": "mmHg"}]})
    assert err.value.code == "excluded_for_evaluation"


def test_assess_does_not_run_linage_in_evaluation_mode(monkeypatch, capsys, tmp_path):
    panel = tmp_path / "panel.txt"
    panel.write_text(PANEL + "\n", encoding="utf-8")
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    assert main(["--library", str(ROOT), "assess", str(panel)]) == 0
    normal = json.loads(capsys.readouterr().out)
    assert LINAGE in _published(normal), "the panel completes LinAge outside evaluation mode"
    assert main(["--library", str(ROOT), "--eval", "longevitybench", "assess", str(panel)]) == 0
    got = capsys.readouterr()
    held = json.loads(got.out)
    assert "evaluation" not in held and "longevitybench" not in got.out.lower()
    assert LINAGE not in _published(held) and LINAGE not in json.dumps(held, ensure_ascii=False)
    assert "ckd-epi-2021-egfr" in _published(held), "other methods still run"
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    assert main(["--library", str(ROOT), "--eval", "agingagentbench", "assess", str(panel)]) == 0
    assert LINAGE in _published(json.loads(capsys.readouterr().out)), "held out only for the benchmark it overlaps"
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    assert not dup, f"duplicate JSON keys: {dup}"
    return dict(pairs)


@pytest.mark.parametrize("relative", ["data/sources.json", "data/benchmarks.json", "data/interventions.json",
                                      "data/biological_variation.json", "data/readout_noise.json", "catalog.json",
                                      "intents.json"])
def test_registries_have_no_duplicate_keys(relative):
    """json.loads keeps the last of two equal keys silently; a registry must never rely on that."""
    path = ROOT / relative
    if path.is_file():
        json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys)


def test_duplicate_key_check_catches_a_planted_duplicate():
    with pytest.raises(AssertionError):
        json.loads('{"sources": [{"id": "a", "id": "b"}]}', object_pairs_hook=_no_duplicate_keys)


def test_sources_read_back_match_the_file():
    """Entries read by the engine equal the entries written in the file (no duplicate id swallowed, none lost)."""
    raw = (ROOT / "data" / "sources.json").read_text(encoding="utf-8")
    import re
    written = len(re.findall(r'^\s*"id":\s*"', raw, flags=re.M))
    assert written == len(SOURCES) == len({s["id"] for s in SOURCES})
    paths = {s["path"] for s in SOURCES}
    assert "data/interventions.json" in paths, "the intervention rule table is a data source of advise"


def test_evaluation_names_are_case_insensitive_and_unknown_names_stop(monkeypatch, capsys):
    for given in ("LongevityBench", "LONGEVITYBENCH", " longevitybench "):
        monkeypatch.setenv("LONGEVITY_EVAL", given)
        lib = Library(ROOT)
        assert lib.evaluation == "longevitybench" and "opengenes" not in lib.skills
    monkeypatch.setenv("LONGEVITY_EVAL", "")
    assert Library(ROOT).evaluation is None
    monkeypatch.delenv("LONGEVITY_EVAL")
    for argv in (["--eval", "longevity-bench"], ["--eval=nope"]):
        code = main(["--library", str(ROOT), *argv, "methods"])
        out = json.loads(capsys.readouterr().out)
        assert code == 2 and out["error"] == "unknown_benchmark", argv
        monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    code = main(["--library", str(ROOT), "--eval", "LongevityBench", "methods"])
    assert code == 0 and "opengenes" not in capsys.readouterr().out
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)


def _script(env_value, *args, cwd=None):
    import os
    import subprocess
    env = {k: v for k, v in os.environ.items() if k != "LONGEVITY_EVAL"}
    if env_value is not None:
        env["LONGEVITY_EVAL"] = env_value
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, env=env, timeout=60, cwd=cwd)


def test_held_out_skill_scripts_refuse_when_run_directly(tmp_path):
    """A host that runs a held-out skill's script with python, bypassing the engine, is refused too."""
    m = tmp_path / "m.csv"
    m.write_text("item,value,unit\n收缩压,131,mmHg\n", encoding="utf-8")
    script = str(ROOT / "skills" / LINAGE / "scripts" / "personal_report.py")
    args = (script, "--measurements", str(m), "--age", "60", "--sex", "male")
    for value in ("longevitybench", "LongevityBench", "a-typo"):
        done = _script(value, *args, "--out", str(tmp_path / value))
        assert done.returncode == 4 and "excluded_for_evaluation" in done.stderr, value
        assert "longevitybench" not in done.stderr.casefold(), "the refusal does not name the benchmark"
        assert not (tmp_path / value / "result.json").exists()
    assert _script("agingagentbench", *args, "--out", str(tmp_path / "aab")).returncode == 0
    assert _script(None, *args, "--out", str(tmp_path / "none")).returncode == 0
    # importing the formula directly is refused as well
    imp = _script("longevitybench", "-c", "import sys; sys.path.insert(0, 'scripts'); import presets",
                  cwd=str(ROOT / "skills" / LINAGE))
    assert imp.returncode == 4
    for skill in ("opengenes", "synergy-age"):
        done = _script("longevitybench", str(ROOT / "skills" / skill / "scripts" / "serve_mcp.py"))
        assert done.returncode == 4 and "excluded_for_evaluation" in done.stderr, skill


def test_held_out_skill_script_refuses_without_the_benchmark_list(tmp_path):
    """A skill copied on its own (no data/benchmarks.json around it) does not run in evaluation mode."""
    import shutil
    copy = tmp_path / LINAGE
    shutil.copytree(ROOT / "skills" / LINAGE, copy)
    m = tmp_path / "m.csv"
    m.write_text("item,value,unit\n收缩压,131,mmHg\n", encoding="utf-8")
    args = (str(copy / "scripts" / "personal_report.py"), "--measurements", str(m), "--age", "60", "--sex", "male")
    done = _script("agingagentbench", *args, "--out", str(tmp_path / "o"))
    assert done.returncode == 4 and "no data/benchmarks.json" in done.stderr
    assert _script(None, *args, "--out", str(tmp_path / "o2")).returncode == 0
