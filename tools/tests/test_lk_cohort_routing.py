"""Two-group clock comparisons without sample lists, the prompt hint for requests the library has a command for, and
retries when a public mirror drops a transfer."""

import io
import json
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from tools.lk import cohort, geo, routing  # noqa: E402
from tools.lk.cli import main  # noqa: E402
from tools.lk.library import LKError  # noqa: E402

SDRF = ("Source Name\tCharacteristics[age]\tCharacteristics[status]\tCharacteristics[site]\n"
        + "".join(f"GSM{100 + i} 1\t{30 + 3 * i}\t{'patient' if i % 2 else 'healthy'}\t{'north' if i < 8 else ' South '}\n"
                  for i in range(12)))


def _values(shift=4.0):
    return {f"GSM{100 + i}": (30 + 3 * i) * 0.9 + (shift if i % 2 else 0.0) + (0.3 if i % 3 else -0.2) for i in range(12)}


# ------------------------------------------------------------------ groups from annotation values

def test_groups_defined_by_annotation_values(tmp_path):
    ann = tmp_path / "ann.sdrf.txt"
    ann.write_text(SDRF)
    from tools.lk.library import open_library
    lib = open_library(str(ROOT))
    out = cohort.contrast_from_payload(lib, {"values": _values(), "annotations_file": str(ann), "measure": "acceleration_residual",
                                             "case_where": {"Status": "PATIENT"}, "control_where": {"status": ["healthy"]}})
    assert out["status"] == "ok" and out["call"] == "higher" and out["n_used"] == {"case": 6, "control": 6}
    assert out["chosen"]["case_group"]["samples"] == 6 and out["chosen"]["age_field"]["field"] == "age"
    # exclusion applies to both groups; values are matched without case and surrounding spaces
    out = cohort.contrast_from_payload(lib, {"values": _values(), "annotations_file": str(ann), "measure": "age",
                                             "case_where": {"status": "patient"}, "control_where": {"status": "healthy"},
                                             "exclude_where": {"site": "south"}})
    assert out["chosen"]["case_group"]["samples"] == 4 and out["chosen"]["control_group"]["samples"] == 4
    # explicit lists win over a definition
    out = cohort.contrast_from_payload(lib, {"values": _values(), "annotations_file": str(ann), "measure": "age",
                                             "case": ["GSM101", "GSM103", "GSM105"], "control": ["GSM100", "GSM102", "GSM104"],
                                             "case_where": {"status": "healthy"}})
    assert "case_group" not in out["chosen"]
    # a definition that matches nothing is an input problem, not a crash or a silent empty test
    out = cohort.contrast_from_payload(lib, {"values": _values(), "annotations_file": str(ann), "measure": "age",
                                             "case_where": {"status": "unknown"}, "control_where": {"status": "healthy"}})
    assert out["status"] == "input_problem" and out["reason"] == "empty_group"
    with pytest.raises(LKError):   # an unknown field names the fields there are
        cohort.contrast_from_payload(lib, {"values": _values(), "annotations_file": str(ann), "case_where": {"diagnosis": "x"},
                                           "control_where": {"status": "healthy"}})
    with pytest.raises(LKError):   # a definition needs the annotations
        cohort.contrast_from_payload(lib, {"values": _values(), "case_where": {"status": "patient"}, "control_where": {"status": "healthy"}})


def test_field_names_written_as_columns_are_understood(tmp_path):
    ann = tmp_path / "ann.sdrf.txt"
    ann.write_text(SDRF)
    from tools.lk.library import open_library
    lib = open_library(str(ROOT))
    base = {"values": _values(), "annotations_file": str(ann), "measure": "age",
            "case_where": {"Characteristics[status]": "patient"}, "control_where": {"status": "healthy"}}
    out = cohort.contrast_from_payload(lib, {**base, "age_field": "Characteristics [Age]"})
    assert out["method"] == "age_adjusted" and out["chosen"]["age_field"]["samples_with_age"] == 12
    samples = geo.parse_sdrf(SDRF)
    assert geo.resolve_field(samples, "!Sample_characteristics_ch1 status") == "status"
    assert geo.resolve_field(samples, "age:") == "age"
    with pytest.raises(LKError):   # a chosen field that is not there is an error, never a silent unadjusted test
        cohort.contrast_from_payload(lib, {**base, "age_field": "age at visit"})
    with pytest.raises(LKError):   # a chosen field without one readable age is an error too
        cohort.contrast_from_payload(lib, {**base, "age_field": "status"})


def test_annotations_list_every_value_of_a_categorical_field(tmp_path, capsys):
    ann = tmp_path / "ann.sdrf.txt"
    ann.write_text(SDRF)
    assert main(["--library", str(ROOT), "annotations", str(ann)]) == 0
    out = json.loads(capsys.readouterr().out)
    fields = {f["field"]: f for f in out["fields"]}
    assert fields["status"]["counts"] == {"healthy": 6, "patient": 6}
    assert "counts" not in fields["age"] or len(fields["age"]["counts"]) == 12
    assert any("case_where" in n for n in out["notes"])
    no_age = tmp_path / "no_age.sdrf.txt"
    no_age.write_text("Source Name\tCharacteristics[status]\nGSM1 1\tpatient\nGSM2 1\thealthy\n")
    assert main(["--library", str(ROOT), "annotations", str(no_age)]) == 0
    assert any("chronological age" in n for n in json.loads(capsys.readouterr().out)["notes"])


