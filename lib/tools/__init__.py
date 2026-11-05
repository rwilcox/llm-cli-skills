"""Built-in tools package.

Add a new module under ``lib/tools/`` that defines ``TOOLS = [...]`` and it is
picked up automatically. Loaders and extension discovery live in ``lib/``, not
here.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any


def _collect_core_tools() -> list[Any]:
    tools: list[Any] = []
    seen: set[str] = set()
    package_dir = Path(__file__).parent
    for path in sorted(package_dir.glob("*.py")):
        if path.name.startswith("_"):
            continue
        module = importlib.import_module(f"{__name__}.{path.stem}")
        values = getattr(module, "TOOLS", None) or []
        if not isinstance(values, (list, tuple)):
            values = [values]
        for tool in values:
            name = getattr(tool, "__name__", repr(tool))
            if name in seen:
                continue
            seen.add(name)
            tools.append(tool)
    return tools


CORE_TOOLS: list[Any] = _collect_core_tools()

# Back-compat alias; prefer lib.extensions.all_tools() so extensions are included.
TOOLS = CORE_TOOLS
