# Reedworks V

![IV at left and V at right, both supplied with water](ingame/v4-v5.gif)

The original concept shows a heavy planted slab projecting over a deep service bay.
IV had a narrow upper deck. V widens its front, sets the supports back and leaves an
unbroken stretch of cast concrete visible between the ivy clusters. The deck turns 19°
under the same camera as IV. Both south pipe connections stay on the 5×5 grid.

| Model dimension | IV | V |
|---|---:|---:|
| Front width before chamfers | 2.74 m | 3.46 m |
| Thickness | 0.51 m | 0.72 m |
| Front projection beyond the west pier | 0.19 m | 0.82 m |
| Rear width before chamfers | 2.74 m | 2.31 m |

The pressure vessel, header, exposed feed lines and valve grips have different levels
of polish. Rust and mineral deposits interrupt the highlights at joints. The stronger
highlight pass during packing also affects other materials. See the [reusable guide](../../docs/REFERENCE.md#broad-overhangs-and-reflective-metal)
and [source spec](reedworks.yaml).

## In-game comparison

![Refinery, chemical plant, working V and idle V at 32 px/tile](ingame/peers.png)

I rate V **9.5/10** against the brief. At play size the shadow under the slab makes
the concrete read as a cantilever. The vessel shoulders and flanged pipe stand out
against the darker catwalk. The original concept still has more space around its
outer pipework. The vanilla refinery has stronger warm highlights and a more
distinctive night silhouette. The pale mist still overlaps part of the roof.

| Working machines in the [same capture](ingame/report.md) | IV | V |
|---|---:|---:|
| Mean brightness | 0.34 | 0.35 |
| 99th percentile brightness | 0.88 | 0.93 |
| Vessel region above 0.85 | 1.00% | 3.04% |
| Header region above 0.85 | 3.00% | 3.76% |
| Fine detail | 0.132 | 0.133 |

The [regional measurements](ingame/highlights.txt) use matching rectangles, not isolated
material masks. V also has a larger vessel and a thicker pipe. Fewer than 1% of pixels
in either sampled region reach 255 in any channel. In the same capture the refinery
and chemical plant reach 1.00 and 0.98 at the 99th percentile.

All ten [motion checks](ingame/motion.txt) passed. Water, fern and ivy movement persisted
while idle. The waterfall and mist samples had no motion when the supply ran dry.
The still audit passed 7/7 rules and 17/17 bands across 26 peers. The game generates
the icon mipmaps and uses inherited circuit and fluid graphics. The capture shows
capped ports. It does not exercise a wired circuit network.

[All five versions](ingame/v1-v2-v3-v4-v5.gif) can coexist. Each uses 300 kW to turn 100 water
into 100 purified water every two seconds at full power. The left pipe accepts water and
the right pipe delivers the product. The example includes no consumer. The windows and
solar panels are decorative. The machine has one facing.

Compare the [day](ingame/day.png) and [night](ingame/night.png) views, the [full loop](ingame/anim.gif),
the [motion map](ingame/motion.png) and the [still audit](score/scorecard.md). The cyan boxes
in the motion map mark the probes. Red pixels changed during the cycle. The [test setup](check.lua)
keeps the last V unfed.

## Reproduce

Build into the existing mod folder to preserve its [authored fluid process](../../mods/fa-reedworks-v5/data-updates.lua).
Run from the repo root with the four earlier mods available.

```sh
python tools/kit.py all examples/reedworks-v5/reedworks.yaml --mod mods/fa-reedworks-v5
python tools/lint.py mods/fa-reedworks-v5
python tools/score.py examples/reedworks-v5/reedworks.yaml --mod mods/fa-reedworks-v5
python tools/ingame_shot.py mods/fa-reedworks-v5 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks-v4 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v5 --entity fa-reedworks-v5 --setup examples/reedworks-v5/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v5/build/comparison
python tools/check_motion.py examples/reedworks-v5/reedworks.yaml examples/reedworks-v5/build/comparison --map examples/reedworks-v5/build/motion.png
python tools/compare_highlights.py examples/reedworks-v5/build/comparison --entity fa-reedworks-v4 --entity fa-reedworks-v5 --region header 14 -226 114 -155 --region vessel 62 -143 133 -74 --region pump 48 -24 100 5
```
