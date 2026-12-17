# Reedworks VIII

![VII on the left and VIII on the right at gameplay zoom](ingame/gameplay.gif)

VII's straight reflection made the bronze header look machine polished from
end to end. VIII keeps the geometry and lighting fixed, with shallow bumps
under the metal and coat, two buffed patches and a dull section of tarnish.
The [daylight measurements](ingame/highlights.txt) show that the share of
header pixels reaching 255 in any channel fell from 2.89% to 2.01%. The
warmth of the brightest tenth barely changed (+0.292 to +0.291).
Compare the [full-size animation](ingame/v7-v8.gif).

![VII and VIII at night, recorded at 64 pixels per tile](ingame/v7-v8-night.gif)

The mist keeps its original shape keys. The packer moves part of its colour
into a cool glow sheet, weighted by opacity and synchronized with production.
See the [model](reedworks.yaml) and [reusable controls](../../docs/REFERENCE.md#hammered-metal-and-lit-mist).
This is a baked lighting effect. The plume does not light up adjacent machines.

## In-game checks

At [gameplay zoom after dark](ingame/gameplay-night.gif) the mist's average
brightness swing across the loop rose from 11.11 levels in VII to 16.13 in VIII
on a 0–255 scale. At 64 px/tile it rose from 11.81 to 15.97. Both unfed VIII
samples stayed at zero. For each pixel in the spec's mist box, take the mean of
RGB, subtract the lowest frame value from the highest, then average those ranges
over the box. This measures how visible the motion is. It excludes the steady
brightness of the background. The [night still](ingame/night-lights.txt) also
shows a stronger peak without a clipped channel in the mist.

All 40 motion probes passed across [day](ingame/motion.txt), [night](ingame/night-motion.txt),
[gameplay day](ingame/gameplay-motion.txt) and [gameplay night](ingame/gameplay-night-motion.txt).
The [still audit](score/scorecard.md) passed all seven rules and 17 metric bands.
The packer flagged chroma at 14.45 against a general ceiling of 14.
In the [game capture](ingame/report.md) VIII measured 14.6, between the
refinery at 13.9 and the chemical plant at 16.7. Both VII and VIII measured
0.35 mean brightness. The bronze and leaves still give VIII more small-scale
contrast than the refinery. The reflection stays fixed to the pipe, and the
new mist is deliberately dimmer than the refinery flare.

[Compare all eight versions](ingame/v1-v2-v3-v4-v5-v6-v7-v8.gif) or inspect the
[vanilla peers](ingame/peers.png). The [night image](ingame/night-detail.png)
shows working VII, working VIII and unfed VIII. The [test setup](check.lua)
checks that the only fluid ingredient is water, rejects crude oil and
empties the last machine. The [day](ingame/motion.png) and [night](ingame/night-motion.png)
motion maps mark changing pixels in red and probes in cyan.

The one-facing 5×5 machine takes 100 water from the left and delivers 100
purified water at the right every two seconds at 300 kW. The example
provides no consumer. The panels and pipe windows are decorative.
The two lint notes concern automatic icon mipmaps and inherited fluid and
circuit graphics. The test shows capped ports and does not exercise wiring.

## Reproduce

Build into the existing mod directory to retain the [water recipe](../../mods/fa-reedworks-v8/data-updates.lua).
Run from the repository root with all prior mods available.

```sh
python tools/kit.py all examples/reedworks-v8/reedworks.yaml --mod mods/fa-reedworks-v8
python tools/lint.py mods/fa-reedworks-v8
python tools/score.py examples/reedworks-v8/reedworks.yaml --mod mods/fa-reedworks-v8
python -u tools/ingame_shot.py mods/fa-reedworks-v8 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks-v4 --extra-mod mods/fa-reedworks-v5 --extra-mod mods/fa-reedworks-v6 --extra-mod mods/fa-reedworks-v7 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v5 --entity fa-reedworks-v6 --entity fa-reedworks-v7 --entity fa-reedworks-v8 --entity fa-reedworks-v8 --setup examples/reedworks-v8/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v8/build/comparison
python tools/check_motion.py examples/reedworks-v8/reedworks.yaml examples/reedworks-v8/build/comparison --map examples/reedworks-v8/build/motion.png
python tools/compare_highlights.py examples/reedworks-v8/build/comparison --entity fa-reedworks-v7 --entity fa-reedworks-v8 --region header 14 -226 114 -155 --region vessel 62 -143 133 -74 --region pump 48 -24 100 5
python tools/compare_highlights.py examples/reedworks-v8/build/comparison --night --entity fa-reedworks-v7 --entity fa-reedworks-v8 --region mist -140 -251 -119 -227 --region roof -14 -262 119 -201 --region rail 65 -93 157 -39 --region deck -145 -140 -84 -85 --region weir -95 -34 -38 23
python -u tools/ingame_shot.py mods/fa-reedworks-v8 --extra-mod mods/fa-reedworks-v7 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks-v7 --entity fa-reedworks-v8 --entity fa-reedworks-v8 --setup examples/reedworks-v8/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v8/build/zoom --zoom 1
python tools/check_motion.py examples/reedworks-v8/reedworks.yaml examples/reedworks-v8/build/comparison --night
python tools/compare_frames.py examples/reedworks-v8/build/comparison night.gif --night --slots 9 10 --box -188 -288 212 208
python tools/compare_frames.py examples/reedworks-v8/build/zoom gameplay.gif --slots 3 4 --box -188 -288 212 208
```
