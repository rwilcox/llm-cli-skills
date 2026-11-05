"""Tools for discovering and executing Cursor/Claude-style skills.

Skill *loading* (roots, frontmatter, path resolution) lives in ``lib.skills``.
This module is what the model calls, including response framing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lib.skills import (
    discover_skills,
    parse_frontmatter,
    resolve_skill_path,
    skill_body,
)


def list_skills() -> str:
    """List available skills from configured skill roots (frontmatter only).

    Scans each root's ``*/SKILL.md`` and returns JSON objects containing each
    skill's id (directory name), root path, plus YAML frontmatter fields such
    as name and description. Markdown bodies are omitted so you can choose
    which skill to load next.
    """
    return json.dumps(discover_skills(), indent=2, default=str)


def read_skill(skill: str) -> str:
    """Read a skill's raw SKILL.md (frontmatter + body) without executing it.

    Prefer ``execute_skill`` when you intend to follow the skill's
    instructions. Use this for inspection only.

    Args:
        skill: Skill directory name under a skill root, or the frontmatter
            ``name`` field.
    """
    return resolve_skill_path(skill).read_text(encoding="utf-8")


def execute_skill_payload(skill: str, root: Path | None = None) -> str:
    """Load a skill and frame it as instructions the model must follow now."""
    path = resolve_skill_path(skill, root)
    text = path.read_text(encoding="utf-8")
    meta = parse_frontmatter(text)
    name = meta.get("name") or path.parent.name
    description = meta.get("description") or ""
    body = skill_body(text)

    parts = [
        f"Follow the skill instructions below (skill id: {name}).",
        "A skill is markdown guidance — NOT a callable tool.",
        "Do not print JSON. Do not invent a tool named after the skill.",
        "Call real tools from your tool list (for example read_file) as the "
        "instructions require, then answer.",
    ]
    if description:
        parts.append(f"Skill description: {description}")
    parts.append("")
    parts.append("----- BEGIN SKILL INSTRUCTIONS -----")
    parts.append(body)
    parts.append("----- END SKILL INSTRUCTIONS -----")
    return "\n".join(parts)


def execute_skill(skill: str) -> str:
    """Load a skill and begin executing it.

    Returns the skill instructions framed so you must follow them now —
    using your other tools as the skill directs — until the task is done.

    Args:
        skill: Skill directory name under a skill root, or the frontmatter
            ``name`` field.
    """
    return execute_skill_payload(skill)


TOOLS: list[Any] = [list_skills, read_skill, execute_skill]
