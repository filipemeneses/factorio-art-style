# Scorecard: fa-ore-hauler

vehicle, [2, 3] tiles. Compared with vanilla: car, tank (first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.

| Metric | Ours | Band | | car | tank |
|---|---|---|---|---|---|
| mean brightness | 0.269 | 0.249 to 0.326 | ok | 0.296 | 0.279 |
| bright end (p95) | 0.831 | 0.717 to 0.840 | ok | 0.800 | 0.757 |
| highlights (p99) | 0.949 | 0.936 to 1.016 | ok | 0.976 | 0.976 |
| % pixels above 0.85 | 4.156 | 1.590 to 4.782 | ok | 3.782 | 2.590 |
| saturation | 0.195 | 0.133 to 0.219 | ok | 0.173 | 0.179 |
| warmth (R-B) | 0.009 | 0.006 to 0.068 | ok | 0.038 | 0.036 |
| fine detail | 0.240 | 0.114 to 0.217 | **off** | 0.197 | 0.134 |
| shape contrast @16px/tile | 0.206 | 0.182 to 0.227 | ok | 0.207 | 0.202 |
| palette distance (CIELAB) | 3.4 | up to 8.7 | ok | 5.7 | 5.2 |

Metrics in band: **8 / 9**

## Structure (kit build report)

* loops close: yes (0 moving objects)
* validation: 0 error(s), 0 warning(s)
* 209 objects, 34.8 per tile, height 1.35 m

## Critique (gemini-3.5-flash)

Style score: **5 / 10**

Differences:
* Camera angle is too steep (almost 90° top-down) rather than standard 45-degree orthographic projection
* Top engine cover material uses an uncharacteristic high-frequency noise texture resembling concrete rather than dirty cast/painted metal
* Edge highlights on tracks and frame are over-sharpened pure white outlines rather than natural specular bevel reflections
* Ore payload consists of loose floating geometric cubes rather than a cohesive textured ore pile
* Palette lacks classic Factorio industrial accents (rusty grime, engine wiring, hazard stripes, or warm metal hues)

Suggested fixes:
* Tilt camera to 45° orthographic angle from the south to expose more front and side depth
* Replace noisy top plate material with weathered sheet metal featuring subtle rust, oil stains, and edge wear
* Tone down the post-processed edge highlights and rely on standard light-source bevel speculars
* Model the ore load as a contiguous, shaded pile with realistic lighting and ambient occlusion between chunks
* Add functional mechanical detail such as visible engine grilles, exhaust pipes, cables, and minor accent colors

Strengths:
* Clear industrial vehicle silhouette and tracked movement footprint
* Effective ground ambient occlusion shadow anchoring the sprite
* Good contrast between chassis structure and internal hopper cargo

## Blind test (gemini-3.5-flash)

Against car (in-game, north). Asked 5 times which image is from the base game (sides shuffled): it picked ours **0/5** (0%). Indistinguishable is about 50 %; 0 % means it always spots the fan-made one.
