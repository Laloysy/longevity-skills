"""CI guard: no benchmark question layer in the engine, the skills, the docs or the tests.

Three checks.

1. Forbidden text (always; standard library only). In agent/, tools/, data/, tests/, skills/ and docs/
   (data/benchmarks.json is outside the scan), no file may contain:
     - a benchmark item id of the form LB-<four digits>;
     - the name of the drug-advice case set (J-a-r-c-h-o-w);
     - exam wording: 考场, 考题, 考卷;
     - the time-point key week_6 or the key follow_up;
     - an instruction to emit "uncertain", or uncertain / cannot_tell used as an answer value;
     - "option ranges" wording (copying a question's answer options into a tool argument);
     - a benchmark score: a percentage correct / accuracy / 准确率 / 答对 / 成绩 / 门槛 next to a benchmark name or the
       word benchmark / 基准;
     - in runtime code (tools/lk/) and the host package (agent/) only: a benchmark name (LongevityBench,
       AgingAgentBench). docs/ and skills/ may name a benchmark (provenance, exclusion), but not its items or scores.
   The guard's own source and its test are not scanned (they spell the patterns). PENDING lists findings in files that
   another change is rewriting; they are reported as pending, do not fail the run, and a pending entry that no longer
   matches is reported so it can be removed.

2. Overlap with the benchmark texts (optional, only on a machine that has them):
   ~/longevity-bench-eval/data/benchmark/*.parquet and ~/longevity-bench-eval/jarchow/benchmark_longevity_data.yaml.
   Both sides are cut into fragments the same way (lines, sentences, quoted strings); every normalised fragment of at
   least 60 characters is hashed, and the repository's hashes must not meet the benchmark's. The benchmark files are
   read only to build these hashes in memory; nothing from them is printed or written, and a hit is reported by
   repository file and line only. The parquet's canary string, when it carries one, is looked for as well.
   Needs pyarrow for the parquet; without it that file is skipped and the report says so.

3. Test individuals (optional, only on a machine that has the exclusion list
   ~/longevity-bench-eval/splits/longevitybench_test_individuals.json). Every NHANES SEQN, GEO GSM and GTEx donor id
   on the list is hashed (SHA-256, in memory); the whole repository is searched for ids of the same kind (GSM<digits>,
   GTEX-<donor>[-...], and numbers written as a SEQN: "SEQN 10", "seqn": 10, a SEQN column of a table) and each one is
   hashed and looked up. A hit is reported by file, line and kind only, never the id. tests/reference_repro/ is the
   one place allowed to hold test individuals (raw inputs of a paper's printed example, not shipped); its hits are
   counted separately and do not fail the run.

Usage:
  python3 -m tools.ci.guard                 # check 1, and checks 2 and 3 when their files exist
  python3 -m tools.ci.guard --no-overlap    # check 1 only (CI)
Exit code 0 when clean, 1 on any finding.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import io
import glob
import gzip
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
SCAN_DIRS = ("agent", "tools", "data", "tests", "skills", "docs")
EXCLUDE = {"data/benchmarks.json", "tools/ci/guard.py", "tools/tests/test_ci_guard.py"}
SKIP_PARTS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
MAX_BYTES = 64 * 1024 * 1024
MIN_FRAGMENT = 60

_J = "J" + "archow"
RULES: List[Tuple[str, "re.Pattern[str]"]] = [
    ("benchmark item id", re.compile(r"\bLB-\d{4}\b")),
    ("case-set name", re.compile(_J, re.I)),
    ("exam wording", re.compile("考" + "场|考" + "题|考" + "卷")),
    ("time-point key", re.compile(r"\bweek" + r"_6\b")),
    ("follow-up key", re.compile(r"\bfollow" + r"_up\b")),
    ("emit-uncertain instruction", re.compile(r"\bemit\s+" + "uncertain" + r"\b", re.I)),
    ("cannot-tell answer value", re.compile(r"\bcannot" + r"_tell\b", re.I)),
    ("uncertain as an answer value", re.compile(
        r"(?i)\b(?:answers?|verdict|choice|option|prediction|reply|response|output|label)\b[\"'`]?\s*(?:[:=]|==|is|as)\s*[\"'`]"
        + "uncertain" + r"[\"'`]")),
    ("uncertain as an answer value", re.compile(r"(?i)(?:==|!=|\bin\s*\(|\bin\s*\[)\s*[\"'`]" + "uncertain" + r"[\"'`]")),
    ("uncertain as an answer value", re.compile(r"(?i)\b(?:answer|reply|respond|output|choose|say)\w*\s+[\"'`]?(?:"
                                                + "uncertain|cannot tell" + r")\b")),
]

_BENCH = r"(?:\bbench(?:mark)?s?\b|基准|longevity\s*bench|aging\s*agent\s*bench)"
_SCORE = r"(?:%\s*(?:correct|accura\w*)|\baccura\w*|准确率|正确率|答对|成绩|名次|门槛|得分)"
RULES += [
    ("option-ranges wording", re.compile(r"(?i)\boption\s+ranges?\b|选项的?区间|抄选项")),
    ("benchmark score", re.compile(r"(?i)\d+(?:\.\d+)?\s*%\s*(?:correct|accura\w*)\b[^\n]{0,80}" + _BENCH)),
    ("benchmark score", re.compile(r"(?i)" + _BENCH + r"[^\n]{0,60}?" + _SCORE + r"[^\n]{0,24}?\d")),
    ("benchmark score", re.compile(r"(?i)" + _SCORE + r"[^\n]{0,24}?\d[^\n]{0,60}?" + _BENCH)),
]
# Rules that apply only under some top-level paths.
SCOPED_RULES: List[Tuple[str, Tuple[str, ...], "re.Pattern[str]"]] = [
    ("benchmark name in runtime code or the host package", ("tools/lk/", "agent/"),
     re.compile(r"(?i)longevity\s*bench|aging\s*agent\s*bench")),
]
# Cheap whole-file tests: a rule runs on a file's lines only when the file holds one of these strings (casefolded).
PREFILTER: Dict[str, Tuple[str, ...]] = {
    "benchmark score": ("bench", "基准"),
    "option-ranges wording": ("option", "选项"),
    "benchmark name in runtime code or the host package": ("bench",),
    "exam wording": ("考",),
    "case-set name": ("arch",),
    "benchmark item id": ("lb-",),
    "time-point key": ("week",),
    "follow-up key": ("follow",),
    "emit-uncertain instruction": ("emit",),
    "cannot-tell answer value": ("cannot",),
    "uncertain as an answer value": ("uncertain", "cannot tell"),
}
# Known findings in files another change is rewriting (the A1/A2 fixes of the v1 review). They are reported as pending
# and do not fail the run; remove an entry once its file is clean (the guard reports stale entries).
PENDING: Set[Tuple[str, str]] = {
    ("tools/lk/cli.py", "option-ranges wording"),
    ("tools/lk/mcp.py", "option-ranges wording"),
    ("docs/clinical-v2.md", "option-ranges wording"),
    ("tools/lk/panel.py", "benchmark score"),
    ("tools/lk/mcp.py", "benchmark name in runtime code or the host package"),
    ("tools/lk/proteome.py", "benchmark name in runtime code or the host package"),
    ("tools/lk/transcriptome.py", "benchmark name in runtime code or the host package"),
    ("tools/lk/reference.py", "benchmark name in runtime code or the host package"),
    ("tools/lk/compare.py", "benchmark name in runtime code or the host package"),
}


def scanned_files(root: Path = ROOT) -> Iterator[Path]:
    for top in SCAN_DIRS:
        base = root / top
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_PARTS]
            for name in filenames:
                path = Path(dirpath) / name
                if path.relative_to(root).as_posix() in EXCLUDE:
                    continue
                yield path


def read_text(path: Path) -> Optional[str]:
    """The file as text (gzip unpacked), or None when it is binary or too large."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        raw = path.read_bytes()
        if path.suffix == ".gz":
            raw = gzip.decompress(raw)
            if len(raw) > MAX_BYTES:
                return None
    except (OSError, EOFError, gzip.BadGzipFile):
        return None
    if b"\x00" in raw[:4096]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _findings(root: Path) -> List[Tuple[str, int, str]]:
    out: List[Tuple[str, int, str]] = []
    for path in scanned_files(root):
        text = read_text(path)
        if text is None:
            continue
        rel = path.relative_to(root).as_posix()
        scoped = [(what, rule) for what, prefixes, rule in SCOPED_RULES if rel.startswith(prefixes)]
        folded = text.casefold()
        rules = [(what, rule) for what, rule in RULES + scoped
                 if not PREFILTER.get(what) or any(k in folded for k in PREFILTER[what])]
        starts = [0] + [m.end() for m in re.finditer(r"\r\n|\n|\r", text)]
        lines = text.splitlines()
        hits: Set[Tuple[int, str]] = set()
        for what, rule in rules:
            # Whole-text search, then confirm on the line itself (rules are line rules; a match across lines is
            # re-checked line by line).
            for m in rule.finditer(text):
                first = bisect.bisect_right(starts, m.start())
                last = bisect.bisect_right(starts, max(m.start(), m.end() - 1))
                for number in range(first, last + 1):
                    if (number, what) not in hits and number <= len(lines) and rule.search(lines[number - 1]):
                        hits.add((number, what))
        out.extend((rel, number, what) for number, what in sorted(hits, key=lambda h: (h[0], [w for w, _ in rules].index(h[1]))))
    return out


