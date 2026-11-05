"""Load optional extension modules that contribute tools and skill roots.

Extension modules are ordinary Python files. Each may define any of:

- ``TOOLS``: list of callables (or a single callable)
- ``tools()``: callable returning that list
- ``SKILL_ROOTS``: list of paths to directories of ``skill-id/SKILL.md`` trees
- ``skill_roots()``: callable returning those paths

Discovery order (later tools append; skill ids prefer earlier roots):

1. ``$LLM_SKILLS_EXTENSIONS`` — ``os.pathsep``-separated files or directories
2. ``$CWD/.llm-skills/extensions/``
3. ``<project>/extensions/``

Within a directory, every ``*.py`` file is loaded (except ``__*``), and any
nested ``skills.py`` / ``tools.py`` under one level of subdirectory is loaded
too — so you can keep multiple ``skills.py`` files in different folders.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Iterable

from lib import skills as skills_mod
from lib.tools import CORE_TOOLS

ENV_EXTENSIONS = "LLM_SKILLS_EXTENSIONS"
ENV_SKILL_DIRS = "LLM_SKILLS_DIRS"

_loaded = False
_modules: list[ModuleType] = []
_tools: list[Any] | None = None


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _unique_paths(paths: Iterable[Path]) -> list[Path]:
    seen: set[Path] = set()
    out: list[Path] = []
    for path in paths:
        try:
            resolved = path.expanduser().resolve()
        except OSError:
            resolved = path.expanduser()
        if resolved in seen:
            continue
        seen.add(resolved)
        out.append(resolved)
    return out


def extension_search_paths() -> list[Path]:
    paths: list[Path] = []
    raw = os.environ.get(ENV_EXTENSIONS, "").strip()
    if raw:
        for part in raw.split(os.pathsep):
            part = part.strip()
            if part:
                paths.append(Path(part))
    paths.append(Path.cwd() / ".llm-skills" / "extensions")
    paths.append(project_root() / "extensions")
    return _unique_paths(paths)


def _module_files_in(path: Path) -> list[Path]:
    if path.is_file() and path.suffix == ".py":
        return [path]
    if not path.is_dir():
        return []

    files: list[Path] = []
    for child in sorted(path.iterdir()):
        if child.is_file() and child.suffix == ".py" and not child.name.startswith("_"):
            files.append(child)
        elif child.is_dir() and not child.name.startswith(("_", ".")):
            for name in ("skills.py", "tools.py"):
                candidate = child / name
                if candidate.is_file():
                    files.append(candidate)
    return files


def discover_extension_files() -> list[Path]:
    files: list[Path] = []
    for search in extension_search_paths():
        files.extend(_module_files_in(search))
    return _unique_paths(files)


def _load_module(path: Path) -> ModuleType:
    # Unique module name per path so multiple skills.py files do not collide.
    qual = "llm_skills_ext_" + "_".join(path.resolve().parts[-3:]).replace(".", "_")
    qual = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in qual)
    spec = importlib.util.spec_from_file_location(qual, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load extension: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[qual] = module
    spec.loader.exec_module(module)
    return module


def _iter_tools(module: ModuleType) -> list[Any]:
    if hasattr(module, "tools") and callable(module.tools):
        values = module.tools()
    elif hasattr(module, "TOOLS"):
        values = module.TOOLS
    else:
        return []
    if values is None:
        return []
    if callable(values) and not isinstance(values, type):
        # A single tool function exported as TOOLS by mistake is still ok.
        if getattr(values, "__name__", None) and not isinstance(values, list):
            return [values]
    if not isinstance(values, (list, tuple)):
        return [values]
    return list(values)


def _iter_skill_roots(module: ModuleType) -> list[Path]:
    if hasattr(module, "skill_roots") and callable(module.skill_roots):
        values = module.skill_roots()
    elif hasattr(module, "SKILL_ROOTS"):
        values = module.SKILL_ROOTS
    else:
        return []
    if not values:
        return []
    if not isinstance(values, (list, tuple)):
        values = [values]
    return [Path(v) for v in values]


def _env_skill_dirs() -> list[Path]:
    raw = os.environ.get(ENV_SKILL_DIRS, "").strip()
    if not raw:
        return []
    return [Path(part.strip()) for part in raw.split(os.pathsep) if part.strip()]


def load_extensions(*, force: bool = False) -> list[ModuleType]:
    """Import extension modules once and register their skill roots."""
    global _loaded, _modules, _tools
    if _loaded and not force:
        return _modules

    modules: list[ModuleType] = []
    for path in discover_extension_files():
        try:
            modules.append(_load_module(path))
        except Exception as exc:  # noqa: BLE001 — surface bad plugins, keep going
            print(f"[extensions] failed to load {path}: {exc}", file=sys.stderr)

    for root in _env_skill_dirs():
        skills_mod.add_skill_root(root)

    for module in modules:
        for root in _iter_skill_roots(module):
            skills_mod.add_skill_root(root)

    _modules = modules
    _tools = None
    _loaded = True
    return _modules


def all_tools() -> list[Any]:
    """Core tools plus any TOOLS contributed by extensions."""
    global _tools
    load_extensions()
    if _tools is not None:
        return _tools

    tools: list[Any] = list(CORE_TOOLS)
    seen: set[str] = {t.__name__ for t in tools}
    for module in _modules:
        for tool in _iter_tools(module):
            name = getattr(tool, "__name__", None) or repr(tool)
            if name in seen:
                print(
                    f"[extensions] skipping duplicate tool name {name!r} "
                    f"from {getattr(module, '__file__', module)}",
                    file=sys.stderr,
                )
                continue
            seen.add(name)
            tools.append(tool)
    _tools = tools
    return _tools
