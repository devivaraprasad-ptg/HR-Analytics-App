from __future__ import annotations

import sys
from pathlib import Path

# Local direct execution needs the repo root on sys.path. On Glue the wheel provides the
# packages and the script runs from a shallow temp dir where parents[2] is out of range,
# so tolerate that and skip the bootstrap.
try:
    _REPO_ROOT = str(Path(__file__).resolve().parents[2])
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
except IndexError:
    pass

from phase2.jobs._glue_step import invoke_glue_step

if __name__ == "__main__":
    invoke_glue_step("entity_resolution")
