r"""CI guard: no benchmark question layer in the engine, the skills, the docs or the tests.

Three checks.

1. Forbidden text (always; standard library only). In agent/, tools/, data/, tests/, skills/ and docs/
   (data/benchmarks.json is outside the scan), no file may contain:
     - a benchmark item id of the form LB-<four digits>;
     - the name of the drug-advice case set (J-a-r-c-h-o-w);
     - exam wording: 考场, 考题, 考卷;
     - the time-point key week_6 or the key follow_up;
     - an instruction to emit "uncertain", or uncertain / cannot_tell used as an answer value;
     - abstain wording: "unsure" / "not sure" as an answer, "cannot be distinguished", "cannot be told apart";
     - "option ranges" wording, or wording that copies a question's answer choices into a tool argument;
     - a set or list of the words option / options (skipping a question's option lines);
     - one survey's codebook labels used as parsing rules ("Blood pres", "rdg", "60 sec. pulse", "kg/m**2",
       "NHANES codebook"), also when written as regex source (60\s*sec\.\s*pulse);
     - a benchmark score: a score word (accuracy, score, percent, rank, 准确率, 答对, 名次 ...) and a number next to a
       benchmark name, the abbreviation LB, or the word benchmark / 基准; or a benchmark name next to a proportion
       (0.94) or a percentage (82%, 71 percent); a benchmark followed by a count of right answers ("bench: 94/100");
     - score wording without a benchmark name: "15/17 correct", "8 of 10 questions right", an exam or held-out
       questions next to a percentage or "we got / scored ...";
     - ranking wording: leaderboard, 排行榜, 打榜, "placed 4th", "we rank fourth", "4th among 28", "among 28 systems";
     - abstain wording also covers 'say "insufficient information to decide"' and 'answer "either"'; answer-choice
       wording also covers "pick the option", "the band from the question"; a list of answer letters ("A)", "B)", "C)");
     - in runtime code (tools/lk/) and the host package (agent/) only: a benchmark name (LongevityBench,
       AgingAgentBench), also spelled in pieces ("Longevity" + "Bench", r"longevity[\s_-]*bench", adjacent literals
       with or without string prefixes such as r"Longev" r"ity", "".join(["Longevity", "Bench"])).
       docs/ and skills/ may name a benchmark (provenance, exclusion), but not its items or scores.
   Each rule runs only on the lines holding one of its key words (PREFILTER). The guard's own source and its test are
   not scanned (they spell the patterns). PENDING lists findings in files that another change is rewriting; they are
   reported as pending, do not fail the run, and a pending entry that no longer matches is reported so it can be
   removed.

2. Overlap with the benchmark texts (optional, only on a machine that has them):
   ~/longevity-bench-eval/data/benchmark/*.parquet and ~/longevity-bench-eval/jarchow/benchmark_longevity_data.yaml.
   Both sides are cut into fragments the same way (lines, sentences, quoted strings); every normalised fragment of at
   least 60 characters is hashed, and the repository's hashes must not meet the benchmark's. The benchmark files are
   read only to build these hashes in memory; nothing from them is printed or written, and a hit is reported by
   repository file and line only. The parquet's canary string, when it carries one, is looked for as well.
   Needs pyarrow for the parquet; without it that file is skipped and the report says so.

3. Test individuals (optional, only on a machine that has the exclusion list
   ~/longevity-bench-eval/splits/longevitybench_test_individuals.json). Every id key of the list is covered (ID_KEYS):
   NHANES SEQN, GEO GSM and GSE, GTEx donors and samples, Olink sample ids; keys that hold no ids (NOT_IDS: survey
   cycles, gene symbols, the note) are named as such, and an unknown key is reported. The listed ids are hashed
   (SHA-256, in memory); the whole repository (gzip files unpacked) is searched for ids of the same kind (GSM<digits>,
   GSE<digits>, GTEX-<donor>[-...], tokens shaped like the listed Olink ids, numbers written as a SEQN: "SEQN 10",
   "seqn": 10, a table column whose name contains seqn, a JSON key containing seqn and the numbers under it, a JSON
   split table with a seqn column) and each one is hashed and looked up. A hit is reported by file, line and kind only,
   never the id. tests/reference_repro/ is the one place allowed to hold test individuals (raw inputs of a paper's
   printed example, not shipped); a GEO test series named in docs/ (how the exclusion was checked) is a data set, not a
   person, and is allowed there. Allowed hits are counted separately and do not fail the run.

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

# A benchmark: the generic words, the two names (also written with a space, _ or -), and the abbreviation LB (upper case
# only, so the unit lb is not one).
_NAMED = r"(?:longevity[\s_-]*bench\w*|aging[\s_-]*agent[\s_-]*bench\w*|(?-i:\bLB\b))"
_BENCH = r"(?:\bbench(?:mark)?s?\b|基准|" + _NAMED + ")"
_SCORE = (r"(?:%\s*(?:correct|accura\w*)|\baccura\w*|\bscor(?:e|es|ed|ing)\b|\bpercent\b|\brank(?:ed|ing|s)?\b|"
          r"准确率|正确率|答对|成绩|名次|排名|门槛|得分)")
RULES += [
    ("option-ranges wording", re.compile(r"(?i)\boption\s+ranges?\b|选项的?区间|抄选项")),
    # copying a question's answer choices into a tool argument
    ("answer-choices wording", re.compile(
        r"(?i)\banswer\s+choices?\b|\b(?:copy|copies|copied|copying|paste|pass|put|feed)\s+(?:in\s+)?(?:the\s+|its\s+|their\s+)?"
        r"(?:question'?s?\s+)?(?:answer\s+)?(?:choices|options)\b|题目(?:里|中)?的?选项|把选项|"
        r"\b(?:pick|choose|select)\s+the\s+(?:option|choice)\b|\b(?:band|option)s?\s+(?:given\s+)?(?:from|in)\s+the\s+question\b")),
    # a list of answer letters ("A)", "B)", "C)" ...): parsing a question's lettered choices
    ("option-letter set", re.compile(r"[\[({,]\s*[\"'][A-Ea-e][).:]\s*[\"']\s*(?:,\s*[\"'][A-Ea-e][).:]\s*[\"']\s*){2,}")),
    # a set, list or tuple of the words option / options (skipping a question's option lines while parsing)
    # (a subscript such as j["options"] is not one: "[" right after a name, ] or ) is an index)
    ("option-skip set", re.compile(r"(?i)(?:[{(,]|(?<![\w\])\]])\[)\s*[\"']options?[\"']\s*(?:,\s*[\"']options?[\"']\s*)*,?\s*[\]})]")),
    # parsing written for one survey's codebook labels instead of general structure
    ("codebook wording", re.compile(r"(?i)\bblood\s+pres\b|\brdg\b|\b60\s*sec\.?\s*pulse\b|kg/m\*\*2|\bNHANES\s+codebook\b")),
    # wording that leads the host to abstain (answers are always a prediction with its certainty)
    ("abstain wording", re.compile(
        r"(?i)[\"'`](?:unsure|not\s+sure|undecided)[\"'`]|\b(?:answer|reply|respond|say|output|return|choose)\w*\s+"
        r"(?:with\s+|that\s+)?[\"'`]?(?:unsure|not\s+sure|undecided)\b|\b(?:cannot|can't|can\s+not)\s+be\s+"
        r"(?:distinguished|told\s+apart)\b|\b(?:answer|reply|respond|say|output|return|choose)\w*\s+(?:with\s+|that\s+)?[\"'`]?"
        r"(?:insufficient\s+(?:information|data|evidence)\s+to\s+(?:decide|tell|answer|choose)|cannot\s+decide|can't\s+decide)\b|"
        r"\b(?:answer|reply|respond|say|output|choose)\w*\s+(?:with\s+)?[\"'`]either[\"'`]")),
    ("benchmark score", re.compile(r"(?i)\d+(?:\.\d+)?\s*%\s*(?:correct|accura\w*)\b[^\n]{0,80}" + _BENCH)),
    ("benchmark score", re.compile(r"(?i)" + _BENCH + r"[^\n]{0,60}?" + _SCORE + r"[^\n]{0,24}?\d")),
    ("benchmark score", re.compile(r"(?i)" + _SCORE + r"[^\n]{0,24}?\d[^\n]{0,60}?" + _BENCH)),
    # a named benchmark next to a proportion (0.94) or a percentage (82%, 71 percent), with or without a score word
    ("benchmark score", re.compile(r"(?i)" + _NAMED + r"[^\n]{0,60}?(?<![\d.])(?:0\.\d{2,}\b|\d{1,3}(?:\.\d+)?\s*(?:%|percent\b))")),
    ("benchmark score", re.compile(r"(?i)(?<![\d.])(?:0\.\d{2,}\b|\d{1,3}(?:\.\d+)?\s*(?:%|percent\b))[^\n]{0,40}?\bon\s+(?:the\s+)?"
                                   + _NAMED)),
    # a benchmark (name or word) followed by a count of right answers ("bench: 94/100"); a score word, then the benchmark,
    # then the number ("Accuracy on the bench: 94")
    ("benchmark score", re.compile(r"(?i)" + _BENCH + r"[^\n]{0,24}?(?<![\d./])\d+\s*/\s*\d+(?![\d./])")),
    ("benchmark score", re.compile(r"(?i)" + _SCORE + r"[^\n]{0,40}?" + _BENCH + r"[^\n]{0,24}?\d")),
    # a count of right answers or an exam result without a benchmark name ("15/17 correct", "on the held-out exam we got
    # 82 percent"); in Chinese only next to a benchmark word (the rules above), because docs report the library's own
    # member-question checks as 答对 n/n
    ("score wording", re.compile(
        r"(?i)(?<![\d./])\d+\s*/\s*\d+\s+(?:(?:questions?|items?|prompts?|tasks?)\s+)?(?:correct(?:ly)?|right|answered)\b|"
        r"\b\d+\s+(?:of|out\s+of)\s+\d+\s+(?:questions?|items?|prompts?)\b[^\n]{0,20}?\b(?:correct|right)\b")),
    ("score wording", re.compile(
        r"(?i)\b(?:held[\s-]*out\s+(?:exam|quiz|questions?|items?)|exams?|quiz(?:zes)?|test\s+questions?)\b[^\n]{0,60}?"
        r"(?:(?<![\d.])\d{1,3}(?:\.\d+)?\s*(?:%|percent\b)|\b(?:scored|got|reached|achieved|answered)\b[^\n]{0,20}?\d)")),
    # a placing on a leaderboard ("placed 4th among 28 systems", "we rank fourth", "leaderboard", "排行榜")
    ("ranking wording", re.compile(r"(?i)\bleader\s*-?\s*boards?\b|排行榜|打榜|榜单|排名第|名列第")),
    ("ranking wording", re.compile(
        r"(?i)\b(?:placed|ranked|ranks?|ranking|came|finished)\s+(?:(?:at|in|as)\s+)?(?:the\s+)?(?:(?:no\.?|number|#)\s*\d+|"
        r"\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|top[\s-]*\d+|top\s+(?:three|five|ten))\b")),
    ("ranking wording", re.compile(
        r"(?i)\b(?:\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(?:place\s+)?"
        r"(?:out\s+of|among)\s+(?:the\s+)?\d+\b|\bamong\s+\d+\s+(?:systems|models|entries|teams|agents|submissions|competitors|llms)\b")),
]
# Rules that apply only under some top-level paths.
SCOPED_RULES: List[Tuple[str, Tuple[str, ...], "re.Pattern[str]"]] = [
    ("benchmark name in runtime code or the host package", ("tools/lk/", "agent/"),
     re.compile(r"(?i)longevity[\s_-]*bench|aging[\s_-]*agent[\s_-]*bench")),
]
# The same names spelled in pieces, in the same places: string literals joined by + or by adjacency, regex escapes and
# character classes between the letters ("Longevity" + "Bench", r"longevity[\s_-]*bench", "aging" "agent" "bench").
# Checked on a squeezed copy of the file (escapes and classes blanked, then everything but letters and digits dropped).
SPLIT_NAME = ("benchmark name spelled in pieces in runtime code or the host package", ("tools/lk/", "agent/"),
              re.compile(r"longevitybench|agingagentbench"))
# (a bracket holding a quote is a list such as ["Longevity", "Bench"], not a character class; a string prefix r, b, u, f
# before a quote is dropped, so r"Longev" r"ity" joins)
_REGEX_NOISE = re.compile(r"\\[sSwWdDbB]|\[[^\]\n\"']{0,40}\]|\{\d*,?\d*\}|\(\?[:!=<]*|(?<![A-Za-z0-9_])[rRbBuUfF]{1,2}(?=[\"'])")
_DEREGEX = (re.compile(r"\\[sS][*+?]?"), re.compile(r"\\(.)"))
# Cheap whole-file tests: a rule runs on a file's lines only when the file holds one of these strings (casefolded).
PREFILTER: Dict[str, Tuple[str, ...]] = {
    "benchmark score": ("bench", "基准", "LB"),
    "score wording": ("correct", "right", "answered", "exam", "quiz", "held", "test question"),
    "ranking wording": ("leader", "排行", "打榜", "榜单", "排名第", "名列第", "placed", "rank", "came", "finished",
                        "out of", "among"),
    "option-letter set": (')"', ")'", '."', ".'", ':"', ":'"),
    "answer-choices wording": ("answer", "choices", "option", "选项", "pick", "choose", "select", "band"),
    "option-skip set": ("option",),
    "codebook wording": ("pres", "rdg", "pulse", "kg/m**2", "codebook"),
    "abstain wording": ("unsure", "not sure", "undecided", "distinguished", "told apart", "insufficient", "decide", "either"),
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
LONG_LINE, WINDOW = 2000, 400
_PREFILTER_KEYS = {k for keys in PREFILTER.values() for k in keys}
_KEY_RE = {k: re.compile(re.escape(k) if k.isupper() else "(?i)" + re.escape(k)) for k in _PREFILTER_KEYS}
# Known findings in files another change is rewriting (the fixes of the v1 reviews). They are reported as pending
# and do not fail the run; remove an entry once its file is clean (the guard reports stale entries).
PENDING: Set[Tuple[str, str]] = set()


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
    """(file, line, rule) for every rule that matches a line. Every rule has prefilter keys: a rule is tried only on the
    lines that hold one of its keys (found once per file), so large data files cost little."""
    out: List[Tuple[str, int, str]] = []
    for path in scanned_files(root):
        text = read_text(path)
        if text is None:
            continue
        rel = path.relative_to(root).as_posix()
        scoped = [(what, rule) for what, prefixes, rule in SCOPED_RULES if rel.startswith(prefixes)]
        lines = text.splitlines(keepends=True)
        starts: List[int] = []
        offset = 0
        for line in lines:
            starts.append(offset)
            offset += len(line)
        lines = [line.rstrip("\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029") for line in lines]
        # line numbers (1-based) holding each key; an all-capitals key (LB) is matched case-sensitively
        folded = text.casefold()
        aligned = len(folded) == len(text)  # casefold kept every offset (almost always), so str.find positions map back
        at: Dict[str, List[int]] = {}  # offsets of each key in the text
        for key in _PREFILTER_KEYS:
            hay = text if key.isupper() else folded
            if key not in hay:
                continue
            if key.isupper() or aligned:
                found, pos = [], hay.find(key)
                while pos >= 0:
                    found.append(pos)
                    pos = hay.find(key, pos + 1)
            else:
                found = [m.start() for m in _KEY_RE[key].finditer(text)]
            at[key] = found
        rules = [(what, rule) for what, rule in RULES + scoped if any(k in at for k in PREFILTER[what])]
        hits: Set[Tuple[int, str]] = set()
        for what, rule in rules:
            tried: Set[Tuple[int, int]] = set()
            for pos in sorted(p for k in PREFILTER[what] for p in at.get(k, ())):
                number = bisect.bisect_right(starts, pos)
                if (number, what) in hits:
                    continue
                line = lines[number - 1]
                lo = 0
                if len(line) > LONG_LINE:
                    # a very long line (a one-line data file): only the stretch around the key; every rule spans less
                    lo = max(0, pos - starts[number - 1] - WINDOW)
                    line = line[lo:pos - starts[number - 1] + WINDOW]
                if (number, lo) in tried:
                    continue
                tried.add((number, lo))
                # also the line read as regex source (escaped spaces and punctuation: 60\s*sec\.\s*pulse)
                if rule.search(line) or ("\\" in line and rule.search(_DEREGEX[1].sub(r"\1", _DEREGEX[0].sub(" ", line)))):
                    hits.add((number, what))
        what, prefixes, rule = SPLIT_NAME
        if rel.startswith(prefixes):
            blanked = _REGEX_NOISE.sub(lambda m: " " * len(m.group()), text)
            kept = [i for i, c in enumerate(blanked) if c.isalnum()]
            squeezed = "".join(blanked[i] for i in kept).casefold()
            for m in rule.finditer(squeezed):
                hits.add((bisect.bisect_right(starts, kept[m.start()]), what))
        order = [w for w, _ in RULES + scoped] + [SPLIT_NAME[0]]
        out.extend((rel, number, what) for number, what in sorted(hits, key=lambda h: (h[0], order.index(h[1]))))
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


# --- test individuals (every id key of the exclusion list) ---------------------------------------------------------

ALLOWED_INDIVIDUALS = ("tests/reference_repro/",)
# A GEO series is a data set, not a person: naming a test series in docs/ (how the exclusion was checked) is reported
# apart and does not fail the run; anywhere else it does.
ALLOWED_SERIES = ("docs/",)
# Keys of the exclusion list and the kind of id each holds. Every key must be here or in NOT_IDS; a key in neither is
# reported, so a new kind of id cannot be skipped silently.
ID_KEYS = {"nhanes_seqn": "seqn", "geo_gsm": "gsm", "geo_series": "gse", "gtex_donors": "gtex",
           "gtex_samples": "gtex_sample", "olink_sample_ids": "olink"}
NOT_IDS = {"note": "free text", "nhanes_cycles_excluded": "survey cycles, not people",
           "opengenes_genes": "gene symbols, not people (the database holding them is held out instead)"}
_GSM = re.compile(r"\bGSM\d{3,}\b")
_GSE = re.compile(r"\bGSE\d{3,}\b")
_GTEX = re.compile(r"\bGTEX-[0-9A-Z]{4,6}(?![0-9A-Za-z])")
_GTEX_SAMPLE = re.compile(r"\bGTEX-[0-9A-Z]{4,6}(?:-[0-9A-Z]+){2,}")
_GTEX_ANY = re.compile(_GTEX.pattern, re.I)
_GTEX_SAMPLE_ANY = re.compile(_GTEX_SAMPLE.pattern, re.I)
_SEQN = re.compile(r"(?i)\bseqns?\b[\"'`]?\s*(?:[:=#]|no\.?|number|row|号|为|是)?\s*[\"'`]?\s*"
                   r"(\d{1,6}(?:\s*(?:,|、|/|;|和|与|及|\band\b|\bor\b|-)\s*\d{1,6})*)")
_SPLIT_NUM = re.compile(r"\d{1,6}")
_TABLE = (".csv", ".tsv", ".txt")
_JSON = (".json", ".jsonl")


def _id_hash(kind: str, value: str) -> str:
    return hashlib.sha256(f"{kind}:{value}".encode("utf-8")).hexdigest()


def exclusion_list_path(home: Path) -> Path:
    return home / "longevity-bench-eval" / "splits" / "longevitybench_test_individuals.json"


def _shape(value: str) -> str:
    """A regex for ids written like this one (same length; upper, lower, digit, punctuation in place)."""
    return "".join("[A-Z]" if c.isascii() and c.isupper() else "[a-z]" if c.isascii() and c.islower()
                   else r"\d" if c.isdigit() else re.escape(c) for c in value)


def exclusion_hashes(path: Path) -> Dict[str, object]:
    """Hashes of the listed ids by kind, the Olink id shapes as a regex, and keys that are not known; the ids
    themselves are not kept."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    donors = {str(x).upper() for x in raw.get("gtex_donors") or []}
    donors |= {"-".join(str(x).upper().split("-")[:2]) for x in raw.get("gtex_samples") or []}
    olink = [str(x) for x in raw.get("olink_sample_ids") or []]
    shapes = sorted({_shape(x) for x in olink if x})
    return {
        "seqn": {_id_hash("seqn", str(int(x))) for x in raw.get("nhanes_seqn") or []},
        "gsm": {_id_hash("gsm", str(x).upper()) for x in raw.get("geo_gsm") or []},
        "gse": {_id_hash("gse", str(x).upper()) for x in raw.get("geo_series") or []},
        "gtex": {_id_hash("gtex", d) for d in donors},
        "gtex_sample": {_id_hash("gtex_sample", str(x).upper()) for x in raw.get("gtex_samples") or []},
        "olink": {_id_hash("olink", x) for x in olink},
        "olink_shape": re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(shapes) + r")(?![A-Za-z0-9_])") if shapes else None,
        "unknown_keys": sorted(k for k in raw if k not in ID_KEYS and k not in NOT_IDS),
    }


