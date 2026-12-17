# Style audit of fa-chemical-works

**7/7 rules passed, 16/17 metrics in band**

Frame 0, direction 0 (assembling-machine). Kind building, 5 x 5 tiles from prototype. Compared with 26 local vanilla peers from Factorio 2.1.25. The closest matches are centrifuge, steam-engine, beacon.

Each peer was scored against the remaining group. The median number of metrics outside the bands was 0 and the maximum was 4. This sprite had 1 outside the bands.

## Style guide checks

| Rule | Measured | Target | Result | Suggested change |
|---|---|---|---|---|
| lit from the west (west faces lighter) | +0.47 | west-light index > 0 | ok |  |
| shadow is its own layer | yes | visible separate layer | ok |  |
| shadow cast east, past the right edge | +0.70 / +1.86 tiles | centre and right edge both >= +0.10 tiles | ok |  |
| shadow pixels are black | max 0.000 | max RGB <= 3/255 | ok |  |
| opaque shadow interior | p90 1.00 | alpha p90 >= 0.95 | ok |  |
| width relative to footprint | 1.01 x | 0.75 to 1.35 x width | ok |  |
| bottom edge on the footprint | +0.33 tiles | -0.80 to +0.45 tiles | ok |  |

## Metrics

Bands extend the observed peer range by half the robust spread of the reference pool. Palette distance uses distances within the peer group.

| Metric | Measured | Band | Peer median | Result | Suggested change |
|---|---|---|---|---|---|
| mean brightness | 0.278 | 0.217 to 0.379 | 0.305 | ok |  |
| bright end (p95) | 0.592 | 0.589 to 0.995 | 0.759 | ok |  |
| highlights (p99) | 0.749 | 0.779 to 1.000 | 0.941 | **low** | Rounded bare metal facing the sun (drums, rims, domes) for real highlights. Kit: `pack: {highlights}`. |
| % pixels above 0.85 | 0.223 | 0.000 to 11.860 | 2.700 | ok |  |
| colour (chroma C*) | 10.269 | 3.647 to 23.052 | 9.255 | ok |  |
| warmth (R-B) | 0.098 | 0.013 to 0.216 | 0.075 | ok |  |
| fine detail | 0.095 | 0.075 to 0.208 | 0.139 | ok |  |
| shape contrast @16px/tile | 0.151 | 0.149 to 0.273 | 0.186 | ok |  |
| mid detail (2-4 px) | 0.049 | 0.036 to 0.107 | 0.064 | ok |  |
| fine / coarse detail | 0.634 | 0.362 to 1.193 | 0.679 | ok |  |
| colour grain | 4.073 | 2.737 to 9.831 | 4.903 | ok |  |
| % hard 1-px edges | 3.257 | 0.935 to 14.252 | 6.776 | ok |  |
| % strong colour (accents) | 4.190 | 0.000 to 28.315 | 6.966 | ok |  |
| % cool colour | 6.791 | 0.000 to 58.237 | 8.444 | ok |  |
| % straight lines | 14.959 | 4.867 to 38.438 | 19.695 | ok |  |
| % straight outline | 30.728 | 0.000 to 55.050 | 28.213 | ok |  |
| palette distance (CIELAB) | 2.4 | up to 6.9 | 2.5 | ok |  |

## Where to look

The overlays mark pixels contributing to each measurement. Purple marks 1 px lightness residuals above 10 L*. The ratio compares fine and coarse detail across the whole sprite. The last panel enlarges the 16 px/tile preview.

![Sprite and diagnostic overlays](where.png)

## Comparison group

assembling-machine-1, assembling-machine-2, assembling-machine-3, chemical-plant, centrifuge, oil-refinery, stone-furnace, steel-furnace, electric-furnace, steam-engine, steam-turbine, boiler, heat-exchanger, lab, radar, roboport, beacon, electric-mining-drill, burner-mining-drill, pumpjack, nuclear-reactor, storage-tank, gun-turret, laser-turret, flamethrower-turret, artillery-turret.

## Structure (kit build report)

* loops close: yes (6 moving objects)
* validation: 0 error(s), 0 warning(s)
* 1359 objects, 54.4 per tile, height 4.35 m
