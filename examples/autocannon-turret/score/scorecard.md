# Scorecard: fa-autocannon-turret

turret, [2, 2] tiles. Compared with vanilla: gun-turret, laser-turret (first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.

| Metric | Ours | Band | | gun-turret | laser-turret |
|---|---|---|---|---|---|
| mean brightness | 0.327 | 0.273 to 0.385 | ok | 0.303 | 0.355 |
| bright end (p95) | 0.867 | 0.780 to 1.009 | ok | 0.820 | 0.969 |
| highlights (p99) | 0.976 | 0.960 to 1.040 | ok | 1.000 | 1.000 |
| % pixels above 0.85 | 5.702 | 3.297 to 12.076 | ok | 4.297 | 11.076 |
| saturation | 0.272 | 0.190 to 0.299 | ok | 0.259 | 0.230 |
| warmth (R-B) | 0.064 | 0.032 to 0.099 | ok | 0.069 | 0.062 |
| fine detail | 0.194 | 0.145 to 0.197 | ok | 0.165 | 0.177 |
| shape contrast @16px/tile | 0.191 | 0.185 to 0.282 | ok | 0.205 | 0.262 |
| palette distance (CIELAB) | 3.0 | up to 8.2 | ok | 5.2 | 5.2 |

Metrics in band: **9 / 9**

## Structure (kit build report)

* loops close: yes (0 moving objects)
* validation: 0 error(s), 0 warning(s)
* 89 objects, 22.2 per tile, height 1.16 m

## Critique (gemini-3.5-flash)

Style score: **7 / 10**

Differences:
* Materials look slightly too clean and synthetic, lacking heavy industrial wear, micro-scratches, and grease stains.
* Mechanical detail density is somewhat low on the central cylinder and barrels (missing wires, hydraulics, or ammo feed belts).
* Ambient occlusion and contact shadows between intersecting geometry (e.g., barrel mounts and side feed) are too soft.

Suggested fixes:
* Apply a dirt/grunge mask with localized rust patches, oil drips near joints, and worn-metal edge scratches.
* Add functional greebles such as flexible ammo chutes, hydraulic hoses, or exposed wiring harnesses along the sides.
* Increase ambient occlusion shadow intensity in internal crevices and under overhangs.
* Slightly roughen the specular response on chrome/silver trim so it resembles brushed steel rather than polished metal.

Strengths:
* Correct orthographic camera projection (45-degree tilt) and sun lighting from the west.
* Strong, clear silhouette that is easily readable at Factorio zoom levels.
* Solid base design incorporating industrial bolts and rim highlights matching game assets.

## Blind test (gemini-3.5-flash)

Against gun-turret (in-game, north). Asked 5 times which image is from the base game (sides shuffled): it picked ours **0/5** (0%). Indistinguishable is about 50 %; 0 % means it always spots the fan-made one.