def _numbers(value) -> Iterator[str]:
    """Whole numbers in a JSON value (an int, a numeric string, or a list / dict of them; dict keys count too)."""
    if isinstance(value, bool):
        return
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
        yield str(int(value))
    elif isinstance(value, str) and re.fullmatch(r"\s*\d+(?:\.0+)?\s*", value):
        yield str(int(float(value)))
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _numbers(v)
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _numbers(k)
            yield from _numbers(v)


def _json_seqns(value) -> Iterator[str]:
    """SEQNs in parsed JSON: values under a key that names seqn, and split-orient tables with a seqn column."""
    if isinstance(value, dict):
        cols = value.get("columns")
        if isinstance(cols, list) and isinstance(value.get("data"), list):
            idx = [i for i, c in enumerate(cols) if "seqn" in str(c).casefold()]
            for row in value["data"]:
                if isinstance(row, list):
                    for i in idx:
                        if i < len(row):
                            yield from _numbers(row[i])
        for k, v in value.items():
            if "seqn" in str(k).casefold():
                yield from _numbers(v)
            else:
                yield from _json_seqns(v)
    elif isinstance(value, list):
        for v in value:
            yield from _json_seqns(v)


def _line_of(lines: List[str], number: str) -> int:
    pattern = re.compile(r"(?<![\d.])" + number + r"(?![\d])")
    return next((i for i, line in enumerate(lines, 1) if pattern.search(line)), 0)


