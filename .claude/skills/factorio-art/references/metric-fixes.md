# Metric fixes

Use the rows that match visible issues in the [audit](audit.md). Test related changes together.

| Off | Change |
|---|---|
| mean brightness / p95 low | Lighten large surfaces with `roof_paint: "@light"` or `bare_steel`, `deck: concrete`, cream tanks or `metal: bare_steel` on turrets and vehicles. |
| mean brightness high | Darken `roof_paint` or break up a dominant roof with `greebles`. |
| highlights (p99) / bright pixels low | Face `bare_steel` up on barrels, roofs and bumpers. Round out a `cylinder` with `bands`, `rims` and `top: dome`. Thin bevels add only lines. Then tune `pack.highlights` (defaults 0.78 for buildings, 0.9 for turrets and vehicles). |
| warmth low (too blue or grey) | Try `frame: iron`, cream, rust, copper or brass fittings. Reduce blue areas. |
| chroma low (too grey) | Use mostly warm surfaces (`frame: iron`, cream, rust), some olive `green` or `blue` paint and bright brass, copper or red accents. Weathering alone cannot supply this mix. See [STYLE_GUIDE §5](../../../../docs/STYLE_GUIDE.md). |
| chroma high | Use a plain body (`paint: steel` under brass trim), less rusty iron and small colourful accents. |
| % strong colour low | Keep accents visible from the camera. Try an `ammo_belt`, `band_paint: brass`, brass gears or `blade_paint: brass`, copper pipes, red tail lamps or brass tailgate rams. Avoid hidden north faces. |
| % cool colour low | Paint a visible drum, motor, panel or wall olive `green` or `blue`. Small or obscured parts barely register. |
| % cool colour high | Reduce green or blue areas or keep blue on shaded east walls. |
| % straight lines high | Change repeated forms together. Use `corner_style: chamfer`, `corner` ≥ 0.3 and `batter` ≥ 0.1. Add a roof `tank` with `axis: x` and diagonal pipes over edges. Replace rails and long conveyors with round details. |
| % straight outline high | Shrink the `plinth` inside the footprint and enlarge its `corner`. Let pipes, tanks or wheels define the edges. Use the default legged `pedestal` for turrets. |
| warmth or chroma high | Remove hazard trim first (`trim: null`, omit `@trim` boxes). Then try `frame: steel`, `render: {weathering: {rust_tones: 0.2, dust: 0.7}}` and fewer accents. |
| fine detail low | Add roof `greebles`, `panels: riveted`, louvres and small parts. |
| fine detail high, noisy | Reduce hazard stripes first, then ore `chunks`, tiny parts and `greebles`. Explain any remaining difference between loaded and empty vehicles. |
| mid detail (2–4 px) low | Add 4–8 cm bolts, brackets, pipes, hatches or `weathering: {chips: 1.5}`. Then increase `pack.cavity` and `pack.edges`. |
| mid detail high | Lower `pack.edges` and `pack.cavity`. Reduce thin parallel rims and frames. |
| fine / coarse high | Keep `sharpen` at 0. Reduce ore `chunks`, tiny parts and adjacent thin bright rims. Use fewer, larger parts. |
| colour grain low | Pair mid-size contrasting materials. Try brass rims on dark steel, an ammo belt, brass gears, copper pipes on cream or rust on bare metal. Rivets barely register and weathering alone reaches about 3. |
| hard edges high | Reduce parallel bright rims, frames and light roofs over dark walls. Lower `pack.edges` and keep `sharpen` at 0. |
| shape contrast low (muddy when zoomed out) | Contrast light tops with darker walls, separate major masses by value and add a tall chimney or tank. |
| palette distance high | Use library paint colours and `ore_*` loads. |
| looks too clean or boxy | Replace large flat housings with banded `cylinder` drums, wrap pipes around stacked forms and use round, bare, rusty metal on turrets and vehicles. |

To try levers fast, build variants of the spec and compare them with `python tools/kit.py look SPEC`. For
highlight metrics, judge from full renders. Quick looks use 16 denoised samples, which smear
thin highlights.
