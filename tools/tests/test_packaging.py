"""No distribution carries tests/reference_repro/ (a paper's printed example whose subjects are benchmark test
individuals): not the wheel, not the sdist, not either plugin of the marketplace."""

import importlib.util
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPRO = "tests/reference_repro"


def _toml():
    try:
        import tomllib  # Python 3.11+
    except ImportError:  # pragma: no cover - Python 3.9/3.10
        pytest.skip("tomllib needs Python 3.11")
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_reference_repro_exists_in_the_repository():
    assert (ROOT / REPRO / "linage_paper_rows.py").is_file()
    assert (ROOT / REPRO / "linage_paper_examples.json").is_file()


def test_pyproject_keeps_reference_repro_out():
    build = _toml()["tool"]["hatch"]["build"]["targets"]
    assert REPRO in build["sdist"]["exclude"]
    wheel = build["wheel"]
    assert all(not p.startswith("tests") for p in wheel["only-include"])
    assert all(not str(src).startswith("tests") for src in wheel["force-include"])


def test_no_plugin_source_holds_reference_repro():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    sources = []
    for plugin in market["plugins"]:
        source = plugin["source"]
        assert isinstance(source, str) and source.startswith("./"), plugin["name"]
        base = (ROOT / source).resolve()
        assert base != ROOT.resolve(), f"{plugin['name']}: a plugin whose source is the whole repository ships tests/"
        assert not (ROOT / REPRO).resolve().is_relative_to(base), plugin["name"]
        assert not list(base.rglob("reference_repro")), plugin["name"]
        sources.append(source)
    assert set(sources) == {"./skills", "./agent"}
    whole = next(p for p in market["plugins"] if p["name"] == "longevity-skills")
    # no plugin.json under ./skills: the entry is the manifest, and its skills path is the plugin root
    assert whole["strict"] is False and whole["skills"] == "./" and not (ROOT / "skills" / ".claude-plugin").exists()
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        assert (ROOT / "skills" / name).read_bytes() == (ROOT / name).read_bytes(), name


@pytest.mark.skipif(importlib.util.find_spec("build") is None or importlib.util.find_spec("hatchling") is None,
                    reason="needs the build and hatchling packages")
def test_built_wheel_and_sdist_do_not_carry_reference_repro(tmp_path):
    done = subprocess.run([sys.executable, "-m", "build", "--sdist", "--wheel", "--no-isolation", "--outdir", str(tmp_path),
                           str(ROOT)], capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stderr[-2000:]
    wheel = next(tmp_path.glob("*.whl"))
    sdist = next(tmp_path.glob("*.tar.gz"))
    names = zipfile.ZipFile(wheel).namelist()
    assert any(n.endswith("library/data/benchmarks.json") for n in names)
    assert not any("reference_repro" in n or "linage_paper" in n for n in names)
    with tarfile.open(sdist) as tar:
        members = tar.getnames()
    assert any("/tests/deep/" in n for n in members), "the sdist still has the other tests"
    assert not any("reference_repro" in n or "linage_paper" in n for n in members)