def _candidates(rel: str, text: str, olink_shape: Optional["re.Pattern[str]"] = None) -> Iterator[Tuple[int, str, str]]:
    """(where, kind, id) for every id-shaped token in the text. `where` is a character offset (>= 0) for a token in the
    text, or -line for a value read from a table or JSON (-0 when a JSON value's line is not found)."""
    if "GSM" in text:
        for m in _GSM.finditer(text):
            yield m.start(), "gsm", m.group(0).upper()
    if "GSE" in text:
        for m in _GSE.finditer(text):
            yield m.start(), "gse", m.group(0).upper()
    if "GTEX" in text.upper():
        for m in _GTEX_ANY.finditer(text):
            yield m.start(), "gtex", m.group(0).upper()
        for m in _GTEX_SAMPLE_ANY.finditer(text):
            yield m.start(), "gtex_sample", m.group(0).upper()
    if olink_shape is not None:
        for m in olink_shape.finditer(text):
            yield m.start(), "olink", m.group(0)
    if "seqn" not in text.casefold():
        return
    for m in _SEQN.finditer(text):
        for n in _SPLIT_NUM.finditer(m.group(1)):
            yield m.start(1) + n.start(), "seqn", str(int(n.group(0)))
    name = rel[:-3] if rel.endswith(".gz") else rel
    if name.endswith(_TABLE):
        first = text.split("\n", 1)[0]
        delim = "\t" if name.endswith(".tsv") or "\t" in first else ","
        reader = csv.reader(io.StringIO(text), delimiter=delim)
        header = next(reader, [])
        cols = [i for i, h in enumerate(header) if "seqn" in h.strip().strip('"').casefold()]
        for number, row in enumerate(reader, 2):
            for i in cols:
                if i < len(row) and re.fullmatch(r"\s*\d+(?:\.0+)?\s*", row[i]):
                    yield -number, "seqn", str(int(float(row[i])))
    elif name.endswith(_JSON):
        lines = text.splitlines()
        docs = []
        try:
            docs = [json.loads(text)]
        except ValueError:
            for line in lines:  # JSON lines
                try:
                    docs.append(json.loads(line))
                except ValueError:
                    continue
        for doc in docs:
            for n in _json_seqns(doc):
                yield -_line_of(lines, n), "seqn", n


