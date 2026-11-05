"""Load Cursor/Claude-style skills from ``$CWD/.skills``.

Expected layout::

    .skills/
      some-skill/
        SKILL.md   # YAML frontmatter + markdown body
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)


def skills_root() -> Path:
    """Skills directory for the current working directory."""
    return Path.cwd() / ".skills"


def _skill_dirs(root: Path | None = None) -> list[Path]:
    root = root or skills_root()
    if not root.is_dir():
        return []
    return sorted(
        path
        for path in root.iterdir()
        if path.is_dir() and (path / "SKILL.md").is_file()
    )


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Extract YAML frontmatter from a SKILL.md document.

    Returns an empty dict if no frontmatter block is present.
    """
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}
    data = yaml.safe_load(match.group(1))
    return data if isinstance(data, dict) else {}


def _frontmatter_only(text: str) -> str:
    """Return the raw YAML frontmatter block (without surrounding ---), or ''."""
    match = FRONTMATTER_RE.match(text)
    return match.group(1).strip() if match else ""


def discover_skills(root: Path | None = None) -> list[dict[str, Any]]:
    """Return frontmatter metadata for each skill under ``.skills``.

    Each entry includes at least ``id`` (directory name). ``name`` /
    ``description`` come from frontmatter when present. The markdown body is
    never included.
    """
    root = root or skills_root()
    skills: list[dict[str, Any]] = []
    for skill_dir in _skill_dirs(root):
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        meta = parse_frontmatter(text)
        entry: dict[str, Any] = {
            "id": skill_dir.name,
            "name": meta.get("name", skill_dir.name),
            "description": meta.get("description", ""),
        }
        # Preserve any other frontmatter keys without the body.
        for key, value in meta.items():
            if key not in entry:
                entry[key] = value
        skills.append(entry)
    return skills


def resolve_skill_path(skill: str, root: Path | None = None) -> Path:
    """Resolve a skill id or frontmatter name to its SKILL.md path."""
    root = root or skills_root()
    if not root.is_dir():
        raise FileNotFoundError(f"Skills directory not found: {root}")

    by_id = root / skill / "SKILL.md"
    if by_id.is_file():
        return by_id

    for skill_dir in _skill_dirs(root):
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        meta = parse_frontmatter(text)
        if meta.get("name") == skill:
            return skill_dir / "SKILL.md"

    raise FileNotFoundError(
        f"Skill not found: {skill!r} (looked under {root})"
    )


def list_skills_payload(root: Path | None = None) -> str:
    """JSON list of skill frontmatter (no markdown bodies)."""
    return json.dumps(discover_skills(root), indent=2, default=str)


_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+._-]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "hey",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "use",
        "when",
        "with",
        "you",
        "your",
    }
)


def _tokens(text: str) -> set[str]:
    return {
        tok
        for tok in _TOKEN_RE.findall(text.lower())
        if tok not in _STOPWORDS and len(tok) > 2
    }


def match_skills(prompt: str, root: Path | None = None) -> list[dict[str, Any]]:
    """Return skills whose name/description overlap the user prompt.

    Used to auto-attach likely skills so weaker tool-calling models still get
    the instructions without needing a perfect multi-step tool chain.
    """
    prompt_tokens = _tokens(prompt)
    if not prompt_tokens:
        return []

    matched: list[dict[str, Any]] = []
    for skill in discover_skills(root):
        haystack = " ".join(
            str(skill.get(key) or "")
            for key in ("id", "name", "description")
        )
        skill_tokens = _tokens(haystack)
        if prompt_tokens & skill_tokens:
            matched.append(skill)
    return matched


def catalog_for_prompt(root: Path | None = None) -> str:
    """Compact skill catalog (id + description) for the system prompt."""
    skills = discover_skills(root)
    if not skills:
        return "No skills are installed under .skills/."
    lines = []
    for skill in skills:
        lines.append(
            f"- {skill['id']}: {skill.get('description') or '(no description)'}"
        )
    return "\n".join(lines)


def read_skill_text(skill: str, root: Path | None = None) -> str:
    """Return the full SKILL.md contents (frontmatter + body)."""
    return resolve_skill_path(skill, root).read_text(encoding="utf-8")


def skill_body(text: str) -> str:
    """Return the markdown body of a SKILL.md, without YAML frontmatter."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return text.strip()
    return text[match.end() :].strip()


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


def read_skill_frontmatter_yaml(skill: str, root: Path | None = None) -> str:
    """Return only the YAML frontmatter for a skill (no body)."""
    text = resolve_skill_path(skill, root).read_text(encoding="utf-8")
    fm = _frontmatter_only(text)
    if not fm:
        raise ValueError(f"Skill {skill!r} has no YAML frontmatter")
    return fm
