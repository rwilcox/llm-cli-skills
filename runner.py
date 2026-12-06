#!/usr/bin/env python3
"""LLM CLI runner that exposes custom tools via llm's Python tool chain.

The plain `model.prompt(..., tools=...)` call only returns tool-call requests;
you must execute them and loop yourself. `model.chain(...)` (and
`conversation.chain(...)`) is the infrastructure that runs that loop: detect
tool calls, execute tools, feed results back, repeat until the model stops.

Skills are not a native llm concept — only tools are. This runner exposes
skill discovery/loading as tools that read Cursor/Claude-style SKILL.md
files from ``$CWD/.skills``, and auto-attaches matching skill instructions
into the system prompt so weaker models still follow them.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

import llm

from lib.extensions import all_tools, load_extensions
from lib.skills import catalog_for_prompt, discover_skills, match_skills
from lib.tools.skill_tools import execute_skill_payload

SKILLS_SYSTEM = """\
You have Cursor/Claude-style skills available.

Available skills (id: description):
{catalog}

Available callable tools include: {tool_names}.
Skill ids are NOT tool names.

Skill workflow:
1. If a skill below is already attached under ACTIVE SKILL INSTRUCTIONS, follow
   it immediately — call the real tools it names (e.g. read_file) before answering.
2. Otherwise call list_skills / execute_skill when a skill applies.
3. Never invent file contents. If a skill says to read a file, call read_file.
4. Use read_skill only to inspect a skill without executing it.
5. Use spawn_subagent only to delegate a focused subtask to a nested
   llm-skills process; prefer local tools when that is enough.
6. Never print JSON tool calls like {{"name": "...", "parameters": {{}}}}.
   Use the provider's native tool/function calling interface only.
