# Reedworks VII

![VI on the left and VII on the right, captured at 32 pixels per tile](ingame/gameplay.gif)

VII keeps the planted terraces, two pools and pressure vessel from VI. The
reference has a broad, curved highlight across the metal above the vessel.
To make room for it, VII removes the small instrument return, side branch
and drain valve. The remaining header has one uninterrupted arch, two
collars and a buffed upper face. The thinner bypass sits behind it.

A single column of mist curls upward. A moving wave displaces the surface
more as it rises, and a second, faster wave breaks up the edges. The material
fades at the tip. A separate vapor sheet keeps the soft edges away from the
sharp waterfall. See the [reusable controls](../../docs/REFERENCE.md#fine-detail-at-gameplay-zoom)
and the [model](reedworks.yaml).

## In-game comparison

![Oil refinery, chemical plant, VI, VII and an unfed VII](ingame/peers.png)

At [gameplay zoom](ingame/gameplay.md), the fine-detail measure falls from
0.280 to 0.270 across the machine. The visible change is concentrated above
the vessel, where the clear bend replaces the cluster of short pipe segments.
In the [header crop](ingame/gameplay-highlights.txt), pixels above 85% brightness
rise from 1.71% to 6.57%. The corresponding vessel values rise from 2.37% to
8.08%. Whole-machine average brightness stays at 0.35. In the [64 px/tile
capture](ingame/highlights.txt), 2.89% of the header crop reaches 255 in at
least one channel, with no pure white pixels. The glint is strong but straighter
and more uniform than the broken highlight in the reference.

The [still audit](score/scorecard.md) passed 7/7 rules and 17/17 bands against
26 peers. The packer flagged chroma at 14.55 against its general ceiling of 14.
The [in-game report](ingame/report.md) places VII at 14.7 between the refinery
at 13.9 and the chemical plant at 16.9. I kept the bronze finish. The foliage
and railing remain busier than the refinery, and the softer vapor is harder to
see at night.

All ten motion checks passed at both [32](ingame/gameplay-motion.txt) and
[64 pixels per tile](ingame/motion.txt). The original idle mist probe overlapped
a moving leaf, registering 2.2% motion. Moving the same box 20 HR pixels up
cleared the leaf. The unfed VII shows no movement in the mist or waterfall,
while leaves and basin water still move. The two lint notes concern generated
icon mipmaps and inherited fluid and circuit graphics.

Compare [VI and VII at 64 px/tile](ingame/v6-v7.gif),
[all seven](ingame/v1-v2-v3-v4-v5-v6-v7.gif), [night lighting](ingame/night-detail.png)
and the [full scene](ingame/anim.gif). The [motion map](ingame/motion.png)
shows changing pixels in red and sample areas in cyan. The [test](check.lua)
supplies water to all versions and deliberately empties the last VII.

The building occupies 5×5 tiles. It takes 100 water through the left port
and delivers 100 purified water through the right every two seconds at 300 kW.
It has one facing and no downstream consumer in the example. The glass strips
and solar panels are decorative. The capture uses capped ports and no circuit wires.

## Reproduce

Run from the repo root with all prior mods present. Build into the existing
mod to retain the [authored process](../../mods/fa-reedworks-v7/data-updates.lua).
The first capture uses 64 px/tile. The second uses Factorio’s native 32 px/tile.

```sh
python tools/kit.py all examples/reedworks-v7/reedworks.yaml --mod mods/fa-reedworks-v7
python tools/lint.py mods/fa-reedworks-v7
python tools/score.py examples/reedworks-v7/reedworks.yaml --mod mods/fa-reedworks-v7
python -u tools/ingame_shot.py mods/fa-reedworks-v7 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks-v4 --extra-mod mods/fa-reedworks-v5 --extra-mod mods/fa-reedworks-v6 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v5 --entity fa-reedworks-v6 --entity fa-reedworks-v7 --entity fa-reedworks-v7 --setup examples/reedworks-v7/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v7/build/comparison
python tools/check_motion.py examples/reedworks-v7/reedworks.yaml examples/reedworks-v7/build/comparison --map examples/reedworks-v7/build/motion.png
python tools/compare_highlights.py examples/reedworks-v7/build/comparison --entity fa-reedworks-v6 --entity fa-reedworks-v7 --region header 14 -226 114 -155 --region vessel 62 -143 133 -74 --region pump 48 -24 100 5
python tools/compare_highlights.py examples/reedworks-v7/build/comparison --night --entity fa-reedworks-v6 --entity fa-reedworks-v7 --region roof -14 -262 119 -201 --region rail 65 -93 157 -39 --region deck -145 -140 -84 -85 --region weir -95 -34 -38 23
python -u tools/ingame_shot.py mods/fa-reedworks-v7 --extra-mod mods/fa-reedworks-v6 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks-v6 --entity fa-reedworks-v7 --entity fa-reedworks-v7 --setup examples/reedworks-v7/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v7/build/zoom --zoom 1
python tools/compare_frames.py examples/reedworks-v7/build/zoom gameplay.gif --slots 3 4 --box -188 -288 212 208
python tools/compare_frames.py examples/reedworks-v7/build/comparison full.gif --slots 8 9 --box -188 -288 212 208
python tools/compare_frames.py examples/reedworks-v7/build/comparison night.png --night --slots 8 9 10 --box -188 -288 212 208
```
