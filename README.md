# llm-with-skills

The [LLM CLI](https://github.com/simonw/llm) is great for creating command line LLM based workflows. I have a shell script that removes extra characters from my MacOS clipboard using local models, for example.

`llm` is great for prompts and ok for ad-hoc tools; but these require Python code.

In the broader world, Cursor and Claude and other harnesses support [Skills](https://support.claude.com/en/articles/12512176-what-are-skills): markdown files an LLM loads on demand when the need arises.

(The skills format is an open standard, documented at [AgentSkills.io](https://agentskills.io/home))

I want to bring that skill loading to the llm tool.

## Why (TL; DR: Harness Parity)

I want similar abilities no matter what harness I'm using: a frontier model harness or calling a model - or subagent - from a shell script. I don't want to lose abilities if I'm going from one to the other

## Tools exposed to the LLM CLI

This package exposes the following tools, which you can run in your skills:
  * `read_file`
  * `write_file`
  * `list_directory`
  * `list_skills`
  * `read_skill`
  * `execute_skill`
  * `spawn_subagent`
  * `run_gh`

### Skills

Most of these tools are about loading skills, bootstrapping your skill library

### Spawn Subagent

We also have the ability to spawn subagents: the ability to send a narrow part of the overall task into _another_ running copy of the `llm-skills` process. Local model users should **take note**: if running one LLM request at a time makes your machine feel sluggish, two will be worse.

# Using it

## Installation

Run `bin/llm-install-requirements`. This will install the proper libraries (specified in `requirements.txt` into wherever `llm` is installed. (Need because while `llm` provides an `install` command, it does not support the pip standard `-r` flag.

### Different locations of `LLM`

Set the `LLM_BIN` environmental variable like so:

`LLM_BIN=/Library/Frameworks/Python.framework/Versions/3.10/bin/llm`

### Wrapper script

`llm-skills` reads the `.skills` folder in your current directory. You'll want to create a shell script, on your path, to launch it.

Suggested shell script:
`exec env LLM_BIN=/opt/local/Library/Frameworks/Python.framework/Versions/3.10/bin/llm ~/Development/llm_cli_with_skills/bin/llm-skills "$@"`

## Examples

```bash
 $ ls -la .skills/**/*
-rw-r--r--@ 1 rwilcox  staff  544 Nov  4 18:22 .skills/read-requirements/SKILL.md

.skills/read-requirements:
total 8
drwxr-xr-x@ 3 rwilcox  staff   96 Nov  4 18:22 .
drwxr-xr-x@ 3 rwilcox  staff   96 Nov  4 18:22 ..
-rw-r--r--@ 1 rwilcox  staff  544 Nov  4 18:22 SKILL.md

$ bin/llm-skills 'read the requirements of this project'
The project's Python dependencies are:

- llm (version >= 0.26)
- PyYAML (version >= 6.0)
```
## Useful Parameters

`-m` <-- set the model. (Hint: use `llm models` to see it

`bin/llm-skills -m 'gpt-4' 'write me something about the moon using my web search skill'`

## Chat

`--chat` starts a session-only interactive loop with the same tools and skills as one-shot prompts. History lives in memory until you quit (no resume).

```bash
bin/llm-skills --chat
bin/llm-skills --chat -m 'gpt-4' 'read the requirements of this project'
```

Type at the `>>> ` prompt. Exit with `exit`, `quit`, `/exit`, or Ctrl-D. Optional `-s` / `--td` work the same as one-shot.

# Extending `llm-skills`

Tools in `LLM` are defined in Python. `llm-skills` has an easy way to add tools easily.

When `llm-skills` runs it looks for tools defined in `$CWD/.llm-skills/extensions`. See `extensions_example/example_echo/skills.py` for the API.

Load order for extensions is:
  * `$LLM_SKILLS_EXTENSIONS` (like `$PATH`, multiple folders are seperated with the ':' delimiter)
  * `$CWD/.llm-skills/extensions/`
  * `llm-skills`'s `extensions/`
  * Tools builtin to `llm-skills`

Custom extensions can add tools to `llm-skills` and also add folders where skills are loaded.

# LLM Usage Declaration

I've been studying and using LLMs since summer of 2024, both from a foundational limits level, from a day to day user of LLM ecosystem patterns, and how to use LLMs as tools in larger workflows. (In particular see my [earlier work](https://github.com/rwilcox/markdown-annotations) on integrating the `llm` cli into a larger web application.)

With that background knowledge I directed Cursor to write most of this, step by step, reviewing and testing new features as they were generated. I don't consider this vibe-coded, but it's also not _not_ vibe coded.
