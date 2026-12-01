"""Read the sample annotations of a GEO series (the part above the data table), from two public formats.

`parse_series_matrix_header` reads the header of a GEO `*_series_matrix.txt` file; `parse_sdrf` reads the
`E-GEOD-<n>.sdrf.txt` file of the EBI BioStudies mirror. Both give  {sample id: {"title", "source", "fields"}}.

Which annotation holds chronological age, and which one names the individual a sample came from, is a judgement
about each study. `field_summary` lists every annotation with examples so the caller can decide; `ages_from` and
`subjects_from` take the caller's choice, and only guess (flagged `guessed`) when none is given.

Standard library only.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, List, Optional, Tuple

Samples = Dict[str, Dict[str, Any]]
_GSM = re.compile(r"GSM\d+")


def _unquote(cell: str) -> str:
    cell = cell.strip()
    return cell[1:-1] if len(cell) >= 2 and cell[0] == '"' and cell[-1] == '"' else cell


def parse_series_matrix_header(text: str) -> Samples:
    ids: List[str] = []
    rows: List[Tuple[str, List[str]]] = []
    for line in text.splitlines():
        if line.startswith("!series_matrix_table_begin"):
            break
        if not line.startswith("!Sample_"):
            continue
        cells = line.split("\t")
        key, vals = cells[0][len("!Sample_"):], [_unquote(c) for c in cells[1:]]
        if key == "geo_accession":
            ids = vals
        rows.append((key, vals))
    samples: Samples = {s: {"title": "", "source": "", "fields": {}} for s in ids}
    for key, vals in rows:
        for s, v in zip(ids, vals):
            if not v:
                continue
            if key == "title":
                samples[s]["title"] = v
            elif key.startswith("source_name"):
                samples[s]["source"] = v
            elif key.startswith("characteristics"):
                name, sep, value = v.partition(":")
                if sep and value.strip():
                    samples[s]["fields"].setdefault(name.strip().lower(), value.strip())
            elif key == "description":
                samples[s]["fields"].setdefault("description", v)
    return samples


def parse_sdrf(text: str) -> Samples:
    reader = csv.reader(io.StringIO(text), delimiter="\t")
    header = next(reader, [])
    samples: Samples = {}
    for row in reader:
        gsm = next((m.group(0) for cell in row for m in [_GSM.search(cell)] if m), None)
        if not gsm or gsm in samples:
            continue
        entry: Dict[str, Any] = {"title": "", "source": "", "fields": {}}
        for name, value in zip(header, row):
            value = value.strip()
            if not value:
                continue
            m = re.match(r"\s*(Characteristics|FactorValue|Factor Value)\s*\[(.+?)\]\s*$", name, re.I)
            if m:
                entry["fields"].setdefault(m.group(2).strip().lower(), value)
            elif re.match(r"\s*Comment\s*\[\s*Sample_title\s*\]", name, re.I):
                entry["title"] = value
            elif re.match(r"\s*Comment\s*\[\s*Sample_source_name\s*\]", name, re.I):
                entry["source"] = value
            elif re.match(r"\s*Comment\s*\[\s*Sample_description\s*\]", name, re.I):
                entry["fields"].setdefault("description", value)
        samples[gsm] = entry
    return samples


COUNTS_UP_TO = 40


def field_summary(samples: Samples) -> List[Dict[str, Any]]:
    """Every annotation, how many samples carry it, how many different values, a few examples, and for a field with
    at most COUNTS_UP_TO different values every value with its count."""
    seen: Dict[str, List[str]] = {}
    for entry in samples.values():
        for name, value in entry["fields"].items():
            seen.setdefault(name, []).append(value)
    out = []
    for name, values in seen.items():
        distinct = list(dict.fromkeys(values))
        row = {"field": name, "samples": len(values), "distinct": len(distinct), "examples": distinct[:5],
               "numeric_share": round(sum(_years(v, name) is not None for v in values) / len(values), 2)}
        if len(distinct) <= COUNTS_UP_TO:   # a categorical field: every value with its count, to define groups from
            row["counts"] = {v: values.count(v) for v in distinct}
        out.append(row)
    return sorted(out, key=lambda r: -r["samples"])


_AGE_UNIT = {"y": 1.0, "yr": 1.0, "yrs": 1.0, "year": 1.0, "years": 1.0, "yo": 1.0,
             "mo": 1 / 12, "month": 1 / 12, "months": 1 / 12, "wk": 1 / 52.18, "wks": 1 / 52.18, "week": 1 / 52.18,
             "weeks": 1 / 52.18, "d": 1 / 365.25, "day": 1 / 365.25, "days": 1 / 365.25}


def _years(value: str, field: str = "") -> Optional[float]:
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([A-Za-z]+)?\.?\s*(?:old)?\s*$", value)
    if not m:
        return None
    unit = (m.group(2) or "").lower()
    if unit and unit not in _AGE_UNIT:
        return None
    if not unit:
        unit = next((u for u in ("month", "week", "day") if u in field.lower()), "year")
    years = float(m.group(1)) * _AGE_UNIT[unit]
    return years if 0 <= years <= 125 else None


_NOT_CHRONOLOGICAL = re.compile(r"gestation|onset|diagnos|death|menopause|menarche|accel|dnam|epigen|predict|estimat|"
                                r"group|categor|range|bin|decade|tertile|quartile|at (?:first|last)|smok|mother|father|"
                                r"maternal|paternal|parent|passage|culture|storage|post[- ]?mortem|pmi", re.I)


def resolve_field(samples: Samples, field: str) -> str:
    """The annotation key a caller's field name refers to. Accepts the key itself in any case, and the column or line
    it came from: 'Characteristics[age]', 'Characteristics [Age]', 'FactorValue [disease state]',
    '!Sample_characteristics_ch1 age', 'age:'. Raises ValueError naming the fields when nothing matches."""
    known = {f for e in samples.values() for f in e["fields"]}
    raw = re.sub(r"\s+", " ", str(field)).strip().lower()
    cands = [raw]
    m = re.match(r"^(?:characteristics|factor ?value|comment)\s*\[\s*(.+?)\s*\]$", raw)
    if m:
        cands.append(m.group(1))
    cands.append(re.sub(r"^!?sample_characteristics(?:_ch\d+)?\s*[:=]?\s*", "", raw))
    cands.append(raw.rstrip(":").strip())
    for c in cands:
        if c in known:
            return c
    raise ValueError(f"no annotation field {field!r}; fields: {', '.join(sorted(known))}")


def ages_from(samples: Samples, field: Optional[str] = None) -> Dict[str, Any]:
    """{field, ages: {sample: years}, guessed}. With no field given, the best 'age' annotation is guessed."""
    guessed = field is None
    if field is None:
        best: Tuple[float, int, str] = (0.0, 0, "")
        for row in field_summary(samples):
            name = row["field"]
            if not re.search(r"(?<![a-z])age(?![a-z])", name) or _NOT_CHRONOLOGICAL.search(name):
                continue
            score = (row["numeric_share"] * row["samples"], -len(name), name)
            if score[0] > best[0] or (score[0] == best[0] and score[1] > best[1]):
                best = score  # type: ignore[assignment]
        field = best[2] or None
    else:
        field = resolve_field(samples, field)
    ages: Dict[str, float] = {}
    if field:
        for s, entry in samples.items():
            y = _years(entry["fields"].get(field.lower(), ""), field)
            if y is not None:
                ages[s] = y
    return {"field": field, "ages": ages, "guessed": guessed}


_SUBJECT = re.compile(r"^(?:subject|individual|patient|donor|participant|person)(?:[ _-]?(?:id|no|number|code|identifier))?$", re.I)


def subjects_from(samples: Samples, field: Optional[str] = None) -> Dict[str, Any]:
    """{field, subjects: {sample: individual}, guessed}. Guessed only from an annotation that names the individual
    and repeats across samples; twin or family identifiers are never taken as the same individual."""
    guessed = field is None
    if field is None:
        for row in field_summary(samples):
            if _SUBJECT.match(row["field"]) and 1 < row["distinct"] < row["samples"]:
                field = row["field"]
                break
    else:
        field = resolve_field(samples, field)
    subjects = {s: e["fields"][field.lower()] for s, e in samples.items() if field and e["fields"].get(field.lower())} if field else {}
    return {"field": field, "subjects": subjects, "guessed": guessed}


# ---------------------------------------------------------------- fetching a series (network)

NCBI_MATRIX = "https://ftp.ncbi.nlm.nih.gov/geo/series/{stub}/{gse}/matrix/"
EBI_FILES = "https://ftp.ebi.ac.uk/biostudies/fire/E-GEOD-/{last}/E-GEOD-{n}/Files/"
_GSE = re.compile(r"^GSE\d+$")


def _default_opener(url: str, timeout: float):
    import urllib.request
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "longevity-skills"}), timeout=timeout)


def _number(gse: str) -> str:
    if not _GSE.match(gse):
        raise ValueError(f"{gse!r} is not a GEO series accession (GSE followed by digits)")
    return gse[3:]


def _ncbi_dir(gse: str) -> str:
    n = _number(gse)
    return NCBI_MATRIX.format(stub="GSE" + (n[:-3] if len(n) > 3 else "") + "nnn", gse=gse)


def _ebi_dir(gse: str) -> str:
    n = _number(gse)
    return EBI_FILES.format(last=f"{int(n) % 1000:03d}", n=n)


def _lines(url: str, opener: Any, timeout: float):
    """Text lines of a (possibly gzipped) remote file, streamed."""
    import gzip
    resp = opener(url, timeout)
    stream = gzip.GzipFile(fileobj=resp) if url.endswith(".gz") else resp
    try:
        for raw in stream:
            yield raw.decode("utf-8", errors="replace").rstrip("\r\n")
    finally:
        try:
            resp.close()
        except Exception:  # noqa: BLE001
            pass


RETRIES = 3          # attempts per remote file: connections to the public mirrors drop now and then (TLS EOF, resets,
RETRY_WAIT = 2.0     # truncated gzip streams); a dropped transfer is started again after RETRY_WAIT * attempt seconds


def _retry(fn: Any, attempts: Optional[int] = None, wait: Optional[float] = None) -> Any:
    """fn() with retries on network and truncation errors; a 404 or a malformed file is not retried."""
    import time
    import urllib.error
    attempts = RETRIES if attempts is None else attempts
    wait = RETRY_WAIT if wait is None else wait
    for i in range(attempts):
        try:
            return fn()
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or i == attempts - 1:
                raise
        except (OSError, EOFError) as exc:   # URLError, ssl.SSLError, ConnectionError, socket.timeout, IncompleteRead, gzip
            if i == attempts - 1:
                raise
            del exc
        except Exception as exc:  # noqa: BLE001 - http.client.IncompleteRead and similar transfer errors
            if type(exc).__module__ not in ("http.client", "gzip", "zlib") or i == attempts - 1:
                raise
        time.sleep(wait * (i + 1))
    return None


def _matrix_files(gse: str, opener: Any, timeout: float) -> List[str]:
    listing = _retry(lambda: opener(_ncbi_dir(gse), timeout).read()).decode("utf-8", errors="replace")
    return sorted(set(re.findall(re.escape(gse) + r"[-_A-Za-z0-9]*series_matrix\.txt\.gz", listing)))


def fetch_annotations(gse: str, out_dir: str, opener: Any = None, timeout: float = 120.0) -> Dict[str, Any]:
    """Save the series' sample annotations: GEO series-matrix headers, or the EBI sdrf when GEO does not answer."""
    from pathlib import Path
    _number(gse)  # a malformed accession is the caller's error, not a network failure
    opener = opener or _default_opener
    out = Path(out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    tried: List[str] = []
    try:
        files = []
        for name in _matrix_files(gse, opener, timeout):
            def read_head(name: str = name) -> List[str]:
                head: List[str] = []
                for line in _lines(_ncbi_dir(gse) + name, opener, timeout):
                    if line.startswith("!series_matrix_table_begin"):
                        break
                    head.append(line)
                return head
            head = _retry(read_head)
            if any(h.startswith("!Sample_geo_accession") for h in head):
                path = out / (name[:-len(".txt.gz")] + ".header.txt")
                path.write_text("\n".join(head) + "\n", encoding="utf-8")
                files.append(str(path))
        if files:
            return {"status": "ok", "source": "NCBI GEO series matrix", "files": files}
        tried.append("NCBI GEO: no series matrix with sample annotations")
    except Exception as exc:  # noqa: BLE001 - any network failure moves on to the mirror
        tried.append(f"NCBI GEO: {type(exc).__name__}: {str(exc)[:120]}")
    try:
        url = _ebi_dir(gse) + f"E-GEOD-{_number(gse)}.sdrf.txt"
        text = _retry(lambda: opener(url, timeout).read()).decode("utf-8", errors="replace")
        if text.lstrip().startswith("Source Name"):
            path = out / f"{gse}.sdrf.txt"
            path.write_text(text, encoding="utf-8")
            return {"status": "ok", "source": "EBI BioStudies E-GEOD mirror", "files": [str(path)], "tried": tried}
        tried.append("EBI mirror: not an sdrf file")
    except Exception as exc:  # noqa: BLE001
        tried.append(f"EBI mirror: {type(exc).__name__}: {str(exc)[:120]}")
    return {"status": "not_computed", "reason": "source_unreachable", "tried": tried}


def fetch_betas(gse: str, out_dir: str, cpgs: Optional[List[str]] = None, opener: Any = None, timeout: float = 1800.0) -> Dict[str, Any]:
    """Save the series' value table restricted to `cpgs` (all rows when None), one csv per GEO matrix file.

    The GEO series matrix is streamed and filtered row by row, so only the kept rows touch the disk. When GEO does
    not answer, the per-sample tables of the EBI mirror are joined instead (slower: one request per sample)."""
    import csv as _csv
    from pathlib import Path
    _number(gse)
    opener = opener or _default_opener
    keep = set(cpgs) if cpgs else None
    out = Path(out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    tried: List[str] = []
    try:
        files = []
        for name in _matrix_files(gse, opener, timeout):
            path = out / (name[:-len(".txt.gz")] + ".betas.csv")
            part = path.with_name(path.name + ".part")   # a dropped transfer never leaves a short table behind

            def stream(name: str = name, part: Any = part) -> Tuple[int, Optional[List[str]]]:
                rows, in_table, header = 0, False, None
                with open(part, "w", newline="", encoding="utf-8") as fh:
                    w = _csv.writer(fh)
                    for line in _lines(_ncbi_dir(gse) + name, opener, timeout):
                        if line.startswith("!series_matrix_table_begin"):
                            in_table = True
                            continue
                        if line.startswith("!series_matrix_table_end"):
                            break
                        if not in_table:
                            continue
                        cells = [_unquote(c) for c in line.split("\t")]
                        if header is None:
                            header = cells
                            w.writerow(cells)
                        elif keep is None or cells[0] in keep:
                            w.writerow(cells)
                            rows += 1
                return rows, header
            try:
                rows, header = _retry(stream)
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            if rows:
                part.replace(path)
                files.append({"file": str(path), "rows": rows, "samples": len(header or []) - 1})
            else:
                part.unlink(missing_ok=True)
        if files:
            return {"status": "ok", "source": "NCBI GEO series matrix", "files": files}
        tried.append("NCBI GEO: the series matrix holds no value rows (the data may be in supplementary files)")
    except Exception as exc:  # noqa: BLE001
        tried.append(f"NCBI GEO: {type(exc).__name__}: {str(exc)[:120]}")
    try:
        base = _ebi_dir(gse)
        sdrf = _retry(lambda: opener(base + f"E-GEOD-{_number(gse)}.sdrf.txt", timeout).read()).decode("utf-8", errors="replace")
        reader = _csv.reader(io.StringIO(sdrf), delimiter="\t")
        head = next(reader, [])
        col = next((i for i, h in enumerate(head) if h.strip().lower() == "derived array data file"), None)
        per_sample: Dict[str, str] = {}
        for row in reader:
            gsm = next((m.group(0) for c in row for m in [_GSM.search(c)] if m), None)
            if gsm and col is not None and col < len(row) and row[col].strip():
                per_sample.setdefault(gsm, row[col].strip())
        if not per_sample:
            raise ValueError("the mirror lists no per-sample value files")
        table: Dict[str, Dict[str, str]] = {}
        for gsm, fname in per_sample.items():
            def one(fname: str = fname) -> Dict[str, str]:
                got: Dict[str, str] = {}
                for i, line in enumerate(_lines(base + fname, opener, timeout)):
                    cells = line.split("\t")
                    if i and len(cells) >= 2 and (keep is None or cells[0] in keep):
                        got[cells[0]] = cells[1]
                return got
            for cpg, v in _retry(one).items():
                table.setdefault(cpg, {})[gsm] = v
        if not table:
            raise ValueError("no value rows for the requested CpGs")
        path = out / f"{gse}.betas.csv"
        samples = list(per_sample)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = _csv.writer(fh)
            w.writerow(["ID_REF"] + samples)
            for cpg, vals in table.items():
                w.writerow([cpg] + [vals.get(s, "") for s in samples])
        return {"status": "ok", "source": "EBI BioStudies E-GEOD mirror (per-sample tables)",
                "files": [{"file": str(path), "rows": len(table), "samples": len(samples)}], "tried": tried}
    except Exception as exc:  # noqa: BLE001
        tried.append(f"EBI mirror: {type(exc).__name__}: {str(exc)[:120]}")
    return {"status": "not_computed", "reason": "source_unreachable", "tried": tried}