def forbidden_report(root: Path = ROOT, pending: Optional[Set[Tuple[str, str]]] = None) -> Tuple[List[str], List[str], List[str]]:
    """(findings that fail the run, pending findings, stale pending entries)."""
    pending = PENDING if pending is None else pending
    failing, held, used = [], [], set()
    for rel, number, what in _findings(root):
        if (rel, what) in pending:
            used.add((rel, what))
            held.append(f"{rel}:{number}: {what}")
        else:
            failing.append(f"{rel}:{number}: {what}")
    stale = [f"{rel}: {what}" for rel, what in sorted(pending - used)]
    return failing, held, stale


def forbidden(root: Path = ROOT) -> List[str]:
    return forbidden_report(root)[0]


# --- overlap with the benchmark texts -------------------------------------------------------------------------------

_SPLIT = re.compile(r"\\[nrt]|[\n\r\t\"|]|(?<=[。！？；])|(?<=[.!?;])\s+|:\s+")
_SPACE = re.compile(r"\s+")
_LEAD = re.compile(r"^[\s\-*#>`'\[\](){},]+|[\s\-*#>`'\[\](){},]+$")


def fragments(text: str) -> Iterator[str]:
    """Normalised fragments of at least MIN_FRAGMENT characters, cut the same way on both sides."""
    for piece in _SPLIT.split(text):
        if len(piece) < MIN_FRAGMENT:
            continue
        piece = _LEAD.sub("", _SPACE.sub(" ", unicodedata.normalize("NFKC", piece).casefold()))
        if len(piece) >= MIN_FRAGMENT:
            yield piece


