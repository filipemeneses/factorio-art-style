---
name: factorio-art
description: Create or improve vanilla-style Factorio buildings, turrets, vehicles and creatures, audit existing sprites or mods, or develop this repo's Python and Blender tools and scoring calibration.
---

# Factorio art

Start with one workflow. Follow a second only when the task reaches that step.

- [Create](references/create.md) for modeling, animation, rendering, packaging or improving buildings, turrets or vehicles from a spec. Finish a full build with the in-game check and Audit.
  Specialized targets: [creatures & nests](references/create-creatures.md), [hand-made Blender models](references/create-handmade.md), [concept-to-building notes](references/create-concept-notes.md).
- [Audit](references/audit.md) for scoring a PNG, game entity or packed mod, linting a mod's sprite definitions, interpreting flags or comparing sprites. An evaluation alone needs no rebuild.
- [Develop](references/develop.md) for changing or testing the kit, Blender code, loaders, metrics or calibration. Use this for investigating the scorer itself.

For a specific score flag, look up the matching row in [metric fixes](references/metric-fixes.md).
Links into `docs/` name a section: read just that with `python tools/section.py LINK`, as written.

The bar is vanilla in game. Passing scores and lint do not prove a look: they never caught a pipe
problem. Compare at full size, in every facing, beside a vanilla peer at the same spot, and
measure colour and size claims. Fix causes in the model or the kit: no base-game sprites pasted
over gaps, no features turned off (such as rotation), no gameplay changes to make the art pass.
Say what still looks off.

Run commands from the repo root. Reference commands write `python` as shorthand for the
`requirements.txt` environment (`.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere);
bare `python` may not be on `PATH`. Rendering needs Blender 5.x (`BLENDER_EXE`), game checks need
Factorio 2.x (`FACTORIO_EXE`). Set paths if discovery fails.
Keep Gemini reviews and paint-overs opt-in. They send images externally and need `GEMINI_API_KEY`.
Never commit vanilla sprites, recreations of them or generated `build/` folders.