"""

# How many times to nudge the model if it emits plaintext fake tool JSON.
MAX_FAKE_TOOL_RECOVERIES = 2


# True while a TTY "WORKING..." spinner line is open on stderr.
_working_active = False


def show_working() -> None:
    """Immediate feedback while a local model thinks before first output."""
    global _working_active
    if sys.stderr.isatty():
        print("WORKING...", end="", flush=True, file=sys.stderr)
        _working_active = True
    else:
        print("WORKING...", flush=True, file=sys.stderr)
        _working_active = False


def clear_working() -> None:
    """Clear the in-place WORKING... line if one is showing."""
    global _working_active
    if _working_active:
        print("\r\033[2K", end="", flush=True, file=sys.stderr)
        _working_active = False


def make_after_call(show_tools: bool):
    """Clear WORKING around tool output; re-show it while the model thinks again."""

    def after_call(
        tool: llm.Tool, tool_call: llm.ToolCall, tool_result: llm.ToolResult
    ) -> None:
        clear_working()
        if show_tools:
            name = tool.name if tool is not None else tool_call.name
            print(
                f"\n[tool] {name}({tool_call.arguments}) -> {tool_result.output!r}\n",
                file=sys.stderr,
            )
        # Tool finished; model may think again before the next streamed token.
        show_working()

    return after_call


def tool_names() -> list[str]:
    return [t.__name__ for t in all_tools()]


def skill_ids() -> set[str]:
    ids: set[str] = set()
    for skill in discover_skills():
        ids.add(skill["id"])
        name = skill.get("name")
        if name:
            ids.add(str(name))
    return ids


def compose_system(user_system: str | None, prompt: str) -> str:
    parts = [
        SKILLS_SYSTEM.format(
            catalog=catalog_for_prompt(),
            tool_names=", ".join(tool_names()),
        )
    ]

    matched = match_skills(prompt)
    if matched:
        parts.append(
            "ACTIVE SKILL INSTRUCTIONS (auto-attached because they match "
            "the user request — follow these now; skills are not tools):"
        )
        for skill in matched:
            parts.append(execute_skill_payload(skill["id"]))

    if user_system:
        parts.append(user_system)
    return "\n\n".join(parts)


def parse_plaintext_tool_call(text: str) -> dict[str, Any] | None:
    """Detect when the model prints a tool call as JSON instead of calling tools."""
    stripped = (text or "").strip()
    if not stripped.startswith("{") or not stripped.endswith("}"):
        return None
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "name" not in data:
        return None
    if "parameters" not in data and "arguments" not in data:
        return None
    return data


def recovery_prompt(fake: dict[str, Any]) -> str:
    name = str(fake.get("name") or "")
    params = fake.get("parameters", fake.get("arguments", {}))
    known_tools = set(tool_names())
    if name in skill_ids():
        return (
            f"`{name}` is a skill id, not a callable tool. "
            "Do not print JSON. Follow the active skill instructions by calling "
            "real tools from your tool list (for example read_file), then answer "
            "the user."
        )
    if name in known_tools:
        return (
            f"You printed a JSON tool call for `{name}` instead of using native "
            f"tool calling. Call the `{name}` tool properly"
            + (f" with arguments {params!r}" if params else "")
            + ", then continue. Do not print JSON."
        )
    return (
        f"You printed invalid tool JSON for `{name}`. That is not how tools work "
        "here. Use native tool calling with a real tool name "
        f"({', '.join(tool_names())}), then answer. Do not print JSON."
    )


EXIT_COMMANDS = frozenset({"exit", "quit", "/exit", "/quit"})


def stream_chain(chain: Any) -> str:
    show_working()
    chunks: list[str] = []
    try:
        for chunk in chain:
            clear_working()
            chunks.append(chunk)
            print(chunk, end="", flush=True)
    finally:
        clear_working()
    print()
    return "".join(chunks)


def run_turn(
    conversation: Any,
    prompt: str,
    system: str | None,
    show_tools: bool,
) -> str:
    """Run one user turn on an existing conversation, including fake-tool recovery."""
    matched = match_skills(prompt)
    if show_tools and matched:
        ids = ", ".join(s["id"] for s in matched)
        print(f"[skills] auto-attached: {ids}\n", file=sys.stderr)

    text = stream_chain(
        conversation.chain(
            prompt,
            system=compose_system(system, prompt),
            chain_limit=0,  # unlimited tool rounds
        )
    )

    # Weak local models sometimes emit {"name":"skill-or-tool","parameters":{}}
    # as plain text. Nudge them to use native tool calling and continue.
    for attempt in range(MAX_FAKE_TOOL_RECOVERIES):
        fake = parse_plaintext_tool_call(text)
        if fake is None:
            break
        if show_tools:
            print(
                f"\n[recover] plaintext tool JSON detected "
                f"(attempt {attempt + 1}): {fake!r}\n",
                file=sys.stderr,
            )
        text = stream_chain(
            conversation.chain(
                recovery_prompt(fake),
                chain_limit=0,
            )
        )

    return text


def make_conversation(model_id: str | None, show_tools: bool) -> Any:
    # get_default_model() returns a model id string; get_model() returns the Model.
    model = llm.get_model(model_id)
    return model.conversation(
        tools=all_tools(),
        after_call=make_after_call(show_tools),
    )


def run(prompt: str, model_id: str | None, system: str | None, show_tools: bool) -> int:
    conversation = make_conversation(model_id, show_tools)
    run_turn(conversation, prompt, system, show_tools)
    return 0


def chat(
    initial_prompt: str | None,
    model_id: str | None,
    system: str | None,
    show_tools: bool,
) -> int:
    """Session-only interactive chat. History is dropped on exit."""
    model = llm.get_model(model_id)
    conversation = model.conversation(
        tools=all_tools(),
        after_call=make_after_call(show_tools),
    )
    model_label = getattr(model, "model_id", None) or str(model)
    print(
        f"llm-skills chat ({model_label}). Type exit / quit / Ctrl-D to leave.",
        file=sys.stderr,
    )

    if initial_prompt:
        run_turn(conversation, initial_prompt, system, show_tools)

    while True:
        try:
            line = input(">>> ")
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            break

        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        run_turn(conversation, text, system, show_tools)

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run an llm prompt with custom tools attached via chain().",
    )
    parser.add_argument("prompt", nargs="?", help="Prompt to send to the model")
    parser.add_argument(
        "-m",
        "--model",
        help="Model id (defaults to llm's configured default model)",
    )
    parser.add_argument("-s", "--system", help="Optional system prompt")
    parser.add_argument(
        "--chat",
        action="store_true",
        help="Enter session-only interactive chat (optional prompt seeds the first turn)",
    )
    parser.add_argument(
        "--td",
        "--tools-debug",
        dest="show_tools",
        action="store_true",
        help="Print tool calls and results to stderr",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List registered custom tools and exit",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    load_extensions()

    if args.list_tools:
        for tool in all_tools():
            name = tool.__name__
            doc = (tool.__doc__ or "").strip().splitlines()[0] if tool.__doc__ else ""
            print(f"{name}: {doc}")
        return 0

    if args.chat:
        return chat(
            initial_prompt=args.prompt,
            model_id=args.model,
            system=args.system,
            show_tools=args.show_tools,
        )

    if not args.prompt:
        parser.error("prompt is required unless --chat or --list-tools is set")

    return run(
        prompt=args.prompt,
        model_id=args.model,
        system=args.system,
        show_tools=args.show_tools,
    )


if __name__ == "__main__":
    raise SystemExit(main())