def benchmark_paths(home: Path) -> Tuple[List[Path], Optional[Path]]:
    parquets = [Path(p) for p in sorted(glob.glob(str(home / "longevity-bench-eval" / "data" / "benchmark" / "*.parquet")))]
    yaml = home / "longevity-bench-eval" / "jarchow" / "benchmark_longevity_data.yaml"
    return parquets, (yaml if yaml.is_file() else None)


def _parquet_texts(path: Path, canaries: Set[str]) -> Iterator[str]:
    import pyarrow.parquet as pq  # optional dependency, local check only

    handle = pq.ParquetFile(str(path))
    meta = handle.schema_arrow.metadata or {}
    for key, value in meta.items():
        if key.decode("utf-8", "replace").lower() == "canary":
            canaries.add(_SPACE.sub(" ", unicodedata.normalize("NFKC", value.decode("utf-8", "replace")).casefold()).strip())
    for batch in handle.iter_batches(batch_size=512):
        for column in batch.to_pylist():
            for value in column.values():
                yield from _strings(value)


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def benchmark_hashes(home: Path) -> Tuple[Set[int], Set[str], List[str]]:
    """(fragment hashes, canary strings, notes). Hashes live in memory only."""
    hashes: Set[int] = set()
    canaries: Set[str] = set()
    notes: List[str] = []
    parquets, yaml = benchmark_paths(home)
    for path in parquets:
        try:
            for text in _parquet_texts(path, canaries):
                hashes.update(hash(f) for f in fragments(text))
        except ImportError:
            notes.append(f"{path.name}: pyarrow is not installed; skipped")
    if yaml is not None:
        text = yaml.read_text(encoding="utf-8", errors="replace")
        hashes.update(hash(f) for f in fragments(text))
    if not parquets and yaml is None:
        notes.append("no benchmark files on this machine; overlap check skipped")
    return hashes, canaries, notes


