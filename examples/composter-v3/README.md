# Composter V3

[Install 0.3.1](fa-composter_0.3.1.zip) · [Previous version](../composter-v2/fa-composter_0.2.0.zip) · [Side by side](preview/comparison.gif) · [Chipper detail](preview/chipper.gif)

Use one version at a time. The 5×5 footprint, technical names, recipes and soil behavior are unchanged. The comparison shows V2 on the left and V3 on the right using the kit sprite compositor. The close-up enlarges the chipper by 2×.

## Reuse the finish and motion

The [building spec](composter.yaml) selects three independent options in the [part library](../../blender/fakit/organics.py).

- `rotating_straps: true` locks both retaining straps, their raised edges and their bolts to the drum plates. The green bearing hoops stay fixed. [Watch the straps](preview/straps.gif).
- `finish: rust_orange` adds a weathered oxide finish to the rotary drum. The plates carry broad patches of orange, dark pits, narrow scuffs and exposed metal. Their color, roughness and metallic response vary together. Green hoops and fasteners stay separate. Omit this setting for the V2 steel finish.
- `shake: 0.021` sets the vibration scale in metres. The feed shell and grate rock around the fixed shaft. Each piece of wood has a repeatable lift, sideways displacement and tilt. Bark follows its stick. Change `seed` for a different load or set `shake: 0` to keep the cutter spinning without vibration.

The kit flags the cutter shaft as edge-on. Its transverse position exposes the teeth from above. The chipper belongs to the crafting animation so it stops when production stops.

## Rebuild

Use the repository Python environment and Blender 5.x from the repository root. Keep the custom data.lua when regenerating the mod.

~~~sh
python tools/kit.py all examples/composter-v3/composter.yaml --mod mods/composter-v3/fa-composter
python examples/composter-v3/stage.py
python examples/composter-v3/compare.py
python tools/lint.py examples/composter-v3/fa-composter_0.3.1.zip
python tools/score.py examples/composter-v3/composter.yaml --mod mods/composter-v3/fa-composter
blender -b --factory-startup --python-exit-code 1 -P tests/blender_organics.py
~~~

For a live comparison on a machine with a display, stage.py prepares V2 as a temporary comparison entity in build/. The ZIP contains only the V3 mod.

~~~sh
python tools/ingame_shot.py mods/composter-v3/fa-composter --extra-mod examples/composter-v3/build/fa-composter-baseline --compare oil-refinery --compare fa-composter-baseline --entity fa-composter --entity fa-composter --recipe fa-compost-wood --setup examples/composter-v3/check.lua --every 8 --frames 24 --keep-frames --out examples/composter-v3/ingame
python tools/check_motion.py examples/composter-v3/composter.yaml examples/composter-v3/ingame --map examples/composter-v3/ingame/motion.png
~~~
