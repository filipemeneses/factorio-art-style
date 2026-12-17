# Reedworks IX

![VIII on the left and IX on the right at gameplay zoom](ingame/gameplay.gif)

The pressure vessel shows the biggest change. Dirt collects under the bands,
rust runs down from fittings and pits interrupt the pale metal. The header
keeps its warm glints. On the concrete, cracks run across the planted roof
and the spillway edges expose rough aggregate. The wet elbow below the
overhang has lost some of its finish.

![VIII left and IX right. Header and vessel, planted roof and vent, then elbow and pump](ingame/details.png)

The [daylight readings](ingame/highlights.txt) show the difference in finish.
Median brightness on the vessel fell from 0.447 to 0.408 while the brightest
1% still reaches white. On the roof the median barely moved, from 0.506 to
0.502. The [spec](reedworks.yaml) locates each patch on a part. The
[wear guide](../../docs/REFERENCE.md#aging-metal-and-concrete) explains how to
reuse the materials and compare the same areas on another building.

## How it holds up in Factorio

[Compare the refinery, chemical plant, VIII, IX and idle IX](ingame/peers.png).
IX matches the refinery's mean brightness at 0.34. It still has more fine
detail (0.132 versus 0.101), especially in the planting and gantry.
The pits read clearly [at full size](ingame/v8-v9.gif). At gameplay zoom the
darker bands do more work than the individual cracks. The reference has
rougher slab edges. Here the broken surfaces use bump shading and leave the
outline intact.

The [still audit](score/scorecard.md) passed seven rules and all 17 metric
bands. The packer flagged chroma at 14.24 against its general ceiling of 14.
In the [game capture](ingame/report.md) IX measured 14.4, between the
refinery at 13.9 and the chemical plant at 16.9.

The 5×5 purifier faces north and uses 300 kW to turn 100 water into
100 purified water every two seconds. The solar panels and sight glasses
are decorative. The [test scene](check.lua) supplies fluid directly,
checks that the machine rejects crude oil and cuts water to a second IX.
It doesn't exercise an external pipe network. All 40 probes passed across
[day](ingame/motion.txt), [night](ingame/night-motion.txt),
[gameplay day](ingame/gameplay-motion.txt) and [gameplay night](ingame/gameplay-night-motion.txt).
The cascade and mist stopped while leaves and basin ripples kept moving.

[All nine versions](ingame/v1-v2-v3-v4-v5-v6-v7-v8-v9.gif) ·
[VIII and IX at night](ingame/v8-v9-night.gif) ·
[Gameplay at night](ingame/gameplay-night.gif) ·
[Working and idle motion map](ingame/motion.png)

## Reproduce from the repository root

The capture commands need Factorio and the earlier example mods.
Run the two game captures separately. The last command crops the same three
regions from both working machines.

```sh
python tools/kit.py all examples/reedworks-v9/reedworks.yaml --mod mods/fa-reedworks-v9
python tools/lint.py mods/fa-reedworks-v9
python tools/score.py examples/reedworks-v9/reedworks.yaml --mod mods/fa-reedworks-v9
python -u tools/ingame_shot.py mods/fa-reedworks-v9 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks-v4 --extra-mod mods/fa-reedworks-v5 --extra-mod mods/fa-reedworks-v6 --extra-mod mods/fa-reedworks-v7 --extra-mod mods/fa-reedworks-v8 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v5 --entity fa-reedworks-v6 --entity fa-reedworks-v7 --entity fa-reedworks-v8 --entity fa-reedworks-v9 --entity fa-reedworks-v9 --setup examples/reedworks-v9/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v9/build/comparison
python tools/check_motion.py examples/reedworks-v9/reedworks.yaml examples/reedworks-v9/build/comparison --map examples/reedworks-v9/build/motion.png
python tools/compare_highlights.py examples/reedworks-v9/build/comparison --entity fa-reedworks-v8 --entity fa-reedworks-v9 --region header 14 -226 114 -155 --region vessel 62 -143 133 -74 --region vent -140 -168 -110 -115 --region roof -102 -228 -28 -190 --region pump 18 -7 86 44
python tools/compare_highlights.py examples/reedworks-v9/build/comparison --night --entity fa-reedworks-v8 --entity fa-reedworks-v9 --region mist -140 -251 -119 -227 --region roof -14 -262 119 -201 --region rail 65 -93 157 -39 --region deck -145 -140 -84 -85 --region weir -95 -34 -38 23
python -u tools/ingame_shot.py mods/fa-reedworks-v9 --extra-mod mods/fa-reedworks-v8 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks-v8 --entity fa-reedworks-v9 --entity fa-reedworks-v9 --setup examples/reedworks-v9/check.lua --frames 24 --every 5 --keep-frames --night-frames --out examples/reedworks-v9/build/zoom --zoom 1
python tools/compare_frames.py examples/reedworks-v9/build/comparison examples/reedworks-v9/ingame/details.png --slots 10 11 --box 6 -235 158 -75 --box -150 -234 2 -74 --box 0 -54 152 106
```
