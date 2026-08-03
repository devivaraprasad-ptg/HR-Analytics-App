from __future__ import annotations

import sys
from pathlib import Path

try:
    _REPO_ROOT = str(Path(__file__).resolve().parents[2])
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
except IndexError:
    pass

from phase2.jobs.run_local import main

if __name__ == "__main__":
    sys.exit(main())
