"""Fetch the public sources behind data/interventions.json and check every quote against their text.

Every row of the intervention rules table (a caution, a piece of human evidence, a monitoring item, a threshold, a
classification, and each `also` quote under them) carries a source id and a verbatim quote. This script fetches each source's text (FDA label through openFDA, a trial record from
ClinicalTrials.gov, open full text from Europe PMC, or a public web page or PDF), normalises it the same way for
every source, and checks that each quote is one continuous span of that text. Rows whose quote is found are stamped
`verified: true, verified_by: "quote_match"` with the date; rows whose quote is not found are stamped
`verified: false`, and the engine does not load them. The fetched texts are cached outside the repository (they are
not ours to redistribute); the table keeps each text's sha256 so a later run can tell when a source changed.

usage:
  python3 -m tools.reference.intervention_sources fetch <source_id> '<fetch spec JSON>'   fetch and cache one source
  python3 -m tools.reference.intervention_sources find-label <name>                       list openFDA labels (set_id)
  python3 -m tools.reference.intervention_sources grep <source_id> <regex> [--width N]    show matching spans
  python3 -m tools.reference.intervention_sources check <table.json> [--stamp] [--offline]
      check every quote of a table or fragment; --stamp writes verified fields and source sha256 back

fetch spec: {"openfda_set_id": "..."} | {"nct": "NCT01234567"} | {"pmcid": "PMC1234567"} |
            {"url": "https://...", "format": "html" | "pdf" | "text"}
Cache: $LONGEVITY_SOURCE_CACHE, else ~/.cache/longevity-skills/intervention-sources.
"""

from __future__ import annotations

import datetime
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

CACHE = Path(os.environ.get("LONGEVITY_SOURCE_CACHE") or Path.home() / ".cache" / "longevity-skills" / "intervention-sources")
AGENT = "longevity-skills-source-check/1 (research; quote verification)"

_TRANSLATE = str.maketrans({
    "−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-", "‒": "-", "―": "-",
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "“": '"', "”": '"', "„": '"',
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ", "​": "", "­": "", "﻿": "",
    "•": " ", "●": " ", "·": ".", "≤": "<=", "≥": ">=", "×": "x"})


def normalise(text: str, fold: bool = True) -> str:
    """One canonical form for source text and quotes: NFKC, plain dashes and quotes, single spaces, case folded."""
    text = unicodedata.normalize("NFKC", str(text)).translate(_TRANSLATE)
    text = re.sub(r"\s+", " ", text).strip()
    return text.casefold() if fold else text


def _dehyphenate(text: str) -> str:
    return re.sub(r"(\w)- (\w)", r"\1\2", text)