def overlap(root: Path = ROOT, home: Optional[Path] = None) -> Tuple[List[str], List[str], int]:
    """(findings, notes, number of benchmark fragments). The whole repository is compared, not only SCAN_DIRS."""
    bench, canaries, notes = benchmark_hashes(home or Path.home())
    findings: List[str] = []
    if not bench and not canaries:
        return findings, notes, 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_PARTS]
        for name in filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if rel in EXCLUDE:
                continue
            text = read_text(path)
            if text is None:
                continue
            folded = None
            for number, line in enumerate(text.splitlines(), 1):
                if any(hash(f) in bench for f in fragments(line)):
                    findings.append(f"{rel}:{number}: a fragment of 60+ characters also occurs in a benchmark file")
            if canaries:
                folded = _SPACE.sub(" ", unicodedata.normalize("NFKC", text).casefold())
                if any(c and c in folded for c in canaries):
                    findings.append(f"{rel}: holds the benchmark's canary string")
    return findings, notes, len(bench)


# --- test individuals (NHANES SEQN, GEO GSM, GTEx donor) ------------------------------------------------------------

ALLOWED_INDIVIDUALS = ("tests/reference_repro/",)
_GSM = re.compile(r"\bGSM\d{3,}\b")
_GTEX = re.compile(r"\bGTEX-[0-9A-Z]{4,6}(?![0-9A-Za-z])")
_SEQN = re.compile(r"(?i)\bseqns?\b[\"'`]?\s*(?:[:=#]|no\.?|number|row|号|为|是)?\s*[\"'`]?\s*"
                   r"(\d{1,6}(?:\s*(?:,|、|/|;|和|与|及|\band\b|\bor\b|-)\s*\d{1,6})*)")
_SPLIT_NUM = re.compile(r"\d{1,6}")


def _id_hash(kind: str, value: str) -> str:
    return hashlib.sha256(f"{kind}:{value}".encode("utf-8")).hexdigest()


def exclusion_list_path(home: Path) -> Path:
    return home / "longevity-bench-eval" / "splits" / "longevitybench_test_individuals.json"


