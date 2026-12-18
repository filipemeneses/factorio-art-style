# Composter V2

[Install version 0.2.0](fa-composter_0.2.0.zip) or [return to version 0.1.0](../composter/fa-composter_0.1.0.zip).
Use one version at a time. Both packages use the same mod and entity names, recipes, tile, and tree growth logic. Keep the ZIP intact in the Factorio 2.1 mods folder.

[Working comparison](preview/comparison.gif) · [Day](preview/day.png) · [Night](preview/night.png) · [Gameplay zoom](preview/gameplay.png)

The comparison pairs the original on the left with V2 on the right. These are packed sprite previews under the kit lighting. The Windows session had no active display for game screenshots. The [state comparison](preview/states.png) shows a supplied V2 on the left and idle V2 on the right. The headless [Factorio test](ingame/parity.json) verified identical wood processing and a starved control after 480 ticks.

## Reuse the parts

See [the kit reference](../../docs/SPEC.md#rotary-equipment-and-organic-material) for the four independent parts. The [spec](composter.yaml) uses the original layout with a ribbed shell and 48 teeth, cut timber over a transverse cutter, and a separate production-only material stream above an irregular mound. Each load is a visual cue shared by all recipes. The shaft runs across the intake so the teeth show from above. This intentional orientation triggers the kit's generic edge-on warning.

The original [gameplay guide](../composter/README.md) still applies. The [source mod](../../mods/composter-v2/fa-composter/) keeps the original technical name so existing saves can use the new artwork. Avoid forcing regeneration of data.lua.

## Reproduce the comparison

Run from the repository root using the project Python environment. Set FACTORIO_EXE to the installed executable. The helper copies V1 graphics into an ignored test mod and attaches them to a duplicate machine. It uses the same power, recipe and terrain as the new version. Only the production folder goes into the ZIP.

~~~sh
python tools/kit.py all examples/composter-v2/composter.yaml --mod mods/composter-v2/fa-composter
python examples/composter-v2/package_mod.py
python examples/composter-v2/compare_packed.py
python examples/composter-v2/headless.py
python tools/lint.py examples/composter-v2/fa-composter_0.2.0.zip
python tools/score.py examples/composter-v2/composter.yaml --mod mods/composter-v2/fa-composter
blender -b --factory-startup --python-exit-code 1 -P tests/blender_organics.py
~~~

For a live comparison with an active display, run these additional commands.

~~~sh
python examples/composter-v2/baseline.py
python tools/ingame_shot.py mods/composter-v2/fa-composter --extra-mod examples/composter-v2/build/fa-composter-baseline --compare oil-refinery --compare fa-composter-baseline --entity fa-composter --entity fa-composter --recipe fa-compost-wood --setup examples/composter-v2/check.lua --every 8 --frames 24 --keep-frames --out examples/composter-v2/ingame
python tools/check_motion.py examples/composter-v2/composter.yaml examples/composter-v2/ingame --map examples/composter-v2/ingame/motion.png
python tools/compare_frames.py examples/composter-v2/ingame examples/composter-v2/preview/live.gif --slots 2 3 --box -175 -248 224 168
~~~
