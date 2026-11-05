"""Spawn nested ``bin/llm-skills`` processes as subagents."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

DEPTH_ENV = "LLM_SKILLS_DEPTH"
MAX_DEPTH_ENV = "LLM_SKILLS_MAX_DEPTH"
TIMEOUT_ENV = "LLM_SKILLS_SUBAGENT_TIMEOUT"

DEFAULT_MAX_DEPTH = 2
DEFAULT_TIMEOUT_SECONDS = 120


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def llm_skills_bin() -> Path:
    return project_root() / "bin" / "llm-skills"


def current_depth() -> int:
    raw = os.environ.get(DEPTH_ENV, "0")
    try:
        return max(0, int(raw))
    except ValueError:
        return 0


def max_depth() -> int:
    raw = os.environ.get(MAX_DEPTH_ENV, str(DEFAULT_MAX_DEPTH))
    try:
        return max(0, int(raw))
    except ValueError:
        return DEFAULT_MAX_DEPTH


def timeout_seconds() -> int:
    raw = os.environ.get(TIMEOUT_ENV, str(DEFAULT_TIMEOUT_SECONDS))
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def spawn_subagent_process(prompt: str, model: str | None = None) -> str:
    """Run ``bin/llm-skills`` with ``prompt`` and return its stdout.

    Raises ``RuntimeError`` on depth/timeout/non-zero exit so llm surfaces
    the failure as a tool error back to the model.
    """
    depth = current_depth()
    limit = max_depth()
    if depth >= limit:
        raise RuntimeError(
            f"Subagent depth limit reached ({depth}/{limit}). "
            f"Raise {MAX_DEPTH_ENV} or finish the task without nesting."
        )

    binary = llm_skills_bin()
    if not binary.is_file():
        raise RuntimeError(f"llm-skills launcher not found: {binary}")

    cmd = [str(binary), prompt]
    if model:
        cmd = [str(binary), "-m", model, prompt]

    env = os.environ.copy()
    env[DEPTH_ENV] = str(depth + 1)
    # Keep PYTHONPATH pointed at this project so the child imports lib.*.
    root = str(project_root())
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = root if not existing else f"{root}:{existing}"

    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=env,
            cwd=Path.cwd(),
            timeout=timeout_seconds(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"Subagent timed out after {timeout_seconds()}s"
        ) from exc

    stdout = (completed.stdout or "").strip()
    stderr = (completed.stderr or "").strip()

    if completed.returncode != 0:
        detail = stderr or stdout or f"exit code {completed.returncode}"
        raise RuntimeError(f"Subagent failed: {detail}")

    if stderr:
        # Child tool-debug / skill notices go to stderr; keep a short hint.
        return f"{stdout}\n\n[subagent stderr]\n{stderr}" if stdout else stderr
    return stdout or "(subagent produced no output)"