def individuals(root: Path = ROOT, home: Optional[Path] = None) -> Tuple[List[str], List[str], List[str], Optional[int]]:
    """(findings, findings in an allowed place, notes, number of listed ids hashed or None when there is no list)."""
    path = exclusion_list_path(home or Path.home())
    if not path.is_file():
        return [], [], ["no exclusion list on this machine; test-individual check skipped"], None
    listed = exclusion_hashes(path)
    notes = [f"exclusion list key {k!r} is not a known id kind and was not scanned; add it to ID_KEYS or NOT_IDS"
             for k in listed["unknown_keys"]]  # type: ignore[union-attr]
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
            seen: Set[Tuple[int, str, str]] = set()
            for where, kind, value in _candidates(rel, text, listed["olink_shape"]):  # type: ignore[arg-type]
                if _id_hash(kind, value) not in listed[kind]:  # type: ignore[operator]
                    continue
                number = text.count("\n", 0, where) + 1 if where >= 0 else -where
                key = (number, kind, _id_hash(kind, value))
                if key in seen:
                    continue
                seen.add(key)
                where = f"{rel}:{number}" if number else f"{rel} (JSON value)"
                entry = f"{where}: a {kind.upper().replace('_', ' ')} id on the test-individual list"
                ok = rel.startswith(ALLOWED_INDIVIDUALS) or (kind == "gse" and rel.startswith(ALLOWED_SERIES))
                (allowed if ok else findings).append(entry)
    n_ids = sum(len(v) for k, v in listed.items() if k in ID_KEYS.values())  # type: ignore[arg-type]
    return findings, allowed, notes, n_ids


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
                print(f"test-individual ids: {len(ids)} finding(s); {len(ids_allowed)} allowed (people in "
                      f"{', '.join(ALLOWED_INDIVIDUALS)}, test series named in {', '.join(ALLOWED_SERIES)}); "
                      f"{n_ids} listed ids hashed")
                for f in ids:
                    print("  " + f)
        for n in notes:
            print("note: " + n)
    return 1 if found or over or ids else 0


if __name__ == "__main__":
    sys.exit(main())
