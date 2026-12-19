# Agent guide

This repo makes vanilla-style Factorio entities from YAML specs, or from hand-made Blender models
through the add-on in `blender/addon/`. For entity or pipeline work,
start with the [Factorio art skill](.claude/skills/factorio-art/SKILL.md). Load only the workflow
for the requested outcome. Use Create for art changes, Audit for evaluating sprites and Develop
for tooling, tests or calibration. Skip the art workflow for general repo questions.
For a technical check of any mod's sprite definitions, run `tools/lint.py MOD` (see Audit).

## Edit safely

- Most text files are CRLF. Claude Code's Edit tool keeps line endings: use it, not a
  read-replace-write script. Git Bash `sed -i` and some editors write LF: elsewhere edit through
  a byte-preserving script and check with `file`. Never convert line endings in PNG or GIF files
  (Git treats them as binary): `tests/test_repo_files.py` checks their CR LF signature and end.

## Keep steps few and context small

Each step re-reads the whole context, 70k tokens before any work, so the step count costs most.

- Run anything that may pass 2 minutes (renders, `kit.py all` or `verify`, game checks) in the
  background and wait for its completion notice (Codex: one long `wait`). Never sleep and tail
  a log: each poll is a full step.
- Put a script of more than about 5 lines in a scratch file and rerun it there, not in a
  heredoc or `python -c`.
- Search for symbols and headings first and read only those sections (`python tools/section.py
  FILE.md#anchor`). Don't re-read an unchanged file or picture. Exclude generated files and
  nested worktrees from broad searches.
- Batch independent checks. Aim for 1,500 tokens of output per command. Keep complete logs
  available and expand around failures, warnings or evidence needed for a decision.
- Summarize passing tests and metric changes. Include failures, skipped checks and uncertainty.
  Open contact sheets and cards first. Preserve required full-size inspections, in-game checks
  and regression tests.
- At a handoff, record the changed paths, decisions, verification and remaining work briefly.
