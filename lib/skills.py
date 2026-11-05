"""Load Cursor/Claude-style skills from one or more skill roots.

This module is the skill *library* loader: roots, frontmatter, discovery, and
path resolution. Tool callables and their response framing live in
``lib.tools.skill_tools``.

Default root is ``$CWD/.skills``. Extra roots can be registered via
``add_skill_root()`` (used by extension modules and ``LLM_SKILLS_DIRS``).

Expected layout per root::

    <root>/
      some-skill/
        SKILL.md   # YAML frontmatter + markdown body
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)

_extra_roots: list[Path] = []


def skills_root() -> Path:
    """Primary skills directory for the current working directory."""
    return Path.cwd() / ".skills"


def add_skill_root(path: Path | str) -> None:
    """Register an additional directory of ``skill-id/SKILL.md`` trees."""
    root = Path(path).expanduser()
    try:
        root = root.resolve()
    except OSError:
        pass
    if root not in _extra_roots:
        _extra_roots.append(root)


def skill_roots() -> list[Path]:
    """All skill roots: ``$CWD/.skills`` first, then registered extras."""
    roots: list[Path] = []
    seen: set[Path] = set()
    for root in [skills_root(), *_extra_roots]:
        try:
            resolved = root.resolve()
        except OSError:
            resolved = root
        if resolved in seen:
            continue
        seen.add(resolved)
        roots.append(resolved)
    return roots


def _skill_dirs(root: Path) -> list[Path]:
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


def skill_body(text: str) -> str:
    """Return the markdown body of a SKILL.md, without YAML frontmatter."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return text.strip()
    return text[match.end() :].strip()


def frontmatter_yaml(text: str) -> str:
    """Return the raw YAML frontmatter block (without surrounding ---), or ''."""
    match = FRONTMATTER_RE.match(text)
    return match.group(1).strip() if match else ""


def discover_skills(root: Path | None = None) -> list[dict[str, Any]]:
    """Return frontmatter metadata for each skill under configured roots.

    Each entry includes at least ``id`` (directory name) and ``root``. ``name`` /
    ``description`` come from frontmatter when present. The markdown body is
    never included. If the same skill id appears in multiple roots, the first
    root in ``skill_roots()`` wins.
    """
    roots = [root] if root is not None else skill_roots()
    skills: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for current_root in roots:
        for skill_dir in _skill_dirs(current_root):
            if skill_dir.name in seen_ids:
                continue
            text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
            meta = parse_frontmatter(text)
            entry: dict[str, Any] = {
                "id": skill_dir.name,
                "name": meta.get("name", skill_dir.name),
                "description": meta.get("description", ""),
                "root": str(current_root),
            }
            for key, value in meta.items():
                if key not in entry:
                    entry[key] = value
            skills.append(entry)
            seen_ids.add(skill_dir.name)
    return skills


def resolve_skill_path(skill: str, root: Path | None = None) -> Path:
    """Resolve a skill id or frontmatter name to its SKILL.md path."""
    roots = [root] if root is not None else skill_roots()
    existing_roots = [r for r in roots if r.is_dir()]
    if not existing_roots:
        looked = ", ".join(str(r) for r in roots) or "(none)"
        raise FileNotFoundError(f"No skills directories found (looked in: {looked})")

    for current_root in existing_roots:
        by_id = current_root / skill / "SKILL.md"
        if by_id.is_file():
            return by_id

    for current_root in existing_roots:
        for skill_dir in _skill_dirs(current_root):
            text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
            meta = parse_frontmatter(text)
            if meta.get("name") == skill:
                return skill_dir / "SKILL.md"

    looked = ", ".join(str(r) for r in existing_roots)
    raise FileNotFoundError(f"Skill not found: {skill!r} (looked under {looked})")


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
        return "No skills are installed under the configured skill roots."
    lines = []
    for skill in skills:
        lines.append(
            f"- {skill['id']}: {skill.get('description') or '(no description)'}"
        )
    return "\n".join(lines)
