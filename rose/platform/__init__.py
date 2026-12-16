"""Everything that differs between operating systems lives in this package."""
from __future__ import annotations

import sys

IS_WIN = sys.platform.startswith("win")

if IS_WIN:
    from . import windows as backend
else:
    from . import linux as backend
