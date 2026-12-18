---
name: factorio-art
description: Create or improve vanilla-style Factorio buildings, turrets, vehicles and creatures, audit existing sprites or mods, or develop this repo's Python and Blender tools and scoring calibration.
---

# Factorio art

Start with one workflow. Follow a second only when the task reaches that step.

- [Create](references/create.md) for modeling, animation, rendering, packaging or improving an entity, from a spec or from a hand-made Blender model. Finish a full build with the in-game check and Audit.
- [Audit](references/audit.md) for scoring a PNG, game entity or packed mod, linting a mod's sprite definitions, interpreting flags or comparing sprites. An evaluation alone needs no rebuild.
- [Develop](references/develop.md) for changing or testing the kit, Blender code, loaders, metrics or calibration. Use this for investigating the scorer itself.

For a specific score flag, look up the matching row in [metric fixes](references/metric-fixes.md).

Run commands from the repo root. Use the Python environment from `requirements.txt`
(`.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere). Rendering needs Blender 5.x
(`BLENDER_EXE`), game checks need Factorio 2.x (`FACTORIO_EXE`). Set paths if discovery fails.
Keep Gemini reviews and paint-overs opt-in. They send images externally and need `GEMINI_API_KEY`.
Never commit vanilla sprites, recreations of them or generated `build/` folders.
