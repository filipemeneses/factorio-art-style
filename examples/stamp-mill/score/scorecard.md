# Scorecard: fa-stamp-mill

building, [5, 5] tiles. Compared with vanilla: assembling-machine-2, chemical-plant, centrifuge, oil-refinery, steam-engine (first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.

| Metric | Ours | Band | | assembling-machine-2 | chemical-plant | centrifuge | oil-refinery | steam-engine |
|---|---|---|---|---|---|---|---|---|
| mean brightness | 0.283 | 0.251 to 0.342 | ok | 0.307 | 0.281 | 0.312 | 0.303 | 0.293 |
| bright end (p95) | 0.796 | 0.638 to 0.801 | ok | 0.749 | 0.761 | 0.682 | 0.729 | 0.678 |
| highlights (p99) | 0.897 | 0.795 to 1.016 | ok | 0.902 | 0.976 | 0.878 | 0.851 | 0.835 |
| % pixels above 0.85 | 2.186 | -0.186 to 4.030 | ok | 1.986 | 3.030 | 1.147 | 1.037 | 0.814 |
| saturation | 0.325 | 0.194 to 0.489 | ok | 0.358 | 0.449 | 0.234 | 0.397 | 0.306 |
| warmth (R-B) | 0.071 | 0.022 to 0.152 | ok | 0.052 | 0.122 | 0.064 | 0.109 | 0.080 |
| fine detail | 0.172 | 0.065 to 0.204 | ok | 0.184 | 0.085 | 0.143 | 0.105 | 0.104 |
| shape contrast @16px/tile | 0.215 | 0.145 to 0.219 | ok | 0.173 | 0.197 | 0.165 | 0.199 | 0.172 |
| palette distance (CIELAB) | 3.9 | up to 10.0 | ok | 7.0 | 4.6 | 5.2 | 5.9 | 4.0 |

Metrics in band: **9 / 9**

## Structure (kit build report)

* loops close: yes (17 moving objects)
* validation: 0 error(s), 0 warning(s)
* 429 objects, 17.2 per tile, height 4.56 m

## Critique (gemini-3.5-flash)

Style score: **4 / 10**

Differences:
* Textures are overly clean and procedural, missing Factorio's signature oil grime, heavy rust patches, edge wear, and soot deposition.
* The silhouette is blocky and geometric, lacking intricate visual noise like loose cables, external piping, and asymmetrical mechanical details.
* The bright tan roof material feels out of place with the rest of the dark industrial palette and lacks surface detail density.
* Gears, flywheels, and structural beams lack strong ambient occlusion and sharp metal specular edge highlights.
* The conveyor belt and mini-hopper items look loosely placed rather than integrated into the machine's functional geometry.

Suggested fixes:
* Replace the flat tan roof texture with corrugated steel plates, vents, and accumulated soot/dirt.
* Add detailed dirt masks, grease stains around the gears/flywheel, and edge rust to all metal surfaces.
* Break up the boxy building outline by adding external pipes, electrical conduit, hanging cables, and exposed structural framework.
* Bake high-resolution ambient occlusion passes to deepen shadows underneath overhangs, gears, and railings.
* Sharpen specular edge highlights on dark metal frames and gears to improve contrast when zoomed out.

Strengths:
* Correct orthographic camera angle and west-to-east directional shadow alignment.
* Clear visual readability of core components (flywheel, gears, hopper, chimney).
* Good industrial concept that fits the thematic tech tree.

## Blind test (gemini-3.5-flash)

Against oil-refinery (in-game, north). Asked 5 times which image is from the base game (sides shuffled): it picked ours **0/5** (0%). Indistinguishable is about 50 %; 0 % means it always spots the fan-made one.
