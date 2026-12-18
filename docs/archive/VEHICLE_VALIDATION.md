# Vehicle validation beyond the north frames

Factorio 2.1.25. Compared `range-v1` (old) and `vehicle-v1` (new) on 66 distinct frames and 1320 edits. Frozen [measurements](../peers.json) have SHA-256 prefix `f7fc81be621fdddb` after sorting JSON keys.

## How to read the results

* North frames of all six references reproduce the 16 scalar measurements within 0.00001. They are excluded from the test. The first comparison also removes the entire tested design from the reference pool. The second uses the same views with all six peers, as for a PNG.
* Rotating vehicles use frame zero at 45° steps. Cargo and fluid wagons repeat after 180°. The cargo pod is static. The capsule uses direction slots for launch phases, so the eight samples are every third frame of 24, starting at zero. Views of one design are correlated. The two reference tables reuse the same observations.
* A clean pass requires all 17 metrics in band. An edit counts only if it adds a failed metric or west-light check relative to that exact view under the same profile. Lost and gained compare individual cases. Both [edit suites](../CALIBRATION.md) were used in calibration, so only the input frames are new.
* Only main layers are compared, with the same approximations as the reference extraction. Runtime effects, masks, shadow and footprint checks are excluded. Train wheels and moving doors are omitted. The artillery wagon uses sprite shifts without dynamic layer offsets, leaving a visible gap in some views. Spidertron omits procedural legs. Its torso and the detached pod test transfer outside the road and rail sample.
* Mod art has no vanilla pass label. Treat its clean flags as differences to review. The hovercraft resembles the car, so visual independence is uncertain. The kit hauler's north view was reviewed earlier. Only its other directions are new.

The west-light check flagged 4 unedited views (fluid-wagon SE, artillery-wagon E, artillery-wagon SE, Ore hauler SE).

## Reference headings with the design held out

| Design | All in band, old | All in band, new | Metric misses, old → new | Original edits, old → new | Mild edits, old → new |
|---|---|---|---|---|---|
| car | 0/7 | 0/7 | 24 → 18 | 83 → 83 of 84 | 41 → 44 of 56 |
| tank | 1/7 | 1/7 | 17 → 15 | 77 → 77 of 84 | 43 → 43 of 56 |
| locomotive | 1/7 | 1/7 | 32 → 29 | 78 → 79 of 84 | 32 → 31 of 56 |
| cargo-wagon | 0/3 | 0/3 | 15 → 11 | 33 → 33 of 36 | 14 → 16 of 24 |
| fluid-wagon | 0/3 | 0/3 | 19 → 13 | 32 → 34 of 36 | 15 → 14 of 24 |
| artillery-wagon | 0/7 | 0/7 | 21 → 23 | 79 → 79 of 84 | 49 → 48 of 56 |
| All views | 2/34 | 2/34 | 128 → 109 | 382 → 385 of 408 | 194 → 196 of 272 |

| Suite | Cases | Old detections | New detections | Lost | Gained |
|---|---|---|---|---|---|
| Original | 408 | 382 | 385 | 2 | 5 |
| Mild | 272 | 194 | 196 | 7 | 9 |

* Lost on **posterized (16 colours)** for car E, tank E.
* Gained on **too bright (gamma 0.65)** for car E, tank SW.
* Gained on **oversaturated (x2.2)** for fluid-wagon E, fluid-wagon NE.
* Gained on **posterized (16 colours)** for locomotive E.
* Lost on **brightness x1.2** for artillery-wagon E, fluid-wagon SE.
* Lost on **colour x0.65** for artillery-wagon SW, car E.
* Lost on **colour x1.5** for artillery-wagon S.
* Lost on **sharpen 1 px, 100%** for artillery-wagon SW.
* Lost on **32 colours** for locomotive NW.
* Gained on **brightness x0.8** for cargo-wagon SE.
* Gained on **contrast x0.8** for cargo-wagon SE.
* Gained on **colour x0.65** for artillery-wagon NW.
* Gained on **colour x1.5** for artillery-wagon NE, car NE.
* Gained on **blur 0.7 px** for car SW.
* Gained on **sharpen 1 px, 100%** for artillery-wagon W.
* Gained on **32 colours** for car NE, car SE.

