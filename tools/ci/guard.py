"""CI guard: no benchmark question layer in the engine, the skill or the tests.

Two checks.

1. Forbidden text (always; standard library only). In agent/, tools/, data/ and tests/ (data/benchmarks.json and
   docs/ are outside the scan), no file may contain:
     - a benchmark item id of the form LB-<four digits>;
     - the name of the drug-advice case set (J-a-r-c-h-o-w);
     - exam wording: 考场, 考题, 考卷;
     - the time-point key week_6 or the key follow_up;
     - an instruction to emit "uncertain", or uncertain / cannot_tell used as an answer value.
   The guard's own source and its test are not scanned (they spell the patterns).

2. Overlap with the benchmark texts (optional, only on a machine that has them):
   ~/longevity-bench-eval/data/benchmark/*.parquet and ~/longevity-bench-eval/jarchow/benchmark_longevity_data.yaml.
   Both sides are cut into fragments the same way (lines, sentences, quoted strings); every normalised fragment of at
   least 60 characters is hashed, and the repository's hashes must not meet the benchmark's. The benchmark files are
   read only to build these hashes in memory; nothing from them is printed or written, and a hit is reported by
   repository file and line only. The parquet's canary string, when it carries one, is looked for as well.
   Needs pyarrow for the parquet; without it that file is skipped and the report says so.

Usage:
  python3 -m tools.ci.guard                 # check 1, and check 2 when the files exist
  python3 -m tools.ci.guard --no-overlap    # check 1 only
Exit code 0 when clean, 1 on any finding.
"""
from __future__ import annotations

import argparse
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
SCAN_DIRS = ("agent", "tools", "data", "tests")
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


def forbidden(root: Path = ROOT) -> List[str]:
    findings: List[str] = []
    for path in scanned_files(root):
        text = read_text(path)
        if text is None:
            continue
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            for what, rule in RULES:
                if rule.search(line):
                    findings.append(f"{rel}:{number}: {what}")
    return findings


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


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m tools.ci.guard", description=__doc__.split("\n\n")[0])
    p.add_argument("--no-overlap", action="store_true", help="skip the local overlap check with the benchmark files")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    found = forbidden()
    notes: List[str] = []
    n_bench = None
    over: List[str] = []
    if not a.no_overlap:
        over, notes, n_bench = overlap()
    report: Dict[str, object] = {"forbidden": found, "overlap": over, "benchmark_fragments_hashed": n_bench, "notes": notes}
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"forbidden text: {len(found)} finding(s)")
        for f in found:
            print("  " + f)
        if a.no_overlap:
            print("overlap with benchmark files: skipped (--no-overlap)")
        else:
            print(f"overlap with benchmark files: {len(over)} finding(s); {n_bench} benchmark fragments hashed")
            for f in over:
                print("  " + f)
        for n in notes:
            print("note: " + n)
    return 1 if found or over else 0


if __name__ == "__main__":
    sys.exit(main())