def exclusion_hashes(path: Path) -> Dict[str, Set[str]]:
    """Hashes of the listed ids by kind; the ids themselves are not kept."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    donors = {str(x).upper() for x in raw.get("gtex_donors") or []}
    donors |= {"-".join(str(x).upper().split("-")[:2]) for x in raw.get("gtex_samples") or []}
    return {
        "seqn": {_id_hash("seqn", str(int(x))) for x in raw.get("nhanes_seqn") or []},
        "gsm": {_id_hash("gsm", str(x).upper()) for x in raw.get("geo_gsm") or []},
        "gtex": {_id_hash("gtex", d) for d in donors},
    }


def _candidates(rel: str, text: str) -> Iterator[Tuple[int, str, str]]:
    """(line, kind, id) for every id-shaped token in the text."""
    for number, line in enumerate(text.splitlines(), 1):
        for m in _GSM.finditer(line):
            yield number, "gsm", m.group(0).upper()
        for m in _GTEX.finditer(line.upper()):
            yield number, "gtex", m.group(0)
        for m in _SEQN.finditer(line):
            for n in _SPLIT_NUM.findall(m.group(1)):
                yield number, "seqn", str(int(n))
    if rel.endswith((".csv", ".tsv", ".txt")) and re.search(r"(?i)\bseqn\b", text[:4096]):
        delim = "\t" if rel.endswith(".tsv") or "\t" in text.split("\n", 1)[0] else ","
        reader = csv.reader(io.StringIO(text), delimiter=delim)
        header = next(reader, [])
        cols = [i for i, h in enumerate(header) if h.strip().strip('"').casefold() == "seqn"]
        for number, row in enumerate(reader, 2):
            for i in cols:
                if i < len(row) and re.fullmatch(r"\s*\d+(?:\.0+)?\s*", row[i]):
                    yield number, "seqn", str(int(float(row[i])))


def individuals(root: Path = ROOT, home: Optional[Path] = None) -> Tuple[List[str], List[str], List[str], Optional[int]]:
    """(findings, findings in the allowed place, notes, number of listed ids hashed or None when there is no list)."""
    path = exclusion_list_path(home or Path.home())
    if not path.is_file():
        return [], [], ["no exclusion list on this machine; test-individual check skipped"], None
    listed = exclusion_hashes(path)
    findings: List[str] = []
    allowed: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_PARTS]
        for name in filenames:
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if rel in EXCLUDE:
                continue
            text = read_text(p)
            if text is None:
                continue
            for number, kind, value in _candidates(rel, text):
                if _id_hash(kind, value) in listed[kind]:
                    entry = f"{rel}:{number}: a {kind.upper()} id on the test-individual list"
                    (allowed if rel.startswith(ALLOWED_INDIVIDUALS) else findings).append(entry)
    return findings, allowed, [], sum(len(v) for v in listed.values())


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m tools.ci.guard", description=__doc__.split("\n\n")[0])
    p.add_argument("--no-overlap", action="store_true",
                   help="skip the local checks (overlap with the benchmark files, test-individual ids)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    found, pending, stale = forbidden_report()
    notes: List[str] = [f"pending entry no longer matches, remove it from PENDING: {s}" for s in stale]
    n_bench = n_ids = None
    over: List[str] = []
    ids: List[str] = []
    ids_allowed: List[str] = []
    if not a.no_overlap:
        over, more, n_bench = overlap()
        notes += more
        ids, ids_allowed, more, n_ids = individuals()
        notes += more
    report: Dict[str, object] = {"forbidden": found, "pending": pending, "overlap": over, "benchmark_fragments_hashed": n_bench,
                                 "test_individuals": ids, "test_individuals_in_allowed_place": len(ids_allowed),
                                 "listed_ids_hashed": n_ids, "notes": notes}
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"forbidden text: {len(found)} finding(s)")
        for f in found:
            print("  " + f)
        if pending:
            print(f"pending (files another change is rewriting; not failing): {len(pending)}")
            for f in pending:
                print("  " + f)
        if a.no_overlap:
            print("overlap with benchmark files: skipped (--no-overlap)")
            print("test-individual ids: skipped (--no-overlap)")
        else:
            print(f"overlap with benchmark files: {len(over)} finding(s); {n_bench} benchmark fragments hashed")
            for f in over:
                print("  " + f)
            if n_ids is not None:
                print(f"test-individual ids: {len(ids)} finding(s); {len(ids_allowed)} in {', '.join(ALLOWED_INDIVIDUALS)} "
                      f"(allowed); {n_ids} listed ids hashed")
                for f in ids:
                    print("  " + f)
        for n in notes:
            print("note: " + n)
    return 1 if found or over or ids else 0


if __name__ == "__main__":
    sys.exit(main())