| Design | New profile passes all metrics at | New profile misses by metric (views) |
|---|---|---|
| car | none | fine detail (5), % straight outline (4), % hard 1-px edges (4), % straight lines (3), mean brightness (1), bright end (p95) (1) |
| tank | S | % straight lines (4), mean brightness (3), % straight outline (2), bright end (p95) (2), colour (chroma C*) (2), % cool colour (1), colour grain (1) |
| locomotive | S | bright end (p95) (6), % straight outline (4), % straight lines (4), mean brightness (4), warmth (R-B) (4), highlights (p99) (3), mid detail (2-4 px) (2), shape contrast @16px/tile (2) |
| cargo-wagon | none | fine / coarse detail (3), % straight lines (3), % straight outline (2), % pixels above 0.85 (1), mean brightness (1), bright end (p95) (1) |
| fluid-wagon | none | % hard 1-px edges (3), bright end (p95) (3), mid detail (2-4 px) (2), % straight lines (2), highlights (p99) (2), fine detail (1) |
| artillery-wagon | none | % straight outline (4), % straight lines (4), % cool colour (3), mean brightness (3), bright end (p95) (2), fine / coarse detail (2), % strong colour (accents) (2), colour (chroma C*) (1), warmth (R-B) (1), mid detail (2-4 px) (1) |


### Direction breakdown

Only NE, E and SE have all six designs. S, SW, W and NW omit the two symmetric wagons.

| Heading | All in band, old | All in band, new | New profile misses by side (views) |
|---|---|---|---|
| NE | 0/6 | 0/6 | % straight lines low (6), % straight outline low (5), mean brightness low (2), mid detail (2-4 px) low (2), bright end (p95) low (2), highlights (p99) low (2), % cool colour high (1), warmth (R-B) low (1), fine / coarse detail high (1), fine detail low (1), % hard 1-px edges low (1) |
| E | 0/6 | 0/6 | mean brightness low (3), bright end (p95) low (3), shape contrast @16px/tile low (1), highlights (p99) low (1), warmth (R-B) low (1), fine / coarse detail high (1), % straight lines high (1), % hard 1-px edges low (1) |
| SE | 0/6 | 0/6 | % straight lines low (6), % straight outline low (4), bright end (p95) low (2), fine detail high (1), % pixels above 0.85 high (1), fine / coarse detail high (1), mean brightness high (1), bright end (p95) high (1), % hard 1-px edges low (1), mid detail (2-4 px) low (1), highlights (p99) low (1), fine / coarse detail low (1) |
| S | 2/4 | 2/4 | fine detail high (1), % hard 1-px edges high (1), colour (chroma C*) high (1), % cool colour high (1), % strong colour (accents) high (1), mean brightness low (1), warmth (R-B) high (1) |
| SW | 0/4 | 0/4 | % straight outline low (3), % straight lines low (3), mean brightness low (3), bright end (p95) low (2), fine detail high (1), % hard 1-px edges high (1), bright end (p95) high (1), warmth (R-B) low (1), % cool colour high (1), % strong colour (accents) high (1) |
| W | 0/4 | 0/4 | bright end (p95) low (3), mid detail (2-4 px) low (2), mean brightness low (2), fine detail high (1), % hard 1-px edges high (1), colour (chroma C*) high (1), shape contrast @16px/tile low (1), highlights (p99) low (1), warmth (R-B) low (1), % cool colour high (1) |
| NW | 0/4 | 0/4 | % straight outline low (4), % straight lines low (4), fine detail high (1), % hard 1-px edges high (1), colour (chroma C*) high (1), colour grain high (1), bright end (p95) low (1), fine / coarse detail low (1) |

| Views | Frames | Pass all 17 | Pass the other 15 without straightness |
|---|---|---|---|
| Cardinal | 14 | 2 | 2 |
| Diagonal | 20 | 0 | 3 |

The final column isolates views where only straightness kept the sprite outside the bands. The scoring profiles still use all 17 metrics.

Excluding the seven artillery-wagon views because of approximate layer offsets, the old profile passed 2/27 and the new one passed 2/27.

## Same reference headings with all six training vehicles

