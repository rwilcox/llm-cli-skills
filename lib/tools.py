"""Custom tools exposed to the LLM runner.

Each public function (or Toolbox method) becomes a callable tool. Docstrings
and type hints are what the model sees as the tool schema.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lib.skills import execute_skill_payload, list_skills_payload, read_skill_text
from lib.subagent import spawn_subagent_process


def get_current_time() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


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


def list_skills() -> str:
    """List available skills from ``$CWD/.skills`` with frontmatter only.

    Scans ``.skills/*/SKILL.md`` and returns JSON objects containing each
    skill's id (directory name) plus YAML frontmatter fields such as name and
    description. Markdown bodies are omitted so you can choose which skill to
    load next.
    """
    return list_skills_payload()


def read_skill(skill: str) -> str:
    """Read a skill's raw SKILL.md (frontmatter + body) without executing it.

    Prefer ``execute_skill`` when you intend to follow the skill's
    instructions. Use this for inspection only.

    Args:
        skill: Skill directory name under ``.skills/``, or the frontmatter
            ``name`` field.
    """
    return read_skill_text(skill)


def execute_skill(skill: str) -> str:
    """Load a skill and begin executing it.

    Returns the skill instructions framed so you must follow them now —
    using your other tools as the skill directs — until the task is done.

    Args:
        skill: Skill directory name under ``.skills/``, or the frontmatter
            ``name`` field.
    """
    return execute_skill_payload(skill)


def spawn_subagent(prompt: str, model: str = "") -> str:
    """Spawn a nested llm-skills agent to handle a focused subtask.

    Runs ``bin/llm-skills`` as a subprocess with the given prompt and returns
    its final text output. Use for delegated work that benefits from a fresgh
    context. Nesting is depth-limited (see LLM_SKILLS_MAX_DEPTH).

    Args:
        prompt: Self-contained instructions for the subagent.
        model: Optional model id for the child (empty = child's default).
    """
    return spawn_subagent_process(prompt, model=model or None)


# Tools passed to llm's chain()/conversation() APIs.
TOOLS: list[Any] = [
    get_current_time,
    read_file,
    write_file,
    list_directory,
    list_skills,
    read_skill,
    execute_skill,
    spawn_subagent,
]
