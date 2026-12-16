# Style audit of fa-ore-hauler

**7/7 rules passed, 16/17 metrics in band**

Frame 0, direction 0 (car). Kind vehicle, 2 x 2 tiles from prototype. Compared with 6 local vanilla peers from Factorio 2.1.25. The closest matches are car, tank, locomotive.

The spec gives `tiles: [2, 3]`. Placement checks use the prototype footprint.

Each peer was scored against the remaining group. The median number of metrics outside the bands was 0 and the maximum was 4. This sprite had 1 outside the bands.

## Style guide checks

| Rule | Measured | Target | Result | Suggested change |
|---|---|---|---|---|
| lit from the west (west faces lighter) | +0.65 | west-light index > 0 | ok |  |
| shadow is its own layer | yes | visible separate layer | ok |  |
| shadow cast east, past the right edge | +0.37 / +0.86 tiles | centre and right edge both >= +0.10 tiles | ok |  |
| shadow pixels are black | max 0.000 | max RGB <= 3/255 | ok |  |
| opaque shadow interior | p90 1.00 | alpha p90 >= 0.95 | ok |  |
| width relative to footprint | 0.84 x | 0.75 to 1.35 x width | ok |  |
| bottom edge on the footprint | -0.22 tiles | -0.80 to +0.45 tiles | ok |  |

## Metrics

The vehicle bands draw on the full reference pool for shape, detail and dim highlights. Vehicle colour variation limits the colour bands. Palette distance uses one robust spread above the largest peer distance.

| Metric | Measured | Band | Peer median | Result | Suggested change |
|---|---|---|---|---|---|
| mean brightness | 0.269 | 0.254 to 0.384 | 0.292 | ok |  |
| bright end (p95) | 0.812 | 0.672 to 0.815 | 0.761 | ok |  |
| highlights (p99) | 0.988 | 0.759 to 1.000 | 0.967 | ok |  |
| % pixels above 0.85 | 4.278 | 0.000 to 4.107 | 2.570 | **high** | Reduce exposure or break up large, light surfaces facing up. |
| colour (chroma C*) | 5.065 | 2.246 to 5.721 | 3.917 | ok |  |
| warmth (R-B) | 0.026 | 0.008 to 0.051 | 0.033 | ok |  |
| fine detail | 0.164 | 0.087 to 0.217 | 0.128 | ok |  |
| shape contrast @16px/tile | 0.187 | 0.155 to 0.236 | 0.202 | ok |  |
| mid detail (2-4 px) | 0.072 | 0.047 to 0.100 | 0.065 | ok |  |
| fine / coarse detail | 1.026 | 0.472 to 1.232 | 0.663 | ok |  |
| colour grain | 3.243 | 1.336 to 4.300 | 2.424 | ok |  |
| % hard 1-px edges | 11.739 | 2.697 to 15.668 | 6.956 | ok |  |
| % strong colour (accents) | 2.364 | 0.000 to 4.126 | 0.979 | ok |  |
| % cool colour | 0.330 | 0.000 to 6.100 | 0.756 | ok |  |
| % straight lines | 37.368 | 11.823 to 53.955 | 26.898 | ok |  |
| % straight outline | 56.360 | 11.091 to 82.261 | 43.571 | ok |  |
| palette distance (CIELAB) | 2.4 | up to 3.9 | 2.5 | ok |  |

## Where to look

The overlays mark pixels contributing to each measurement. Purple marks 1 px lightness residuals above 10 L*. The ratio compares fine and coarse detail across the whole sprite. The last panel enlarges the 16 px/tile preview.

![Sprite and diagnostic overlays](where.png)

## Comparison group

car, tank, locomotive, cargo-wagon, fluid-wagon, artillery-wagon.

## Structure (kit build report)

* loops close: yes (0 moving objects)
* validation: 0 error(s), 0 warning(s)
* 272 objects, 45.3 per tile, height 1.35 m
