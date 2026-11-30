#!/usr/bin/env python3
"""Is a change real, and could one person see an intervention's effect at all? (coach entry, kept for old commands)

The arithmetic now lives in the engine, tools/lk/noise.py, which was ported unchanged from this script
(longevity-coach-skill commit 3c2f6fb) and runs the coach's original tests (tools/tests/test_lk_noise.py).
This file only forwards, so old commands keep working and there is one implementation:

  noise.py change  --marker 收缩压 --before 138 141 135 --after 131 129 128 [--gap-days 30]   = longevity change ...
  noise.py trend   --marker 空腹血糖 --series 2023-09-01:4.6 2024-09-03:5.0 2025-09-02:5.3      = longevity trend ...
  noise.py plan    --marker 收缩压 [--intervention 减盐] [--baseline 138 --unit mmHg] [--repeats 14]
  noise.py predict --marker 收缩压 --intervention 减盐 --baseline 138 --unit mmHg --repeats 14 [--personal 138:131:14]
  noise.py markers

Order of lookup: the engine in the repository this skill lives in (four levels up), else the installed `longevity`
package (longevity_kit), else the `longevity` command on PATH. Output is the engine's JSON, unchanged.
"""
from __future__ import annotations

import importlib
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

REPO = Path(__file__).resolve().parents[5] if len(Path(__file__).resolve().parents) > 5 else None


def _engine():
    if REPO is not None and (REPO / "tools" / "lk" / "noise.py").is_file():
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        return importlib.import_module("tools.lk.noise")
    try:
        return importlib.import_module("longevity_kit.noise")
    except ImportError:
        return None


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    engine = _engine()
    if engine is not None:
        return engine.main(args)
    command = shutil.which("longevity")
    if command:
        return subprocess.call([command, *args])
    sys.exit("the longevity engine was not found: run from the longevity-skills repository or install it with "
             "`uv tool install git+https://github.com/zwbao/longevity-skills`")


if __name__ == "__main__":
    sys.exit(main())
