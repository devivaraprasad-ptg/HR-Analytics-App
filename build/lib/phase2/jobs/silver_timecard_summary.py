from __future__ import annotations

import sys
from pathlib import Path

try:
    _REPO_ROOT = str(Path(__file__).resolve().parents[2])
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
except IndexError:
    pass

from phase2.jobs._glue_step import invoke_glue_step

if __name__ == "__main__":
    invoke_glue_step("timecard_summary")
