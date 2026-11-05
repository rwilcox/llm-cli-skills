"""Subagent spawning tool."""

from __future__ import annotations

from lib.subagent import spawn_subagent_process


def spawn_subagent(prompt: str, model: str = "") -> str:
    """Spawn a nested llm-skills agent to handle a focused subtask.

    Runs ``bin/llm-skills`` as a subprocess with the given prompt and returns
    its final text output. Use for delegated work that benefits from a fresh
    context. Nesting is depth-limited (see LLM_SKILLS_MAX_DEPTH).

    Args:
        prompt: Self-contained instructions for the subagent.
        model: Optional model id for the child (empty = child's default).
    """
    return spawn_subagent_process(prompt, model=model or None)


TOOLS = [spawn_subagent]