def quote_in(quote: str, text: str) -> bool:
    q, text = normalise(quote), normalise(text)
    if not q:
        return False
    return q in text or _dehyphenate(q) in _dehyphenate(text) or q.replace(" ", "") in text.replace(" ", "")


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}
    BLOCK = {"p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "table", "title",
             "sec", "list-item", "label", "caption"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(data)


def html_text(raw: str) -> str:
    parser = _Text()
    parser.feed(raw)
    return html.unescape("".join(parser.out))


def _strings(obj: Any) -> Iterator[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for value in obj.values():
            yield from _strings(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _strings(value)


def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _curl(url: str) -> bytes:
    """Fallback for sites that refuse urllib (some publishers check the TLS client)."""
    out = subprocess.run(["curl", "-sSL", "-m", "90", "-A", "Mozilla/5.0 (Macintosh) longevity-skills-source-check", url],
                         capture_output=True, check=False)
    if out.returncode != 0 or not out.stdout:
        raise RuntimeError(f"could not fetch {url}: {out.stderr.decode(errors='replace')[:200]}")
    return out.stdout


def pdf_text(data: bytes) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.pdf"
        src.write_bytes(data)
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(src), "-"], capture_output=True, check=False)
        if out.returncode != 0:
            raise RuntimeError("pdftotext failed: " + out.stderr.decode(errors="replace")[:200])
        return out.stdout.decode("utf-8", errors="replace")


def fetch_text(spec: Dict[str, Any]) -> Tuple[str, str]:
    """(raw text as fetched, where it came from)."""
    if spec.get("openfda_set_id"):
        url = "https://api.fda.gov/drug/label.json?search=" + urllib.parse.quote(f'set_id:"{spec["openfda_set_id"]}"')
        data = json.loads(_get(url))
        results = data.get("results") or []
        if not results:
            raise RuntimeError(f"openFDA has no label with set_id {spec['openfda_set_id']}")
        label = results[0]
        parts = []
        for key, value in label.items():
            if key in ("openfda", "spl_product_data_elements", "package_label_principal_display_panel") or key.endswith("_table"):
                continue
            parts.extend(_strings(value))
        return "\n".join(parts), url
    if spec.get("nct"):
        url = f"https://clinicaltrials.gov/api/v2/studies/{spec['nct']}"
        data = json.loads(_get(url))
        return "\n".join(_strings(data.get("protocolSection") or {})), url
    if spec.get("pmcid"):
        url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{spec['pmcid']}/fullTextXML"
        return html_text(_get(url).decode("utf-8", errors="replace")), url
    if spec.get("url"):
        url, fmt = spec["url"], spec.get("format", "html")
        try:
            raw = _get(url)
        except Exception:  # noqa: BLE001 - try curl for picky servers
            raw = _curl(url)
        if fmt == "pdf" or raw[:5] == b"%PDF-":
            return pdf_text(raw), url
        text = raw.decode("utf-8", errors="replace")
        return (text if fmt == "text" else html_text(text)), url
    raise RuntimeError(f"fetch spec not understood: {spec}")


def cached(source_id: str, spec: Optional[Dict[str, Any]] = None, offline: bool = False) -> Optional[str]:
    """The normalised text of a source, fetching it when it is not cached (or when the spec changed)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path, meta = CACHE / f"{source_id}.txt", CACHE / f"{source_id}.json"
    if path.is_file() and meta.is_file():
        stored = json.loads(meta.read_text())
        if spec is None or stored.get("spec") == spec:
            return path.read_text(encoding="utf-8")
    if offline or spec is None:
        return None
    raw, where = fetch_text(spec)
    text = normalise(raw, fold=False)
    path.write_text(text, encoding="utf-8")
    meta.write_text(json.dumps({"spec": spec, "from": where, "fetched": datetime.date.today().isoformat(),
                                "sha256": hashlib.sha256(text.encode()).hexdigest(), "chars": len(text)}, indent=1))
    return text


def rows_of(table: Dict[str, Any]) -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Every row that carries a quote: (where, row). `also` entries are checked as rows of their own."""
    for item in table.get("interventions", []):
        for kind in ("human_evidence", "cautions", "monitoring"):
            for index, row in enumerate(item.get(kind) or []):
                where = f"{item.get('id')}.{kind}[{index}]" + (f" {row['id']}" if row.get("id") else "")
                yield where, row
                for j, extra in enumerate(row.get("also") or []):
                    yield f"{where}.also[{j}]", extra
    for section in ("thresholds", "classifications"):
        for index, row in enumerate(table.get(section) or []):
            where = f"{section}[{index}] {row.get('id')}"
            yield where, row
            for j, extra in enumerate(row.get("also") or []):
                yield f"{where}.also[{j}]", extra


def check(table: Dict[str, Any], stamp: bool = False, offline: bool = False) -> List[str]:
    sources = table.get("sources") or {}
    today = datetime.date.today().isoformat()
    texts: Dict[str, Optional[str]] = {}
    problems: List[str] = []
    for sid, src in sources.items():
        try:
            texts[sid] = cached(sid, src.get("fetch"), offline=offline)
        except Exception as exc:  # noqa: BLE001 - report and continue
            texts[sid] = None
            problems.append(f"source {sid}: fetch failed: {exc}")
        if texts[sid] is not None and stamp:
            src["text_sha256"] = hashlib.sha256(texts[sid].encode()).hexdigest()
            src["retrieved_on"] = json.loads((CACHE / f"{sid}.json").read_text()).get("fetched", today)
    for where, row in rows_of(table):
        sid, quote = row.get("source"), row.get("quote")
        ok = False
        if not isinstance(sid, str) or sid not in sources:
            problems.append(f"{where}: source {sid!r} is not in sources")
        elif not quote:
            problems.append(f"{where}: no quote")
        elif "..." in quote or "…" in quote:
            problems.append(f"{where}: quote is cut with an ellipsis")
        elif texts.get(sid) is None:
            problems.append(f"{where}: source {sid} text unavailable")
        elif not quote_in(quote, texts[sid]):
            problems.append(f"{where}: quote not found in {sid}: {quote[:90]!r}")
        else:
            ok = True
        if stamp:
            if ok:
                row.update({"verified": True, "verified_by": row.get("verified_by") if row.get("verified_by") == "person" else "quote_match",
                            "verified_on": row.get("verified_on") if row.get("verified_by") == "person" else today})
            else:
                row.update({"verified": False, "verified_by": None})
                row.pop("verified_on", None)
    return problems


def grep(source_id: str, pattern: str, width: int = 220) -> None:
    text = cached(source_id, offline=True)
    if text is None:
        raise SystemExit(f"{source_id} is not cached; fetch it first")
    for m in re.finditer(pattern, text, flags=re.I):
        start, end = max(0, m.start() - width), min(len(text), m.end() + width)
        print(f"[{m.start()}] …{text[start:end]}…\n")


def find_label(name: str) -> None:
    q = urllib.parse.quote(f'openfda.generic_name:"{name}" openfda.brand_name:"{name}"')
    data = json.loads(_get(f"https://api.fda.gov/drug/label.json?search={q}&limit=25"))
    for r in data.get("results", []):
        o = r.get("openfda", {})
        print(r.get("set_id"), r.get("effective_time"), "|", ", ".join(o.get("brand_name", [])), "|",
              ", ".join(o.get("manufacturer_name", [])), "|", ", ".join(o.get("route", [])))


def main(argv: List[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "fetch":
        text = cached(rest[0], json.loads(rest[1]))
        print(f"{rest[0]}: {len(text or '')} characters cached")
    elif cmd == "grep":
        width = int(rest[rest.index("--width") + 1]) if "--width" in rest else 220
        grep(rest[0], rest[1], width)
    elif cmd == "find-label":
        find_label(" ".join(rest))
    elif cmd == "check":
        path = Path(rest[0])
        table = json.loads(path.read_text(encoding="utf-8"))
        problems = check(table, stamp="--stamp" in rest, offline="--offline" in rest)
        rows = list(rows_of(table))
        for p in problems:
            print("FAIL", p)
        print(f"{len(rows)} quoted rows, {len(problems)} problems")
        if "--stamp" in rest:
            path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return 1 if problems else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
