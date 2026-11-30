#!/usr/bin/env python3
"""Start the SynergyAge MCP server (`uvx synergy-age-mcp`) unless evaluation mode holds this skill out.

While a benchmark whose answers this database holds is evaluated ($LONGEVITY_EVAL, data/benchmarks.json), the server
does not start: the engine already hides and refuses the skill, and this entry stops a host that starts the server
itself. Extra arguments are passed on to the server.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evaluation_guard  # noqa: E402

SKILL = "synergy-age"
COMMAND = ["uvx", "synergy-age-mcp"]


def main(argv=None) -> int:
    evaluation_guard.enforce(SKILL)
    args = COMMAND + list(sys.argv[1:] if argv is None else argv)
    try:
        os.execvp(args[0], args)
    except OSError as exc:
        sys.stderr.write(f"cannot start {' '.join(COMMAND)}: {exc}\n")
        return 6
    return 0  # not reached


if __name__ == "__main__":
    raise SystemExit(main())
