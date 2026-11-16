"""Fetching a GEO series (with the mirror fallback) and clock readouts for every sample of a matrix."""

import csv
import gzip
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import geo  # noqa: E402
from tools.lk.cli import main  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
MATRIX = "\n".join([
    '!Series_title\t"Example"', '!Sample_title\t"a"\t"b"', '!Sample_geo_accession\t"GSM1"\t"GSM2"',
    '!Sample_characteristics_ch1\t"age: 34"\t"age: 61"', "!series_matrix_table_begin",
    '"ID_REF"\t"GSM1"\t"GSM2"', '"cg00000001"\t0.11\t0.12', '"cg00000002"\t0.51\t0.52', '"cg00000003"\t0.91\t0.92',
    "!series_matrix_table_end", ""])
SDRF = "Source Name\tCharacteristics[age]\tDerived Array Data File\nGSM1 1\t34\tGSM1_sample_table.txt\nGSM2 1\t61\tGSM2_sample_table.txt\n"


class Web:
    """A stand-in for the network: url -> bytes; a missing url raises like a failed connection."""

    def __init__(self, pages):
        self.pages, self.seen = pages, []

    def __call__(self, url, timeout):
        self.seen.append(url)
        if url not in self.pages:
            raise OSError("unreachable")
        return io.BytesIO(self.pages[url])


def ncbi_pages():
    base = "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE25nnn/GSE25395/matrix/"
    return {base: b'<a href="GSE25395_series_matrix.txt.gz">GSE25395_series_matrix.txt.gz</a>',
            base + "GSE25395_series_matrix.txt.gz": gzip.compress(MATRIX.encode())}


def ebi_pages():
    base = "https://ftp.ebi.ac.uk/biostudies/fire/E-GEOD-/395/E-GEOD-25395/Files/"
    table = lambda v: ("Reporter Identifier\tVALUE\nc\tx\n" + "".join(f"cg0000000{i}\t{v + i / 100}\n" for i in (1, 2, 3))).encode()  # noqa: E731
    return {base + "E-GEOD-25395.sdrf.txt": SDRF.encode(), base + "GSM1_sample_table.txt": table(0.1), base + "GSM2_sample_table.txt": table(0.5)}


def test_annotations_come_from_geo_and_fall_back_to_the_mirror(tmp_path):
    got = geo.fetch_annotations("GSE25395", str(tmp_path / "a"), opener=Web(ncbi_pages()))
    assert got["status"] == "ok" and got["source"].startswith("NCBI")
    samples = geo.parse_series_matrix_header(Path(got["files"][0]).read_text())
    assert geo.ages_from(samples)["ages"] == {"GSM1": 34.0, "GSM2": 61.0}
    got = geo.fetch_annotations("GSE25395", str(tmp_path / "b"), opener=Web(ebi_pages()))
    assert got["status"] == "ok" and got["source"].startswith("EBI") and "NCBI GEO" in got["tried"][0]
    assert geo.ages_from(geo.parse_sdrf(Path(got["files"][0]).read_text()))["ages"] == {"GSM1": 34.0, "GSM2": 61.0}
    none = geo.fetch_annotations("GSE25395", str(tmp_path / "c"), opener=Web({}))
    assert none["status"] == "not_computed" and none["reason"] == "source_unreachable" and len(none["tried"]) == 2
    with pytest.raises(ValueError):
        geo.fetch_annotations("../etc", str(tmp_path / "d"), opener=Web({}))


def test_only_the_requested_cpg_rows_are_kept(tmp_path):
    got = geo.fetch_betas("GSE25395", str(tmp_path / "a"), ["cg00000002", "cg99999999"], opener=Web(ncbi_pages()))
    assert got["status"] == "ok" and got["files"][0]["rows"] == 1 and got["files"][0]["samples"] == 2
    rows = list(csv.reader(open(got["files"][0]["file"])))
    assert rows == [["ID_REF", "GSM1", "GSM2"], ["cg00000002", "0.51", "0.52"]]
    got = geo.fetch_betas("GSE25395", str(tmp_path / "b"), ["cg00000001", "cg00000003"], opener=Web(ebi_pages()))
    assert got["status"] == "ok" and got["source"].startswith("EBI") and got["files"][0]["rows"] == 2
    rows = list(csv.reader(open(got["files"][0]["file"])))
    assert rows[0] == ["ID_REF", "GSM1", "GSM2"] and rows[1][0] == "cg00000001" and float(rows[1][2]) == pytest.approx(0.51)


def test_clocks_for_every_sample_of_a_matrix(tmp_path, capsys):
    pd = pytest.importorskip("pandas")
    from tools.lk import series
    assert series.clock_names(["horvath", "PhenoAge", "grimagev1"]) == ["Horvathv1", "PhenoAge", "GrimAgeV1"]
    median = pd.read_csv(ROOT / "skills" / "epiage" / "data" / "sesame_450k_median.csv", index_col=0).iloc[:, 0]
    cpgs = [c for c in series.needed_cpgs(LIB, ["Horvathv1", "Hannum", "GrimAgeV1"]) if c in median.index]
    assert 300 < len(cpgs) < 3000
    betas = tmp_path / "betas.csv.gz"
    with gzip.open(betas, "wt") as fh:
        w = csv.writer(fh)
        w.writerow(["ID_REF", "GSM1", "GSM2", "GSM3"])
        for i, c in enumerate(cpgs):
            w.writerow([c] + [round(min(0.999, max(0.001, float(median[c]) + d)), 4) for d in (0.0, 0.01 * ((i % 3) - 1), -0.01 * ((i % 5) - 2))])
    out = series.series_clocks(LIB, str(betas), str(tmp_path / "values.csv"), ["Horvathv1", "Hannum", "GrimAgeV1"],
                               ages={"GSM1": 50}, sexes={"GSM1": "female"})
    assert out["status"] == "ok" and out["samples"] == 3
    assert out["clocks"]["Horvathv1"]["tier"] == "published" and out["clocks"]["GrimAgeV1"]["tier"] == "research_only"
    assert out["clocks"]["GrimAgeV1"]["samples_with_value"] == 1, "GrimAge is given only to samples with an age and a sex"
    table = {r["gsm_id"]: r for r in csv.DictReader(open(tmp_path / "values.csv"))}
    assert 0 < float(table["GSM1"]["Horvathv1"]) < 120 and table["GSM2"]["GrimAgeV1"] == ""
    assert main(["--library", str(ROOT), "series-clocks", "--betas", str(betas), "--out", str(tmp_path / "v2.csv"), "--clocks", "Hannum"]) == 0
    assert json.loads(capsys.readouterr().out)["clocks"]["Hannum"]["samples_with_value"] == 3
    from tools.lk import mcp
    assert {"series_clocks", "fetch_geo_series"} <= {t["name"] for t in mcp.TOOLS}
