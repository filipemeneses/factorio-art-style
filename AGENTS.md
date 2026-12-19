# Agent guide

This repo makes vanilla-style Factorio entities from YAML specs, or from hand-made Blender models
through the add-on in `blender/addon/`. For entity or pipeline work,
start with the [Factorio art skill](.claude/skills/factorio-art/SKILL.md). Load only the workflow
for the requested outcome. Use Create for art changes, Audit for evaluating sprites and Develop
for tooling, tests or calibration. Skip the art workflow for general repo questions.
For a technical check of any mod's sprite definitions, run `tools/lint.py MOD` (see Audit).

## Edit safely

- Most text files are CRLF. Git Bash `sed -i` and some editors write LF: edit through a
  byte-preserving script and check with `file`. Never convert line endings in PNG or GIF files:
  the PNG signature contains CR LF. Git treats them as binary (`.gitattributes`), and
  `tests/test_repo_files.py` fails on any tracked PNG or GIF whose signature or end changed.

## Keep context small

- Search for relevant symbols and headings first. Read the necessary sections and reuse
  unchanged context. Exclude generated files and nested worktrees from broad searches.
- Batch independent checks. Aim for 1,500 tokens of output per command. Keep complete logs
  available and expand around failures, warnings or evidence needed for a decision.
- Summarize passing tests and metric changes. Include failures, skipped checks and uncertainty.
  Use contact sheets for initial comparisons. Preserve required full-size inspections,
  in-game checks and regression tests.
- At a handoff, record the changed paths, decisions, verification and remaining work briefly.
