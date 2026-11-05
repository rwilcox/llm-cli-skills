"""Filesystem tools."""

from __future__ import annotations

import json
from pathlib import Path


def read_file(path: str) -> str:
    """Read a UTF-8 text file and return its contents.

    Args:
        path: Absolute or relative filesystem path to read.
    """
    return Path(path).expanduser().read_text(encoding="utf-8")


def write_file(path: str, content: str) -> str:
    """Write UTF-8 text to a file, creating parent directories if needed.

    Args:
        path: Absolute or relative filesystem path to write.
        content: Text to write to the file.
    """
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {target}"


def list_directory(path: str = ".") -> str:
    """List entries in a directory as a JSON array of names.

    Args:
        path: Directory to list. Defaults to the current working directory.
    """
    entries = sorted(p.name for p in Path(path).expanduser().iterdir())
    return json.dumps(entries, indent=2)


TOOLS = [read_file, write_file, list_directory]