| Design | All in band, old | All in band, new | Metric misses, old → new | Original edits, old → new | Mild edits, old → new |
|---|---|---|---|---|---|
| car | 1/7 | 1/7 | 14 → 13 | 82 → 81 of 84 | 43 → 45 of 56 |
| tank | 1/7 | 1/7 | 16 → 12 | 78 → 78 of 84 | 42 → 41 of 56 |
| locomotive | 1/7 | 1/7 | 28 → 27 | 78 → 79 of 84 | 33 → 33 of 56 |
| cargo-wagon | 0/3 | 1/3 | 9 → 7 | 34 → 33 of 36 | 17 → 16 of 24 |
| fluid-wagon | 1/3 | 1/3 | 11 → 8 | 33 → 35 of 36 | 15 → 16 of 24 |
| artillery-wagon | 0/7 | 0/7 | 19 → 22 | 77 → 78 of 84 | 44 → 42 of 56 |
| All views | 4/34 | 5/34 | 97 → 89 | 382 → 384 of 408 | 194 → 193 of 272 |

| Suite | Cases | Old detections | New detections | Lost | Gained |
|---|---|---|---|---|---|
| Original | 408 | 382 | 384 | 4 | 6 |
| Mild | 272 | 194 | 193 | 10 | 9 |

* Lost on **too bright (gamma 0.65)** for artillery-wagon S.
* Lost on **posterized (16 colours)** for car E, cargo-wagon NE, tank E.
* Gained on **too bright (gamma 0.65)** for artillery-wagon SW, artillery-wagon W.
* Gained on **desaturated (x0.35)** for tank NW.
* Gained on **oversaturated (x2.2)** for fluid-wagon E, fluid-wagon NE.
* Gained on **posterized (16 colours)** for locomotive W.
* Lost on **brightness x1.2** for artillery-wagon E, fluid-wagon SE.
* Lost on **colour x0.65** for artillery-wagon SE, artillery-wagon SW, car E, tank NE.
* Lost on **colour x1.5** for artillery-wagon S.
* Lost on **32 colours** for artillery-wagon SE, cargo-wagon NE, locomotive NW.
* Gained on **colour x0.65** for artillery-wagon NW, car NE.
* Gained on **colour x1.5** for artillery-wagon NE, car NE.
* Gained on **blur 0.7 px** for car SW.
* Gained on **sharpen 1 px, 100%** for artillery-wagon W.
* Gained on **32 colours** for fluid-wagon E, fluid-wagon SE, locomotive E.

| Design | New profile passes all metrics at | New profile misses by metric (views) |
|---|---|---|
| car | W | % straight outline (4), % straight lines (3), fine detail (3), % hard 1-px edges (2), mean brightness (1) |
| tank | S | % straight lines (4), % straight outline (3), mean brightness (3), bright end (p95) (2) |
| locomotive | S | bright end (p95) (6), % straight outline (4), % straight lines (4), mean brightness (4), highlights (p99) (3), mid detail (2-4 px) (2), warmth (R-B) (2), shape contrast @16px/tile (2) |
| cargo-wagon | E | % straight outline (2), % straight lines (2), % pixels above 0.85 (1), mean brightness (1), bright end (p95) (1) |
| fluid-wagon | E | % hard 1-px edges (2), % straight lines (2), fine detail (1), mid detail (2-4 px) (1), % straight outline (1), highlights (p99) (1) |
| artillery-wagon | none | % straight outline (4), % straight lines (4), % cool colour (4), mean brightness (3), bright end (p95) (2), % strong colour (accents) (2), colour (chroma C*) (1), warmth (R-B) (1), mid detail (2-4 px) (1) |

## Other vanilla art

| Design | All in band, old | All in band, new | Metric misses, old → new | Original edits, old → new | Mild edits, old → new |
|---|---|---|---|---|---|
| Spidertron torso | 0/8 | 0/8 | 48 → 45 | 91 → 92 of 96 | 53 → 54 of 64 |
| Cargo pod | 0/1 | 0/1 | 6 → 6 | 12 → 12 of 12 | 7 → 7 of 8 |
| All views | 0/9 | 0/9 | 54 → 51 | 103 → 104 of 108 | 60 → 61 of 72 |