def test_contrast_command_and_mcp_take_group_definitions(tmp_path, capsys):
    ann = tmp_path / "ann.sdrf.txt"
    ann.write_text(SDRF)
    vals = tmp_path / "values.csv"
    vals.write_text("gsm_id,clock\n" + "".join(f"{k},{v}\n" for k, v in _values().items()))
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"values_file": str(vals), "value_column": "clock", "annotations_file": str(ann),
                                "measure": "acceleration_residual", "case_where": {"status": "patient"},
                                "control_where": {"status": "healthy"}, "threshold_text": "P < 0.05"}))
    assert main(["--library", str(ROOT), "contrast", "--input", str(spec)]) == 0
    assert json.loads(capsys.readouterr().out)["call"] == "higher"
    from tools.lk import mcp
    tool = next(t for t in mcp.TOOLS if t["name"] == "contrast_groups")
    assert "case_where" in tool["inputSchema"]["properties"] and "required" not in tool["inputSchema"]


# ------------------------------------------------------------------ prompt hint

def test_hint_for_a_study_comparison_of_a_clock():
    text = ("We have Horvath clock outputs for 80 blood samples of a GEO series and the sample sheet. Is epigenetic age "
            "acceleration higher in the smokers than in the never-smokers?")
    hint = routing.prompt_hint(text)
    assert hint and "longevity contrast" in hint and "case_where" in hint and "without network" in hint
    assert routing.prompt_hint("比较 GSE12345 里病例组和对照组的甲基化年龄加速有没有差别").startswith("longevity plugin:")


@pytest.mark.parametrize("text", [
    "My clock stopped at 3 a.m.; how do I reset it?",
    "Compare the two groups of students by exam average using a t test.",
    "What is the half-life of carbon-14?",
    "Write a haiku about autumn.",
    "The study enrolled 300 patients in each arm; what does an intention-to-treat analysis mean?",
    "这家公司的现金流和利润为什么不一致？",
    "I want to eat fast food less often, any tips?",
    "",
])
def test_no_hint_for_other_requests(text):
    assert routing.prompt_hint(text) is None


def test_hint_for_intervention_questions():
    ev = routing.prompt_hint("Is there randomized evidence that metformin slows ageing in people without diabetes?")
    assert ev and "longevity evidence" in ev and "longevity advise" not in ev
    fit = routing.prompt_hint("Would a 5:2 intermittent fast be safe for a 71-year-old woman on warfarin?")
    assert fit and "longevity advise" in fit
    assert "longevity advise" in routing.prompt_hint("我妈 68 岁，有糖尿病，适合吃二甲双胍抗衰老吗？")


def test_hook_names_the_command_when_there_is_nothing_to_compute(monkeypatch, capsys):
    prompt = "Two groups of samples in a cohort: is the PhenoAge clock readout lower in the treated group than in controls?"
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"prompt": prompt})))
    assert main(["--library", str(ROOT), "assess", "--hook"]) == 0
    ctx = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert "longevity contrast" in ctx and "already computed" not in ctx
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"prompt": "What is the capital of Peru?"})))
    assert main(["--library", str(ROOT), "assess", "--hook"]) == 0 and capsys.readouterr().out == ""


# ------------------------------------------------------------------ retries on dropped transfers

class _Resp(io.BytesIO):
    pass


def test_dropped_transfers_are_retried_and_leave_no_partial_table(tmp_path, monkeypatch):
    import gzip
    monkeypatch.setattr(geo, "RETRY_WAIT", 0.0)
    listing = b'<a href="GSE1_series_matrix.txt.gz">GSE1_series_matrix.txt.gz</a>'
    body = gzip.compress(("!Sample_geo_accession\t\"GSM1\"\t\"GSM2\"\n!series_matrix_table_begin\n"
                          "\"ID_REF\"\t\"GSM1\"\t\"GSM2\"\ncg1\t0.1\t0.2\ncg2\t0.3\t0.4\n!series_matrix_table_end\n").encode())
    calls = {"n": 0}

    def flaky(url, timeout):
        calls["n"] += 1
        if url.endswith("/matrix/"):
            if calls["n"] == 1:
                raise urllib.error.URLError("EOF occurred in violation of protocol")
            return _Resp(listing)
        if calls["n"] <= 3:
            return _Resp(body[: len(body) // 2])   # truncated gzip stream
        return _Resp(body)

    out = geo.fetch_betas("GSE1", str(tmp_path / "a"), ["cg1"], opener=flaky)
    assert out["status"] == "ok" and out["files"][0]["rows"] == 1
    assert not list((tmp_path / "a").glob("*.part"))

    def broken(url, timeout):
        if url.endswith("/matrix/"):
            return _Resp(listing)
        if "ebi" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return _Resp(body[: len(body) // 2])

    out = geo.fetch_betas("GSE1", str(tmp_path / "b"), ["cg1"], opener=broken)
    assert out["status"] == "not_computed" and not list((tmp_path / "b").iterdir()), "a failed transfer leaves no file"


def test_a_missing_file_is_not_retried(monkeypatch):
    monkeypatch.setattr(geo, "RETRY_WAIT", 0.0)
    calls = {"n": 0}

    def gone():
        calls["n"] += 1
        raise urllib.error.HTTPError("u", 404, "Not Found", None, None)
    with pytest.raises(urllib.error.HTTPError):
        geo._retry(gone)
    assert calls["n"] == 1
