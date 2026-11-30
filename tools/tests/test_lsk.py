"""Tests for the repository tooling (tools/lsk) and the shared skillkit."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lsk import crossref, jsonschema_lite, readme, registry, units  # noqa: E402
from tools.lsk.common import load_skillkit  # noqa: E402
from tools.lsk.doi import normalize_doi  # noqa: E402

kit = load_skillkit()


@pytest.mark.parametrize("raw, expected", [
    (" DOI: 10.1038/S41467-026-68399-Z。", "10.1038/s41467-026-68399-z"),
    ("https://doi.org/10.1016/j.immuni.2026.02.007。全文已读。代码仓库是", "10.1016/j.immuni.2026.02.007"),
    ("https://doi.org/10.1016/S0140-6736(20)30183-5).", "10.1016/s0140-6736(20)30183-5"),
    ("doi:10.1093/brain/awag311", "10.1093/brain/awag311"),
    ("not a doi", ""),
    (None, ""),
])
def test_normalize_doi(raw, expected):
    assert normalize_doi(raw) == expected


def test_unit_cases_shared_with_the_plugin():
    cases = json.loads((ROOT / "schema" / "unit_cases.json").read_text(encoding="utf-8"))["cases"]
    for raw, expected in cases:
        assert kit.normalize_unit(raw) == expected, raw


def test_expected_factors():
    table = units.load_table()
    assert units.expected_factor("mg/L", "mg/dL", None, table) == pytest.approx(0.1)
    assert units.expected_factor("g/dL", "g/L", None, table) == pytest.approx(10)
    assert units.expected_factor("10^9/L", "10^3/uL", None, table) == pytest.approx(1)
    assert units.expected_factor("mg/dL", "mmol/L", 180.16, table) == pytest.approx(0.0555, rel=0.01)
    assert units.expected_factor("mg/dL", "umol/L", 113.12, table) == pytest.approx(88.4, rel=0.01)
    assert units.expected_factor("mg/dL", "mmol/L", None, table) is None


def test_wrong_accept_factor_is_reported():
    table = units.load_table()
    good = {"key": "crp", "unit": "mg/dL", "accept": {"mg/L": 0.1}}
    bad = {"key": "crp", "unit": "mg/dL", "accept": {"mg/L": 10}}
    assert units.check_input_units(good, table) == []
    assert "mg/L" in units.check_input_units(bad, table)[0]


MANIFEST = {
    "name": "demo",
    "inputs": [
        {"key": "crp_mg_dl", "label_zh": "C反应蛋白", "aliases": ["crp", "超敏c反应蛋白"], "unit": "mg/dL",
         "accept": {"mg/L": 0.1}, "range": [0.001, 50], "unit_required": True, "required": True, "from": "measurements"},
        {"key": "albumin_gL", "label_zh": "白蛋白", "aliases": ["ALB"], "unit": "g/L", "accept": {"g/dL": 10},
         "range": [15, 65], "required": True, "from": "measurements"},
        {"key": "age", "label_zh": "实足年龄", "unit": "a", "range": [18, 110], "required": True, "from": "profile", "flag": "--age"},
    ],
    "outputs": [{"key": "score", "label_zh": "分数"}],
}


def _rows(*rows):
    return [dict(zip(("marker", "value", "unit"), row)) for row in rows]


def test_key_names_carry_their_unit():
    got = kit.collect_measurements(_rows(("crp_mg_dl", "0.2", ""), ("albumin_gL", "44", "")), MANIFEST)
    assert got.ok and got.values == {"crp_mg_dl": 0.2, "albumin_gL": 44.0}


def test_alias_needs_unit_only_when_required():
    got = kit.collect_measurements(_rows(("超敏C反应蛋白", "1.0", ""), ("白蛋白(ALB)", "44", "")), MANIFEST)
    assert [p.kind for p in got.problems] == ["unit_missing"]
    assert got.values == {"albumin_gL": 44.0}


def test_declared_units_convert_and_unknown_units_do_not():
    got = kit.collect_measurements(_rows(("CRP", "1.0", "mg/L"), ("白蛋白", "4.4", "g/dL")), MANIFEST)
    assert got.ok
    assert got.values["crp_mg_dl"] == pytest.approx(0.1)
    assert got.values["albumin_gL"] == pytest.approx(44)
    bad = kit.collect_measurements(_rows(("CRP", "1.0", "nmol/L"), ("白蛋白", "44", "g/L")), MANIFEST)
    assert [p.kind for p in bad.problems] == ["unit"]


def test_range_problem_suggests_the_likely_unit():
    got = kit.collect_measurements(_rows(("CRP", "0.1", "mg/dL"), ("白蛋白", "4.5", "")), MANIFEST)
    assert [p.kind for p in got.problems] == ["range"]
    assert "g/dL" in got.problems[0].message_zh


def test_missing_duplicate_and_unparsable_rows():
    got = kit.collect_measurements(_rows(("CRP", "<0.5", "mg/L"), ("白蛋白", "44", ""), ("ALB", "40", "")), MANIFEST)
    kinds = sorted(p.kind for p in got.problems)
    assert kinds == ["duplicate", "parse"]
    empty = kit.collect_measurements([], MANIFEST)
    assert sorted(p.key for p in empty.problems) == ["albumin_gL", "crp_mg_dl"]


def test_scalar_range_and_result_json(tmp_path):
    assert kit.check_scalar(MANIFEST, "age", 40) == []
    assert kit.check_scalar(MANIFEST, "age", 400)[0].kind == "range"
    path = kit.write_result(tmp_path, MANIFEST, {"score": 1.5})
    assert json.loads(path.read_text(encoding="utf-8"))["outputs"]["score"]["value"] == 1.5
    with pytest.raises(KeyError):
        kit.write_result(tmp_path, MANIFEST, {"not_declared": 1})


def test_jsonschema_lite_subset():
    schema = {"type": "object", "required": ["a"], "additionalProperties": False,
              "properties": {"a": {"type": "integer", "minimum": 1}, "b": {"enum": ["x"]}}}
    assert jsonschema_lite.validate({"a": 2}, schema) == []
    errors = jsonschema_lite.validate({"a": True, "c": 1}, schema)
    assert any("expected integer" in e for e in errors) and any("unknown field c" in e for e in errors)


def test_registry_upsert_is_idempotent_on_normalized_doi():
    rows = []
    row, created = registry.upsert(rows, {"doi": "https://doi.org/10.1038/S41586-1。", "tier": "C", "outcome": "indexed"})
    assert created and row["doi"] == "10.1038/s41586-1"
    again, created = registry.upsert(rows, {"doi": "10.1038/s41586-1", "tier": "A", "outcome": "skill", "skill": "x"})
    assert not created and len(rows) == 1 and again["tier"] == "A" and again["first_seen"] == row["first_seen"]


def _dates(year, month=1):
    return {"date-parts": [[year, month]]}


def test_crossref_year_is_the_issue_year():
    online_first = {"published-online": _dates(2023, 12), "journal-issue": {"issue": "1", "published-print": _dates(2024)}}
    assert crossref.summarize(online_first)["year"] == 2024
    print_dated = {"published-online": _dates(2021, 12), "published-print": _dates(2022)}
    assert crossref.summarize(print_dated)["year"] == 2022
    not_in_an_issue = {"published-online": _dates(2026, 8)}
    assert crossref.summarize(not_in_an_issue)["year"] == 2026


def test_crossref_author_text():
    two = {"author": [{"family": "Zhang"}, {"family": "Gems"}]}
    assert crossref.summarize(two)["authors"] == "Zhang 与 Gems"
    assert crossref.author_text(["Seegren"]) == "Seegren"
    assert crossref.author_text(["Ripa", "Andenoro", "Valenzano"]) == "Ripa 等"
    assert crossref.author_text([]) == ""


def test_readme_roundtrip():
    text = "# T\n\n## 工具与证据库\n\n- `skills/tool-a/` — 工具。\n\n## 甲基化\n\n- `skills/skill-a/` — 甲基化年龄。\n\n## 衰弱与死亡风险\n\n- `skills/skill-a/` — 见「甲基化」。同一技能也收在那里。\n"
    parsed = readme.parse_readme(text)
    assert parsed["skill-a"] == {"domains": ["甲基化", "衰弱与死亡风险"], "blurb": "甲基化年龄。"}
    manifests = {
        "tool-a": {"tier": "tool", "domains": ["工具与证据库"], "blurb_zh": "工具。"},
        "skill-a": {"tier": "A", "domains": ["甲基化", "衰弱与死亡风险"], "blurb_zh": "甲基化年龄。"},
        "skill-c": {"tier": "C", "domains": ["比较生物学"], "blurb_zh": "小鼠。"},
    }
    rendered = readme.render_list(manifests)
    again = readme.parse_readme(rendered)
    assert again["skill-a"]["domains"][:2] == ["甲基化", "衰弱与死亡风险"]
    assert "只收录，不参与个人调度" in rendered and "skills/skill-c/" in rendered
    spliced = readme.splice(text, rendered)
    assert spliced.startswith("# T") and readme.BEGIN in spliced
    assert readme.splice(spliced, rendered) == spliced


def test_tier_line_and_banner_are_idempotent():
    from tools.lsk import frontmatter
    text = "---\nname: x\ndescription: >-\n  Reads one list. Use when asked.\n---\n\n# Title\n\nBody.\n"
    data = {"tier": "C", "species": ["mouse", "c_elegans"]}
    once = frontmatter.render(text, data)
    assert "Tier C index only (mouse, C. elegans study)" in once
    assert frontmatter.BANNER_START in once and "小鼠、线虫" in once
    assert frontmatter.render(once, data) == once
    promoted = frontmatter.render(once, {"tier": "A", "species": ["human"], "validation": {"status": "reproduced"}})
    assert "Tier C" not in promoted and frontmatter.BANNER_START not in promoted
    assert promoted.count("Reads one list.") == 1


def test_validation_needs_printed_numbers_in_quote_and_test(tmp_path):
    from tools.lsk import manifest
    skill = tmp_path / "demo"
    (skill / "tests").mkdir(parents=True)
    (skill / "tests" / "test_manifest.py").write_text("def test_paper_example():\n    assert round(1.0, 1) == 4.7\n", encoding="utf-8")
    base = {"tier": "A", "inputs_status": "verified", "inputs": [{"key": "x"}]}
    good = dict(base, validation={"status": "reproduced", "examples": [
        {"locator": "Table 2", "quote": "risk 4.7%", "values": [4.7], "test": "tests/test_manifest.py::test_paper_example"}]})
    assert manifest._check_validation(skill, good) == []
    wrong = dict(base, validation={"status": "reproduced", "examples": [
        {"locator": "Table 2", "quote": "risk 4.9%", "values": [5.1], "test": "tests/test_manifest.py::test_other"}]})
    problems = " ".join(manifest._check_validation(skill, wrong))
    assert "quote does not contain 5.1" in problems and "no test test_other" in problems and "does not assert 5.1" in problems
    assert manifest._check_validation(skill, dict(base, validation={"status": "draft"}))
    assert manifest._check_validation(skill, {"tier": "A"})


def test_effect_quote_must_name_marker_and_show_sign():
    from tools.lsk import datasets
    assert datasets.sign_shown("HbA1c fell by 0.3%", -0.3)
    assert datasets.sign_shown("MD = −0.44 [−0.59, −0.29]", -0.44)
    assert not datasets.sign_shown("MD 0.44 (0.29 to 0.59)", -0.44)
    assert datasets.sign_shown("HbA1c (-0.30% points; -0.63, 0.02)", -0.3)
    names = datasets.marker_names({"marker": "HbA1c"}, {"aliases": ["A1c"]})
    assert any(datasets.fold(item) in datasets.fold("glycated A1c was lower") for item in names)


def test_abstract_rows_are_marked(monkeypatch):
    from tools.lsk import evidence
    manifests = {"longevity-evidence": {"paper": {}, "species": ["human"]}}
    row = {"id": "longevity-evidence:10.1000-x-apoe", "entity": "APOE", "entity_type": "gene", "claim_zh": "论文报告 APOE 与寿命相关。",
           "direction": "associated", "species": ["human"], "evidence": "cohort",
           "source": {"skill": "longevity-evidence", "doi": "10.1000/x", "title": "T", "locator": "摘要", "access": "fulltext"}}
    monkeypatch.setattr(evidence, "load", lambda: [row])
    errors = evidence.check(manifests)
    assert any("abstract" in error for error in errors), errors
    row["source"].update(locator="Table 2", access="abstract")
    assert any("摘要" in error for error in evidence.check(manifests))
    row["source"].update(locator="摘要", access="abstract")
    row.update(topic=["genetics"], evidence_level="cohort")
    assert evidence.check(manifests) == []
    row["source"].update(locator="Table 2", access="fulltext")
    assert evidence.check(manifests) == []


def _biovar_row(**extra):
    row = {"key": "demo", "label_zh": "示例", "loinc": [], "unit": "U/L", "cvi_pct": 9.3, "cvi_ci_pct": [8.7, 10.0], "better": "lower",
           "log_normal": False, "verified": True,
           "cvi_source": {"title": "Demo", "url": "https://doi.org/10.1000/x", "doi": "10.1000/x", "quote": "1 | ALT, U/L | 9.3 (8.7–10.0)"}}
    row.update(extra)
    return row


def _effect_row(**extra):
    row = {"id": "x-sbp", "intervention": "Salt reduction", "intervention_zh": "减盐", "category": "diet", "marker": "Systolic blood pressure",
           "marker_zh": "收缩压", "effect": {"kind": "mean_difference", "value": -4.18, "unit": "mmHg", "ci": [-5.18, -3.18]},
           "population": "成人", "design": "meta-analysis", "doi": "10.1136/bmj.f1325",
           "quote": "systolic blood pressure fell by -4.18 mm Hg (95% CI -5.18 to -3.18)", "verified": True, "verified_by": "quote_match"}
    row.update(extra)
    return row


def test_biovar_long_term_cvi_needs_its_own_quoted_source(tmp_path, monkeypatch):
    from tools.lsk import datasets
    path = tmp_path / "biological_variation.json"
    monkeypatch.setattr(datasets, "BIOVAR", path)

    def check(row):
        path.write_text(json.dumps({"schema": "longevity-biovar/1", "z": 1.96, "z_trend": 2.576, "default_cva_rule_zh": "CVA = 0.5 × CVI", "markers": [row]}), encoding="utf-8")
        return datasets.check_biovar()

    assert check(_biovar_row()) == []
    assert any("no long_term_source" in error for error in check(_biovar_row(long_term_cvi_pct=14.2)))
    source = {"title": "Long", "url": "https://doi.org/10.1000/y", "doi": "10.1000/y", "quote": "over 3 years the within-person CV was 14.0%"}
    assert any("does not contain 14.2" in error for error in check(_biovar_row(long_term_cvi_pct=14.2, long_term_source=source)))
    source["quote"] = "over 3 years the within-person CV was 14.2%"
    assert check(_biovar_row(long_term_cvi_pct=14.2, long_term_source=source)) == []
    assert any("no long_term_cvi_pct" in error for error in check(_biovar_row(long_term_source=source)))


def test_readout_noise_number_must_be_in_quote(tmp_path, monkeypatch):
    from tools.lsk import datasets
    path = tmp_path / "readout_noise.json"
    monkeypatch.setattr(datasets, "READOUT_NOISE", path)
    row = {"key": "horvath", "match": ["epiage.horvath", "Horvath"], "unit": "岁", "noise_kind": "technical_replicate", "sd_abs": 1.8,
           "tissue": "whole_blood", "platform": ["450k"], "verified": True,
           "source": {"title": "Demo", "url": "https://doi.org/10.1000/x", "doi": "10.1000/x", "quote": "replicate SD was 1.8 years", "quote_location": "Results"}}

    def check(*rows):
        path.write_text(json.dumps({"schema": "longevity-readout-noise/1", "z": 1.96, "readouts": list(rows)}), encoding="utf-8")
        return datasets.check_readout_noise()

    assert check(row) == []
    assert any("does not contain 2.5" in error for error in check(dict(row, sd_abs=2.5)))
    assert any("neither sd_abs nor icc" in error for error in check({k: v for k, v in row.items() if k != "sd_abs"}))
    assert any("ellipsis" in error for error in check(dict(row, source=dict(row["source"], quote="replicate ... SD was 1.8 years"))))
    other = dict(row, key="hannum", match=["Horvath"])
    assert any("names both" in error for error in check(row, other))
    assert any("duplicate readout key" in error for error in check(row, dict(row)))
    assert any("noise_kind" in error for error in check(dict(row, noise_kind="guess")))


def _check_effect_rows(monkeypatch, tmp_path, rows):
    from tools.lsk import datasets
    path = tmp_path / "effects.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    monkeypatch.setattr(datasets, "EFFECTS", path)
    return datasets.check_effects()


def test_effect_person_review_names_reviewer_and_date(monkeypatch, tmp_path):
    assert _check_effect_rows(monkeypatch, tmp_path, [_effect_row()]) == []
    errors = " ".join(_check_effect_rows(monkeypatch, tmp_path, [_effect_row(verified_by="person")]))
    assert "verified_by_name" in errors
    good = _effect_row(verified_by="person", verified_by_name="Reviewer A", verified_on="2026-11-02")
    assert _check_effect_rows(monkeypatch, tmp_path, [good]) == []
    errors = " ".join(_check_effect_rows(monkeypatch, tmp_path, [_effect_row(verified_by_name="Reviewer A", verified_on="2026-11-02")]))
    assert "belong to a person review" in errors
    assert _check_effect_rows(monkeypatch, tmp_path, [_effect_row(verified_by="person", verified_by_name="A", verified_on="2 Nov 2026")])


def test_effect_tau_needs_its_own_source(monkeypatch, tmp_path):
    errors = " ".join(_check_effect_rows(monkeypatch, tmp_path, [_effect_row(tau_pct=3.0)]))
    assert "tau_source" in errors
    source = {"doi": "10.1000/x", "quote": "the SD of the individual response was 5 mmHg", "locator": "Table 3"}
    assert _check_effect_rows(monkeypatch, tmp_path, [_effect_row(tau_pct=3.0, tau_source=source)]) == []
    assert _check_effect_rows(monkeypatch, tmp_path, [_effect_row(tau_source=source)])
    assert _check_effect_rows(monkeypatch, tmp_path, [_effect_row(tau_pct=-1, tau_source=source)])
    assert _check_effect_rows(monkeypatch, tmp_path, [_effect_row(tau_pct=3.0, tau_source={"doi": "10.1000/x"})])


def test_effect_review_share_is_printed_not_enforced(monkeypatch, tmp_path):
    from tools.lsk import datasets
    rows = [_effect_row(id=f"r{i}") for i in range(3)] + [_effect_row(id="r3", verified_by="person", verified_by_name="A", verified_on="2026-11-02")]
    assert _check_effect_rows(monkeypatch, tmp_path, rows) == []
    assert datasets.effects_review_share() == "data/effects.jsonl: 1 of 4 rows checked by a person (25%), 3 by quote match only"


def _secondary_skill(tmp_path):
    skill = tmp_path / "demo"
    (skill / "tests").mkdir(parents=True)
    (skill / "tests" / "test_validation.py").write_text(
        "def test_impl_a():\n    assert 50.475252 > 0\n\n\ndef test_impl_b():\n    assert 39.8804215 > 0\n\n\n"
        "def test_summary():\n    assert 0.94 > 0\n", encoding="utf-8")
    return skill


def _comparison(kind, source, values, test, quote=None):
    item = {"kind": kind, "source": source, "locator": "f()", "values": values, "test": f"tests/test_validation.py::{test}"}
    if quote:
        item["quote"] = quote
    return item


def test_reproduced_secondary_needs_two_implementations_or_a_printed_summary(tmp_path):
    from tools.lsk import manifest
    skill = _secondary_skill(tmp_path)
    base = {"tier": "A", "inputs_status": "verified", "inputs": [{"key": "x"}]}
    impl_a = _comparison("implementation", "pyaging 0.5.7", [50.475252], "test_impl_a")
    impl_b = _comparison("implementation", "BioAge commit b1f9fc0", [39.8804215], "test_impl_b")
    two = dict(base, validation={"status": "reproduced_secondary", "comparisons": [impl_a, impl_b]})
    assert manifest._check_validation(skill, two) == []
    one = dict(base, validation={"status": "reproduced_secondary", "comparisons": [impl_a]})
    assert "at least two independent implementations" in " ".join(manifest._check_validation(skill, one))
    same_source = dict(base, validation={"status": "reproduced_secondary", "comparisons": [impl_a, dict(impl_b, source="pyaging 0.5.6")]})
    assert "at least two independent implementations" in " ".join(manifest._check_validation(skill, same_source))
    summary = _comparison("population_summary", "Levine 2018 (doi:10.18632/aging.101414), NHANES IV", [0.94], "test_summary",
                          quote="phenotypic age is correlated with chronological age at r=0.94")
    assert manifest._check_validation(skill, dict(base, validation={"status": "reproduced_secondary", "comparisons": [summary]})) == []
    no_quote = dict(summary)
    no_quote.pop("quote")
    assert "needs the printed quote" in " ".join(manifest._check_validation(
        skill, dict(base, validation={"status": "reproduced_secondary", "comparisons": [no_quote]})))
    unversioned = dict(impl_b, source="BioAge")
    problems = " ".join(manifest._check_validation(skill, dict(base, validation={"status": "reproduced_secondary", "comparisons": [impl_a, unversioned]})))
    assert "names its version or commit" in problems
    wrong_value = dict(impl_b, values=[39.9])
    assert "does not assert 39.9" in " ".join(manifest._check_validation(
        skill, dict(base, validation={"status": "reproduced_secondary", "comparisons": [impl_a, wrong_value]})))
    undeclared = {"tier": "A", "validation": {"status": "reproduced_secondary", "comparisons": [impl_a, impl_b]}}
    assert "declares its inputs" in " ".join(manifest._check_validation(skill, undeclared))
    assert "comparisons belong to reproduced_secondary" in " ".join(manifest._check_validation(
        skill, dict(base, validation={"status": "reproduced", "examples": [], "comparisons": [impl_a]})))


def test_tier_a_status_is_one_of_three_and_draft_needs_gap(tmp_path):
    from tools.lsk import manifest
    skill = _secondary_skill(tmp_path)
    assert manifest.VALIDATION_STATUSES == ("reproduced", "reproduced_secondary", "draft")
    assert "is not one of" in " ".join(manifest._check_validation(skill, {"tier": "A", "validation": {"status": "verified"}}))
    assert "needs gap_zh" in " ".join(manifest._check_validation(skill, {"tier": "A", "validation": {"status": "draft"}}))
    schema = json.loads((ROOT / "schema" / "skill.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["validation"]["properties"]["status"]["enum"] == list(manifest.VALIDATION_STATUSES)


def test_reproduced_secondary_wording_never_claims_the_paper_was_reproduced():
    from tools.lsk import catalog, frontmatter, manifest
    data = {"tier": "A", "species": ["human"], "validation": {"status": "reproduced_secondary", "comparisons": [{"kind": "implementation"}]}}
    line = frontmatter.tag(data)
    assert "checked against independent implementations" in line
    assert "reproduces" not in line and "no printed result was reproduced" in line
    summary = frontmatter.tag({**data, "validation": {"status": "reproduced_secondary", "comparisons": [{"kind": "population_summary"}]}})
    assert "population summary the paper prints" in summary and "independent implementations" not in summary
    text = "---\nname: x\ndescription: >-\n  Computes one value. Use when asked.\n---\n\n# Title\n"
    once = frontmatter.render(text, data)
    assert frontmatter.render(once, data) == once
    assert frontmatter.render(once, {"tier": "A", "species": ["human"], "validation": {"status": "draft"}}).count("Computes one value.") == 1
    assert manifest.VALIDATION_LABEL_ZH["reproduced_secondary"] == "已与独立实现核对"
    built = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    for entry in built["skills"]:
        if entry["tier"] == "A":
            assert entry["validation_label_zh"] == manifest.VALIDATION_LABEL_ZH[entry["validation_status"]]
    assert catalog.VALIDATION_LABEL_ZH is manifest.VALIDATION_LABEL_ZH


def test_promoted_skills_are_reproduced_secondary():
    built = {entry["name"]: entry for entry in json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))["skills"]}
    for name in ("accelerated-biological-aging-risk", "blood-epigenetic-intrinsic-capacity", "genome-wide-proteomics-frailty"):
        assert built[name]["validation_status"] == "reproduced_secondary", name
        assert built[name]["validation_label_zh"] == "已与独立实现核对"


def _dispatch_repos(tmp_path, coach_text, methods_text):
    coach = tmp_path / "coach"
    doc = coach / "skills" / "longevity-coach" / "hosts" / "standalone.md"
    doc.parent.mkdir(parents=True)
    doc.write_text(coach_text, encoding="utf-8")
    analyst = tmp_path / "analyst"
    methods = analyst / "skills" / "longevity-analyst" / "scripts" / "lalib" / "methods.py"
    methods.parent.mkdir(parents=True)
    methods.write_text(methods_text, encoding="utf-8")
    return coach, analyst


def test_dispatch_check_names_the_skill(tmp_path, monkeypatch):
    from tools.lsk import dispatch
    manifests = {
        "ckd-epi-2021-egfr": {"tier": "A", "validation": {"status": "reproduced"}},
        "steeramed-core": {"tier": "A", "validation": {"status": "draft"}},
        "cpic-pharmacogenomics": {"tier": "B"},
    }
    coach, analyst = _dispatch_repos(
        tmp_path,
        "# 方法\n\n常用方法举例：肾功能（`ckd-epi-2021-egfr`）、孤独感（`uls8-loneliness-scale`）。\n\n"
        "也可以用 `steeramed-core` 看用药。\n\n甲基化（`steeramed-core`，仍在验证）。\n",
        'AUTO_TIERS = {"A", "tool"}\nGENOTYPE_ADAPTER_SKILLS = frozenset({"cpic-pharmacogenomics", "nutrigenetic-variant-panel"})\n',
    )
    monkeypatch.setenv("LONGEVITY_COACH_DIR", str(coach))
    monkeypatch.setenv("LONGEVITY_ANALYST_DIR", str(analyst))
    errors, skipped = dispatch.check(manifests)
    assert skipped == []
    text = "\n".join(errors)
    assert "'uls8-loneliness-scale', which is not in catalog.json" in text
    assert "GENOTYPE_ADAPTER_SKILLS names 'nutrigenetic-variant-panel'" in text
    assert "standalone.md:5: steeramed-core is a tier A draft" in text
    assert "standalone.md:7" not in text and "ckd-epi" not in text and "'cpic-pharmacogenomics'" not in text
    assert len(errors) == 3


def test_dispatch_check_is_skipped_without_the_repositories(tmp_path, monkeypatch):
    from tools.lsk import dispatch
    monkeypatch.setenv("LONGEVITY_COACH_DIR", str(tmp_path / "none"))
    monkeypatch.setenv("LONGEVITY_ANALYST_DIR", str(tmp_path / "none"))
    errors, skipped = dispatch.check({})
    assert errors == [] and len(skipped) == 2
    assert dispatch.whitelists("X_SKILLS = ['a', 'b']\nY = {'c'}\nZ_SKILLS: tuple = ('d',)\n") == {"X_SKILLS": ["a", "b"], "Z_SKILLS": ["d"]}


def test_raised_decimal_points_count_as_decimal_points():
    from tools.lsk import datasets
    quote = "Bodyweight \u22121\u22c53 (4\u22c59) 0\u22c51 (\u22120\u22c56 to 0\u22c57)"
    assert datasets.numbers_missing(quote, [0.1, -0.6, 0.7]) == []
    assert datasets.numbers_missing("HR 0\u00b782 (0\u00b771\u20130\u00b794)", [0.82, 0.71, 0.94]) == []
    assert datasets.numbers_missing("3 \u00b7 5 items", [3.5]) == [3.5]
    assert datasets.sign_shown("MD \u22120\u22c544 (\u22120\u22c559 to \u22120\u22c529)", -0.44)


def test_coverage_labels_and_reference(tmp_path, monkeypatch):
    from tools.lsk import coverage

    topics = set(coverage.topic_ids())
    assert {"physical_activity", "cardiovascular", "aging_biology"} <= topics
    assert "rct" in coverage.human_levels() and "animal" not in coverage.human_levels()
    rows = [{"topic": ["cardiovascular"], "evidence_level": "rct"}, {"topic": ["nope"]}, {"evidence_level": "anecdote"}, {}]
    errors = coverage.check_labels(rows, "claims", with_level=True)
    assert len(errors) == 2 and "nope" in errors[0] and "anecdote" in errors[1]

    claims = tmp_path / "claims.jsonl"
    claims.write_text("\n".join(json.dumps(row) for row in [
        {"id": "x:1", "entity": "SBP", "claim_zh": "降压降低卒中", "direction": "protective", "species": ["human"],
         "evidence": "rct", "evidence_level": "rct", "topic": ["cardiovascular"], "source": {"skill": "x", "doi": "10.1000/a"}},
        {"id": "x:2", "entity": "tau", "claim_zh": "背景", "direction": "named", "species": ["human"],
         "evidence": "review", "evidence_level": "narrative", "topic": ["brain_cognition"], "source": {"skill": "x", "doi": "10.1000/a"}},
        {"id": "x:3", "entity": "mTOR", "claim_zh": "小鼠寿命", "direction": "extends_lifespan", "species": ["mouse"],
         "evidence": "animal", "evidence_level": "animal", "topic": ["aging_biology"], "source": {"skill": "x", "doi": "10.1000/b"}},
        {"id": "x:4", "entity": "y", "claim_zh": "未标注", "direction": "up", "species": ["human"], "evidence": "cohort", "source": {"skill": "x"}},
    ]) + "\n", encoding="utf-8")
    reference = tmp_path / "reference.jsonl"
    reference.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in [
        {"id": "cv-pop-sprint", "topic": "cardiovascular", "layer": "population", "item": "SPRINT", "item_zh": "SPRINT 试验",
         "why_zh": "强化降压的标志性试验", "doi": ["10.1000/A"], "priority": "P0", "status": "draft"},
        {"id": "cv-method-prevent", "topic": "cardiovascular", "layer": "method", "item": "PREVENT", "item_zh": "PREVENT 方程",
         "why_zh": "美国心脏协会推荐", "doi": ["10.1000/c"], "priority": "P0", "status": "draft"},
        {"id": "ab-mech-x", "topic": "aging_biology", "layer": "mechanism", "item": "Tool X", "item_zh": "某数据库",
         "why_zh": "常用资源", "skill": ["tool-x"], "priority": "P1", "status": "draft"},
    ]) + "\n", encoding="utf-8")
    monkeypatch.setattr(coverage, "EVIDENCE", claims)
    monkeypatch.setattr(coverage, "REFERENCE", reference)
    monkeypatch.setattr(coverage, "EFFECTS", tmp_path / "none.jsonl")
    monkeypatch.setattr(coverage, "REGISTRY", tmp_path / "none.jsonl")
    manifests = {"tool-x": {"tier": "tool", "topic": ["aging_biology"], "species": ["human"]},
                 "score-y": {"tier": "A", "topic": ["cardiovascular"], "species": ["human"], "paper": {"doi": "10.1000/d"}}}
    assert coverage.check_reference() == []
    data = coverage.build(manifests)
    cells = {row["topic"]: row for row in data["topics"]}
    cv = cells["cardiovascular"]["cells"]
    assert cv["population"]["rows"] == 1 and cv["population"]["covered"] == 1
    assert cv["method"]["skills"] == ["score-y"] and cv["method"]["covered"] == 0
    assert [item["id"] for item in cv["method"]["missing"]] == ["cv-method-prevent"]
    assert cells["aging_biology"]["cells"]["mechanism"]["rows"] == 1
    assert cells["aging_biology"]["cells"]["mechanism"]["covered"] == 1
    assert cells["brain_cognition"]["background_rows"] == 0  # a bare mention is not counted
    assert data["unlabelled"]["claims"] == 1
    assert coverage.missing_dois(manifests) == ["10.1000/c"]
    assert "PREVENT 方程" in coverage.render_md(data)