| Suite | Cases | Old detections | New detections | Lost | Gained |
|---|---|---|---|---|---|
| Original | 108 | 103 | 104 | 1 | 2 |
| Mild | 72 | 60 | 61 | 2 | 3 |

* Lost on **desaturated (x0.35)** for Spidertron torso W.
* Gained on **desaturated (x0.35)** for Spidertron torso E.
* Gained on **posterized (16 colours)** for Spidertron torso NW.
* Lost on **colour x0.65** for Spidertron torso NE.
* Lost on **32 colours** for Spidertron torso NE.
* Gained on **colour x0.65** for Spidertron torso E.
* Gained on **32 colours** for Spidertron torso E, Spidertron torso N.

| Design | New profile passes all metrics at | New profile misses by metric (views) |
|---|---|---|
| Spidertron torso | none | colour (chroma C*) (8), colour grain (8), warmth (R-B) (7), % straight lines (7), % straight outline (6), palette (4), % strong colour (accents) (4), bright end (p95) (1) |
| Cargo pod | none | colour (chroma C*) (1), shape contrast @16px/tile (1), % straight lines (1), bright end (p95) (1), highlights (p99) (1), warmth (R-B) (1) |

## Unseen mod designs

| Design | All in band, old | All in band, new | Metric misses, old → new | Original edits, old → new | Mild edits, old → new |
|---|---|---|---|---|---|
| Hovercraft 1.2.2 | 0/8 | 0/8 | 44 → 50 | 89 → 87 of 96 | 43 → 40 of 64 |
| Space Exploration capsule 0.6.15 | 0/8 | 0/8 | 63 → 61 | 95 → 94 of 96 | 49 → 47 of 64 |
| All views | 0/16 | 0/16 | 107 → 111 | 184 → 181 of 192 | 92 → 87 of 128 |

| Suite | Cases | Old detections | New detections | Lost | Gained |
|---|---|---|---|---|---|
| Original | 192 | 184 | 181 | 3 | 0 |
| Mild | 128 | 92 | 87 | 5 | 0 |

* Lost on **too bright (gamma 0.65)** for Space Exploration capsule 0.6.15 frame 21.
* Lost on **blurred (1.2 px)** for Hovercraft 1.2.2 NW.
* Lost on **posterized (16 colours)** for Hovercraft 1.2.2 NW.
* Lost on **brightness x0.8** for Hovercraft 1.2.2 NW, Hovercraft 1.2.2 SE, Space Exploration capsule 0.6.15 frame 21.
* Lost on **contrast x0.8** for Space Exploration capsule 0.6.15 frame 18.
* Lost on **32 colours** for Hovercraft 1.2.2 SE.

| Design | New profile passes all metrics at | New profile misses by metric (views) |
|---|---|---|
| Hovercraft 1.2.2 | none | fine detail (7), % hard 1-px edges (7), colour (chroma C*) (6), fine / coarse detail (6), warmth (R-B) (6), % pixels above 0.85 (5), bright end (p95) (5), % straight outline (4), % cool colour (3), % straight lines (1) |
| Space Exploration capsule 0.6.15 | none | colour (chroma C*) (8), fine detail (8), % hard 1-px edges (8), mid detail (2-4 px) (8), palette (8), % strong colour (accents) (8), warmth (R-B) (8), % pixels above 0.85 (2), shape contrast @16px/tile (1), mean brightness (1), bright end (p95) (1) |

## Kit headings

| Design | All in band, old | All in band, new | Metric misses, old → new | Original edits, old → new | Mild edits, old → new |
|---|---|---|---|---|---|
| Ore hauler | 1/7 | 1/7 | 13 → 13 | 81 → 81 of 84 | 50 → 50 of 56 |

| Suite | Cases | Old detections | New detections | Lost | Gained |
|---|---|---|---|---|---|
| Original | 84 | 81 | 81 | 0 | 0 |
| Mild | 56 | 50 | 50 | 0 | 0 |

| Design | New profile passes all metrics at | New profile misses by metric (views) |
|---|---|---|
| Ore hauler | W | % straight outline (4), % straight lines (4), % pixels above 0.85 (3), mean brightness (1), bright end (p95) (1) |
