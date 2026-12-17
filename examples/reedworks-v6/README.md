# Reedworks VI

![V on the left and VI on the right in Factorio](ingame/v5-v6.gif)

The reference puts a curved metal pipe beside a weathered concrete garden.
VI keeps the broad deck from V. Follow the bronze header from the shed to the
pressure vessel. A smaller copper line runs below it. The left riser has a
removable joint and the right return changes elevation to clear the pump.
The taller vent carries mist above the planted roof. The [parts guide](../../docs/REFERENCE.md#service-lights-pipe-routes-and-mist)
covers the reusable fittings, alloys, lighting and drift controls.

![Working V, working VI and unfed VI at night](ingame/night-detail.png)

The service lights pick out the vent, roof and railing in amber and the
underside of the deck in blue. Only solid surfaces on the machine receive this
baked light. Check the [night measurements](ingame/night-lights.txt) against
the unfed VI. The preview approximates the night tint. Use the game capture
to judge brightness.

## In-game review

In the [daytime comparison](ingame/highlights.txt), the mean red minus blue of
the brightest tenth of the header crop went from +0.128 to +0.267. On the vessel
it went from +0.121 to +0.221. Both highlights look warmer. The header also
lost some of V’s broad silver glint. The boxes include adjacent fittings and
the pipe changed shape, so the differences reflect both finish and placement.

The [still audit](score/scorecard.md) passed all seven rules and 17 metric bands
against 26 peers. The packer flagged mean chroma of 14.11 against its general
ceiling of 14. The [game capture](ingame/report.md) puts VI at 14.1, close to
the refinery at 13.9. I kept the warm metal. The refinery has stronger peaks
and larger quiet areas. VI carries 39% more fine detail by the capture metric.
At 32 pixels per tile the small branches start to merge, and the rising mist
still shows individual rounded puffs. The original has softer, more diffuse vapor.

Compare [all six versions](ingame/v1-v2-v3-v4-v5-v6.gif), [vanilla peers at 32 pixels per tile](ingame/peers.png),
the [day](ingame/day.png) and [night](ingame/night.png) captures and [full loop](ingame/anim.gif).
The [test setup](check.lua) checks that the machine accepts water and rejects oil,
then empties the last VI. All ten [motion checks](ingame/motion.txt) passed.
With the water cut off, the fall and mist stop while the basin, ivy and ferns move.
The [motion map](ingame/motion.png) marks changing pixels red and probes cyan.

Each version occupies 5×5 tiles, faces one way and consumes 300 kW while working.
At full speed the left port takes 100 water every two seconds and the right port
delivers 100 purified water. The example has no downstream consumer. The solar
panels and glass strips are decorative. The test uses capped ports and no circuit wires.

## Reproduce

Run from the repository root with the five earlier mods present. Build into the
existing VI directory to retain its [fluid process](../../mods/fa-reedworks-v6/data-updates.lua).

```sh
python tools/kit.py all examples/reedworks-v6/reedworks.yaml --mod mods/fa-reedworks-v6
python tools/lint.py mods/fa-reedworks-v6
python tools/score.py examples/reedworks-v6/reedworks.yaml --mod mods/fa-reedworks-v6
python -u tools/ingame_shot.py mods/fa-reedworks-v6 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks-v4 --extra-mod mods/fa-reedworks-v5 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v5 --entity fa-reedworks-v6 --entity fa-reedworks-v6 --setup examples/reedworks-v6/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v6/build/comparison
python tools/check_motion.py examples/reedworks-v6/reedworks.yaml examples/reedworks-v6/build/comparison --map examples/reedworks-v6/build/motion.png
python tools/compare_highlights.py examples/reedworks-v6/build/comparison --entity fa-reedworks-v5 --entity fa-reedworks-v6 --region header 14 -226 114 -155 --region vessel 62 -143 133 -74 --region pump 48 -24 100 5
python tools/compare_highlights.py examples/reedworks-v6/build/comparison --night --entity fa-reedworks-v5 --entity fa-reedworks-v6 --region roof -14 -262 119 -201 --region rail 65 -93 157 -39 --region deck -145 -140 -84 -85 --region weir -95 -34 -38 23
```
