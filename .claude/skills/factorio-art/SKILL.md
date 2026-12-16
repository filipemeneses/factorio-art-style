---
name: factorio-art
description: Make Factorio buildings, turrets and vehicles in the vanilla art style with this repo's spec-driven kit (YAML spec -> Blender parts library -> rig render -> sprite sheets -> mod -> in-game check -> scorecard). Use when asked to create, model, render, animate, restyle, score or improve a Factorio entity sprite or mod here.
---

# Factorio-style entities from a spec

You describe the entity as parts in a YAML spec. The kit builds the 3D model, keeps every
animation loop seamless, renders it exactly like vanilla (45° ortho camera, 64 px/tile, sun from
the west), packs the sheets and Lua, and writes a mod. You judge the result from images and
numbers, then edit the spec. Never hand-model in Blender or hand-write sprite Lua.

Read first: `docs/SPEC.md` (every part and key). Background: `docs/STYLE_GUIDE.md`, and
`docs/FFF_NOTES.md` for how Wube's artists design and redesign entities.
Examples to copy from: `examples/stamp-mill/stamp_mill.yaml` (5×5 building with press, gears,
flywheel, belt), `examples/autocannon-turret/autocannon_turret.yaml`,
`examples/ore-hauler/ore_hauler.yaml`.

