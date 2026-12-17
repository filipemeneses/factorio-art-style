# Reedworks X

![IX on the left and X on the right at gameplay zoom](ingame/gameplay.gif)

Look for the notch in the roof against the ground and the missing corner
under the solar panels. In IX, even badly cracked concrete kept a straight
outline. X cuts eight pieces from the roof, deck and footing before the
edges are bevelled. Two ivy clusters moved to expose the breaks. Some of
the lower damage is still hidden behind the inlet and planting.

![IX left, X right. Roof, cantilever and footing from top to bottom](ingame/details.png)

The [spec](reedworks.yaml) keeps the full pressure vessel and pipework.
Switching off repeated formwork details on three slabs and thinning the
planting brought the object count from 1,494 to 1,385. At packing time
a separate filter reduces low-contrast grain on the main layers. The
[reusable settings](../../docs/REFERENCE.md#chipped-silhouettes-and-quieter-surfaces)
work independently. Older specs keep their original appearance.

## Comparing the result

At 64 pixels per tile the [game capture](ingame/report.md) puts IX at
0.131 fine detail, X at 0.105 and the refinery at 0.101. The missing
corner is easiest to see against the bare earth just above the handwheel.
The top notch reads as a step in the skyline. The broad faces are quieter,
though the railings still form a dense stripe beside the pressure vessel.

The [still audit](score/scorecard.md) passed all seven rules and 17 metric
bands. The first pass with texture damping at 0.83 softened the metal too
much. At 0.41 the still measures 0.096 fine detail, up from 0.072 on that
first pass. The packer flagged chroma at 14.41 against a general ceiling
of 14. In game, X sits between the refinery and chemical plant at 14.7
compared with 13.9 and 16.7. The planted roof and water give it a cooler
palette than the refinery in the [gameplay comparison](ingame/peers.png).

At [32 pixels per tile](ingame/gameplay.md), X still has about 14% more
fine detail than the refinery (0.226 against 0.198). IX measured 0.268.
All 40 motion checks passed across [day](ingame/motion.txt),
[night](ingame/night-motion.txt), [gameplay day](ingame/gameplay-motion.txt)
and [gameplay night](ingame/gameplay-night-motion.txt). With no water,
the cascade and mist stopped while the leaves and pool kept moving.

[All ten editions](ingame/v1-v2-v3-v4-v5-v6-v7-v8-v9-v10.gif) ·
[IX and X at full size](ingame/v9-v10.gif) ·
[At night](ingame/v9-v10-night.gif) ·
[Gameplay at night](ingame/gameplay-night.gif)

## Running the example

This single-facing 5×5 machine draws 300 kW. It takes 100 water on the
left and delivers 100 purified water on the right every two seconds.
The paired solar panels and sight glasses are decorative.
The [test scene](check.lua) checks the recipe, rejects crude oil and
starves a second X. It supplies fluid directly, so external pipe routing
is outside the test.

From the repository root with Blender and Factorio available, run the
commands below. Keep the earlier example mods for the two captures.
The final command compares three matching crops from the working machines.

```sh
python tools/kit.py all examples/reedworks-v10/reedworks.yaml --mod mods/fa-reedworks-v10
python tools/lint.py mods/fa-reedworks-v10
python tools/score.py examples/reedworks-v10/reedworks.yaml --mod mods/fa-reedworks-v10
python -u tools/ingame_shot.py mods/fa-reedworks-v10 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks-v4 --extra-mod mods/fa-reedworks-v5 --extra-mod mods/fa-reedworks-v6 --extra-mod mods/fa-reedworks-v7 --extra-mod mods/fa-reedworks-v8 --extra-mod mods/fa-reedworks-v9 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v5 --entity fa-reedworks-v6 --entity fa-reedworks-v7 --entity fa-reedworks-v8 --entity fa-reedworks-v9 --entity fa-reedworks-v10 --entity fa-reedworks-v10 --setup examples/reedworks-v10/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v10/build/comparison
python tools/check_motion.py examples/reedworks-v10/reedworks.yaml examples/reedworks-v10/build/comparison --map examples/reedworks-v10/build/motion.png
python tools/compare_highlights.py examples/reedworks-v10/build/comparison --entity fa-reedworks-v9 --entity fa-reedworks-v10 --region header 14 -226 114 -155 --region vessel 62 -143 133 -74 --region vent -140 -168 -110 -115 --region roof -102 -228 -28 -190 --region pump 18 -7 86 44
python tools/compare_highlights.py examples/reedworks-v10/build/comparison --night --entity fa-reedworks-v9 --entity fa-reedworks-v10 --region mist -140 -251 -119 -227 --region roof -14 -262 119 -201 --region rail 65 -93 157 -39 --region deck -145 -140 -84 -85 --region weir -95 -34 -38 23
python -u tools/ingame_shot.py mods/fa-reedworks-v10 --extra-mod mods/fa-reedworks-v9 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks-v9 --entity fa-reedworks-v10 --entity fa-reedworks-v10 --setup examples/reedworks-v10/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v10/build/zoom --zoom 1
python tools/compare_frames.py examples/reedworks-v10/build/comparison examples/reedworks-v10/ingame/details.png --slots 11 12 --box -134 -235 26 -123 --box -182 -95 -22 17 --box -128 35 32 147
```
