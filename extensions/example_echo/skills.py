"""Example extension: extra tool + optional extra skill root.

Copy this folder pattern (or a flat ``*.py`` in ``extensions/``) to add your
own tools / skill libraries without editing ``lib/tools/``.
"""

from __future__ import annotations

from pathlib import Path


def echo(message: str) -> str:
    """Echo a short message back. Demo tool from extensions/example_echo."""
    return message


TOOLS = [echo]

# Point at any directories that contain skill-id/SKILL.md trees:
# SKILL_ROOTS = [Path.home() / ".config" / "my-skills"]
SKILL_ROOTS: list[Path] = []
