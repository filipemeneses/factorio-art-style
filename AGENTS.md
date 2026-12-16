# Agent guide

This repo makes Factorio entities (buildings, turrets, vehicles) in the vanilla art style from a
declarative spec. If you are an LLM agent asked to make or improve one, follow
[`.claude/skills/factorio-art/SKILL.md`](.claude/skills/factorio-art/SKILL.md). It is a plain
Markdown workflow and works in any harness that can run Python, run Blender in the background
and look at PNG files.

* Spec reference: [docs/SPEC.md](docs/SPEC.md)
* Style facts (measured from vanilla): [docs/STYLE_GUIDE.md](docs/STYLE_GUIDE.md)
* How Wube makes and redesigns the art (Friday Facts notes): [docs/FFF_NOTES.md](docs/FFF_NOTES.md)
* Pipeline, options, troubleshooting: [docs/WORKFLOW.md](docs/WORKFLOW.md)

Tools: `tools/kit.py` (spec → model → render → sheets → mod), `tools/ingame_shot.py` (real
game screenshots beside a vanilla peer), `tools/score.py` (scorecard, optional Gemini critique
and blind test), `tools/paintover.py` (optional Gemini paint-over).

Environment: Python venv from `requirements.txt`; Blender 5.x (`BLENDER_EXE` if not on PATH);
Factorio 2.x for the in-game check; `GEMINI_API_KEY` only for the optional Gemini steps.
