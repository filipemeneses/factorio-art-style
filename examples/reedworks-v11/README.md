# Reedworks XI

![X on the left and XI on the right at full size](ingame/v10-v11.gif)

Look at the water. X painted it: a lawn-green settling bed, a grey-green pool
with white dashes and a ribbed fall with foam lumps circling under it. XI keeps
X's model and builds the water from [physical water](../../docs/SPEC.md#physical-water).
The pool is transmissive over a pebbled bed, and waves cross it on a loop.
The settling bed is murky olive water with drifting scum. The fall is a streaked
sheet that whitens as it drops and sends rings across the pool.

![X left, XI right. Settling bed, then fall and pool](ingame/details.png)

The [spec](reedworks.yaml) differs from X's only by `surface: physical` on the
pool, the settling bed and the fall. Any `cistern`, `basin`, `cascade` or
`spillway` takes the same key; the [reusable parts](../../docs/REFERENCE.md#water-that-reads-as-water)
show how. Older specs keep their painted water.

## Comparing the result

The test scene lays a patch of vanilla water east of the starved XI, so the
kit's water can be measured beside the game's.

![A starved XI beside vanilla water](ingame/water.png)

At 64 pixels per tile the [water measurements](ingame/water.txt) put vanilla
water at sRGB (17, 116, 132), chroma 26 and 0.022 fine detail, with 1.2% of its
pixels changing from one frame to the next. X's pool measures (51, 92, 82),
chroma 18, 0.089 detail and 58%. XI's pool measures (33, 93, 99), chroma 19,
0.058 detail and 45%, or 0.033 and 26% with the fall stopped. Its pattern stays
correlated over the loop because the bed holds still under the waves; X's flickers.
The settling bed drops from chroma 28 to 20 and reads as water instead of grass.

The rings around the landing point stop with the fall. They sit on a patch of
the pool in the fall's working layer, which carries the pool's waves as well
and runs on the same clock: in game the patch lines up with the pool it covers,
and the starved copy's pool shows only its own waves.

Two things still look off beside vanilla. XI's water moves faster and finer:
its waves fit whole cycles into the 2 s loop, so the slowest travel about a
metre a second, while vanilla's patches only evolve. The settling bed is dark
(median value 0.25), and the top of the fall shows the dark recess
behind it through the thin sheet.

For the whole building, the [game capture](ingame/report.md) puts X at 1.04×
the refinery's fine detail and XI at 1.03×, with chroma +0.7 and +0.2. The
[still audit](score/scorecard.md) passed all seven rules and 17 metric bands,
as X did. At [32 pixels per tile](ingame/gameplay.md) X measures 1.12× and XI
1.11× the refinery. All 40 motion checks passed across [day](ingame/motion.txt),
[night](ingame/night-motion.txt), [gameplay day](ingame/gameplay-motion.txt)
and [gameplay night](ingame/gameplay-night-motion.txt). With no water, the fall
and mist stopped while the leaves and pools kept moving.

[X and XI at night](ingame/v10-v11-night.gif) ·
[At gameplay zoom](ingame/gameplay.gif) ·
[Gameplay at night](ingame/gameplay-night.gif) ·
[Night water measurements](ingame/night-water.txt)

## Running the example

This single-facing 5×5 machine draws 300 kW. It takes 100 water on the
left and delivers 100 purified water on the right every two seconds.
The [test scene](check.lua) checks the recipe, rejects crude oil, starves
a second XI and lays vanilla water east of it. It supplies fluid directly,
so external pipe routing is outside the test.

From the repository root with Blender and Factorio available, run the
commands below. Keep X's mod for the captures.

```sh
python tools/kit.py all examples/reedworks-v11/reedworks.yaml --mod mods/fa-reedworks-v11
python tools/lint.py mods/fa-reedworks-v11
python tools/score.py examples/reedworks-v11/reedworks.yaml --mod mods/fa-reedworks-v11
python -u tools/ingame_shot.py mods/fa-reedworks-v11 --extra-mod mods/fa-reedworks-v10 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks-v10 --entity fa-reedworks-v11 --entity fa-reedworks-v11 --setup examples/reedworks-v11/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v11/build/comparison
python tools/check_motion.py examples/reedworks-v11/reedworks.yaml examples/reedworks-v11/build/comparison --map examples/reedworks-v11/build/motion.png
python tools/measure_water.py examples/reedworks-v11/build/comparison --entity fa-reedworks-v10 --entity fa-reedworks-v11 --region pool -51 40 19 60 --region raw -38 -117 2 -90 --region fall -11 -30 25 27 --tiles vanilla 22.4 -5.3 23.8 -2.4
python tools/compare_frames.py examples/reedworks-v11/build/comparison examples/reedworks-v11/ingame/details.png --slots 3 4 --box -110 -160 60 -75 --box -115 -60 55 100
python -u tools/ingame_shot.py mods/fa-reedworks-v11 --extra-mod mods/fa-reedworks-v10 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks-v10 --entity fa-reedworks-v11 --entity fa-reedworks-v11 --setup examples/reedworks-v11/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v11/build/zoom --zoom 1
```
