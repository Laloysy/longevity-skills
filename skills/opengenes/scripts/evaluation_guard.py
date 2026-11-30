"""Refuse to run a skill that the benchmark being evaluated holds out (the same rule as the `longevity` engine).

With $LONGEVITY_EVAL set, data/benchmarks.json of the library around this skill decides: a skill listed for that
benchmark under `answer_sources` or `held_out_skills` does not run, also when a host calls its script directly with
python instead of through the engine. A benchmark name the file does not list (compared without regard to case,
against `id` and `name`), or no readable file next to the skill (a copy installed on its own), also refuses: an
evaluation must not fall back to running the held-out skill. Without $LONGEVITY_EVAL nothing changes. Messages do
not name the benchmark (runtime output carries no benchmark name).

Canonical copy: tools/skillkit/evaluation_guard.py; every skill whose scripts import it carries a copy, kept identical by
`python3 -m tools.lsk build` and checked by `lsk check` (tools/lsk/vendor.py).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional

ENV = "LONGEVITY_EVAL"
EXIT_HELD_OUT = 4  # the engine's exit code for excluded_for_evaluation


def refusal(skill: str, here: Optional[Path] = None) -> Optional[str]:
    """Why this skill must not run now, or None when it may."""
    given = (os.environ.get(ENV) or "").strip()
    if not given:
        return None
    here = (here or Path(__file__)).resolve()
    listing = next((p / "data" / "benchmarks.json" for p in here.parents if (p / "data" / "benchmarks.json").is_file()), None)
    if listing is None:
        return (f"${ENV} is set and no data/benchmarks.json was found around this skill, so it cannot be "
                f"checked whether {skill} is held out; it does not run in evaluation mode")
    try:
        benchmarks = json.loads(listing.read_text(encoding="utf-8")).get("benchmarks") or []
    except (OSError, ValueError, AttributeError) as exc:
        return f"${ENV} is set and {listing} cannot be read ({exc}); {skill} does not run in evaluation mode"
    wanted = given.casefold()
    for bench in benchmarks:
        if isinstance(bench, dict) and wanted in {str(bench.get("id") or "").casefold(), str(bench.get("name") or "").casefold()}:
            held = set(bench.get("answer_sources") or []) | set(bench.get("held_out_skills") or {})
            return f"{skill} is held out for the benchmark being evaluated" if skill in held else None
    return f"the ${ENV} value is not a benchmark listed in {listing}; {skill} does not run in evaluation mode"


def enforce(skill: str) -> None:
    """Exit with EXIT_HELD_OUT and a message on stderr when `refusal` says no."""
    why = refusal(skill)
    if why:
        sys.stderr.write(f"excluded_for_evaluation: {why}\n")
        raise SystemExit(EXIT_HELD_OUT)