Commands use the venv python (`.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere).
Set `BLENDER_EXE` if Blender is not on PATH.

## Workflow

1. **Brief.** Get the entity's kind, footprint, function and three mood keywords (vanilla's
   foundry brief was "heavy, industrial, powerful"). Pick 1–3 vanilla peers of similar size and
   role (`tools/score.py --help` lists the known ones). Wube's design checks (FFF_NOTES.md): the
   function reads at a glance, it still reads in rows of itself, it doesn't hide its neighbours,
   connection points are obvious, and only important things are bright, tall or moving.
2. **Spec, big masses first.** The footprint must look full: vanilla buildings cover it with
   machine mass and show little bare base. Then add moving parts where the camera sees them
   (wheels and gears on south faces, fans on top). Then detail: pipes, ladders, lamps, louvres,
   greebles, and a mask panel for the player tint. Set the theme once in `palette:`.
3. **Blockout:** `kit.py look SPEC --blockout`. Open the PNG it prints with your image tool.
   Fix every validation **error** (outside the footprint, floating, loop not closing, strobing)
   and the warnings that matter. Check composition: nothing important hidden behind something
   taller, a readable silhouette.
4. **Materials:** `kit.py look SPEC`. Check the palette and the light/dark balance.
5. **Full build:** `kit.py all SPEC --mod mods/NAME` (about 2 min for a 5×5 with a 32-frame
   loop; 64-direction turrets and vehicles take about 4 min). Run it in the background.
6. **In game:** `tools/ingame_shot.py mods/NAME --compare PEER --out examples/NAME/ingame`.
   Look at `day.png`. Status must be `working` for buildings; the report compares brightness,
   detail and shadow with the peer.
7. **Score:** `tools/score.py SPEC --mod mods/NAME --critique`. Fix the metrics marked
   **off**, starting with the largest gaps, using the levers below. Rebuild and score again.
   Stop when every metric is in band and the critique has no major complaints. Report the
   scorecard honestly, including what is still off.
8. **Optional:** `tools/paintover.py examples/NAME/build/renders`, then pack the `-painted`
   folder (see `docs/WORKFLOW.md`). Image parts: generate single parts (not whole buildings)
   with an image-to-3D model and add them as `type: mesh`.

## Levers: metric off → what to change in the spec

| Off | Change |
|---|---|
| mean brightness / p95 low | Lighter roles for the big visible areas: roofs (`roof_paint: "@light"` or `bare_steel`), `deck: concrete`, cream tanks, `metal: bare_steel` on turrets and vehicles. Less exposed dark steel. |
| mean brightness high | A big light roof dominates: darker `roof_paint`, or break it up with `greebles`. |
| highlights (p99) / bright pixels low | Light bare metal facing up (`bare_steel` barrels, roofs, bumpers) and rounded forms: `cylinder` with `bands`, `rims`, `top: dome`. Then `pack: {highlights: ...}` (default 0.4 buildings, 0.9 turrets and vehicles). Thin bevels alone add edge lines, not bright areas. |
| warmth low (too blue or grey) | `frame: iron`, cream or rust accents, copper/brass fittings, less blue area. |
| chroma low (too grey) | Add the colour areas vanilla always has (STYLE_GUIDE §5, colour composition): a warm majority (`frame: iron`, cream, rust), a second family (olive `green` or `blue` paint) and a few strong accents (brass, copper, red paint, lamps). Weathering cannot supply them. |
| chroma high | Colour spread over the bulk: a plainer body (`paint: steel` under brass trim), fewer rusty-iron areas, and keep the colour in the accents. |
| % strong colour low | Brass or copper parts the camera sees: an `ammo_belt` over a turret, brass rims (`band_paint: brass`), gears or fan blades (`paint: brass`, `blade_paint: brass`), copper pipes, red tail lamps and brass rams on a vehicle's tailgate. Not on north faces or behind tall parts. |
| % cool colour low | An olive `green` or `blue` part of some size: an ammo drum, a motor, a panel, wall paint (`paint: blue`). Tiny parts and cupolas behind rims don't register. |
| % cool colour high | Fewer green or blue parts, or keep the blue to walls that face east (in shade). |
| % straight lines high | Boxes aligned to the grid. Housings and boxes: `corner_style: chamfer` with `corner: 0.3`+ and `batter: 0.1`+. Lay a tank across the roof (`tank` with `axis: x`). Run pipes diagonally and over edges (they bend by default). Drop railings and long conveyors; prefer round greebles. One part at a time rarely moves it: change the vocabulary of the whole model. |
| % straight outline high | A slab or box makes the silhouette: shrink the `plinth` inside the footprint with a big `corner`, let pipes, tanks and wheels form the edges. Turrets: the default legged `pedestal`. |
| warmth or chroma high | Drop hazard trim first (`trim: null`, no `@trim` boxes): it is the most saturated, busiest material. Then big rusty-iron areas (`frame: steel`), `render: {weathering: {rust_tones: 0.2, dust: 0.7}}`, fewer accent parts. |
| fine detail low | `greebles: N` on roofs, `panels: riveted`, louvres, more small parts. |
| fine detail high, noisy | Hazard stripes, then ore loads (`chunks` lower), tiny parts, `greebles` down. A loaded vehicle can stay above an empty peer: say so in the report. |
| mid detail (2–4 px) low | More parts 4–8 cm across: bolts, brackets, small pipes, hatches, chips (`weathering: {chips: 1.5}`). Then `pack: {cavity, edges}` up. |
| mid detail high | `pack: {edges, cavity}` down; fewer thin parallel rims and frames. |
| fine / coarse high | Keep `sharpen` 0. Then ore loads (`chunks` lower), tiny parts, thin bright rims side by side. Bigger, fewer parts beat many tiny ones. |
| colour grain low | Mid-size parts in contrasting materials next to each other: brass rims on dark steel, an ammo belt, brass gears, a copper pipe on cream, rust on bare metal. Bolts and rivets are too small to count. Texture alone (`weathering`) reaches about 3; vanilla's extra comes from composition. |
| hard edges high | Thin parallel rims and frames with bright edges, light roofs against dark walls; `pack: {edges}` down, `sharpen` 0. |
| shape contrast low (muddy when zoomed out) | Light tops against darker walls, strong value steps between big masses, a tall element (chimney, tank). |
| palette distance high | Stick to the library's paint colours and `ore_*` loads. |
| critique: "too clean" or "boxy" | Replace housings with banded `cylinder` drums, wrap pipes around the body, stack forms. Vanilla avoids big plain planes; turrets and vehicles are round, bare, rusty metal rather than painted boxes. |

To try levers fast, build variants of the spec and compare them with `kit.py look`. For
highlight metrics, judge from full renders: quick looks use 16 denoised samples, which smear
thin highlights.

## Rules that are easy to break

* Parts refer only to parts above them in the list. Quote roles in flow maps: `paint: "@frame"`.
* Buildings face south. Turret barrels and vehicle fronts face **north** (mount barrels on a
  north wall).
* Spins close when `turns × symmetry` is whole, and must move < 0.5 (ideally < 0.25) of their
  symmetry period per frame. Small fast gears strobe first: lower `turns` or raise `loop`.
* Keep lamps visible (south or west faces, roofs). They are off in the main sprite and lit in the
  glow layer.
* Every frame of a vanilla sprite is lit the same way: never move the camera or the sun. Change
  the model or the palette.
* Don't commit vanilla sprites or recreations of them. Generated `build/` folders stay out of
  git; the mod, `preview/`, `ingame/` and `score/` are the deliverables.
