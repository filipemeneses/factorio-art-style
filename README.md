# factorio-art-style

A toolkit for making **animated buildings and props in Factorio's own art style**. It reproduces
Wube's pipeline (Blender render layers → paint-over → `spritesheeter.py` → Lua). The camera,
lighting and layer formats were **measured from the vanilla 2.1 sprites**, not guessed.

![The oil refinery on the left and the chemical works on the right, captured in Factorio](examples/chemical-works/ingame/vs-oil-refinery.gif)

Entities are **described, not hand-modelled**: a YAML spec lists parts (housings, tanks, gears, a
crank press, conveyors, barrels, wheels, imported meshes) and where they sit. The kit builds the
model, keeps every animation loop seamless, renders it like vanilla, packs the sprites, writes a
mod, checks it in the real game and scores it against vanilla. It is designed to be driven by an
LLM agent ([AGENTS.md](AGENTS.md)) as much as by a person. If you'd rather model by hand, the
[Blender add-on](docs/WORKFLOW.md#your-own-model-the-blender-add-on) gives your scene the same rig,
materials and layers.

## From a concept image to a working purifier

![Reedworks I through X from left to right, captured in Factorio](examples/reedworks-v10/ingame/v1-v2-v3-v4-v5-v6-v7-v8-v9-v10.gif)

[Reedworks I](examples/reedworks/reedworks.yaml) and [Reedworks II](examples/reedworks-v2/reedworks.yaml)
both filter 50 water per second on a 5×5 footprint. In the first design the foam moves but the pool
is still. In the second, the water surface deforms, leaves sway and the waterfall and vent mist stop
when the water supply runs out. [Watch both states beside the refinery](examples/reedworks-v2/ingame/anim.gif).

[Reedworks III](examples/reedworks-v3/reedworks.yaml) turns the concrete terraces and steel
platform independently while the pipe mouths stay on the grid. Look for the paired solar racks,
the ribbed pressure vessel and small reflections in the settling bed.
[Compare the three versions with the refinery and chemical plant](examples/reedworks-v3/ingame/day.png)
or [review the working and idle checks](examples/reedworks-v3/ingame/motion.txt).

[Reedworks IV](examples/reedworks-v4/README.md) keeps III’s geometry for the machinery.
Compare [III and IV at full size](examples/reedworks-v4/ingame/v3-v4.gif) to see rust below
the vessel straps, mineral deposits on the pool rims and ferns rooted along the water.
The [material and planting guide](docs/REFERENCE.md#placing-wear-and-vegetation-from-a-reference)
shows how to place the same effects on another building.

[Reedworks V](examples/reedworks-v5/README.md) widens the deck by 26% at the front and
sets the piers farther back. [Compare IV and V](examples/reedworks-v5/ingame/v4-v5.gif)
to see how the overhang frames the waterfall and how the pressure vessel catches the light.
The [overhang and metal guide](docs/REFERENCE.md#broad-overhangs-and-reflective-metal)
includes a reusable spec fragment and a way to measure highlights in game.

[Reedworks VI](examples/reedworks-v6/README.md) routes a small copper line under a stepped
bronze header and lifts the mist clear of the planted roof. Compare [V and VI in motion](examples/reedworks-v6/ingame/v5-v6.gif)
and [at night with an idle VI](examples/reedworks-v6/ingame/night-detail.png).
The [lighting guide](docs/REFERENCE.md#service-lights-pipe-routes-and-mist) covers the reusable parts.

[Reedworks VII](examples/reedworks-v7/README.md) gives the mist a continuous rising curl
and clears space around a polished header. Compare [VI and VII at gameplay zoom](examples/reedworks-v7/ingame/gameplay.gif)
or [at full resolution](examples/reedworks-v7/ingame/v6-v7.gif). The
[modeling notes](docs/REFERENCE.md#fine-detail-at-gameplay-zoom) cover the reusable controls.

[Reedworks VIII](examples/reedworks-v8/README.md) breaks the straight header highlight
into uneven reflections. Watch [VII and VIII by day](examples/reedworks-v8/ingame/v7-v8.gif)
and [at night](examples/reedworks-v8/ingame/v7-v8-night.gif) to see how light catches the
mist. The [recipe for the two effects](docs/REFERENCE.md#hammered-metal-and-lit-mist)
also covers synchronized captures.

[Reedworks IX](examples/reedworks-v9/README.md) adds dirt along the pressure vessel bands,
rust below fasteners and broken concrete around the spillway. Compare the
[surface details](examples/reedworks-v9/ingame/details.png) or [watch VIII and IX](examples/reedworks-v9/ingame/v8-v9.gif).
The [wear guide](docs/REFERENCE.md#aging-metal-and-concrete) shows how to apply the same
effects to another building.

[Reedworks X](examples/reedworks-v10/README.md) cuts pieces out of the concrete
and reduces the texture on broad surfaces. Look under the solar panels and along
the roof in the [detail comparison](examples/reedworks-v10/ingame/details.png).
Compare [IX and X at gameplay zoom](examples/reedworks-v10/ingame/gameplay.gif)
or reuse the [casting and texture settings](docs/REFERENCE.md#chipped-silhouettes-and-quieter-surfaces).

The [image workflow](docs/REFERENCE.md) shows how to interpret a reference, place an outlet over a
basin and [check motion in game](examples/reedworks-v2/ingame/motion.txt). The [first](examples/reedworks/score/scorecard.md)
and [second](examples/reedworks-v2/score/scorecard.md) designs both scored 16/17 on still images.
The [third design](examples/reedworks-v3/README.md) reached 17/17. The animation comparison
shows what those scores miss.

## Benchmarks (Nauvis industrial)

| Entity | Kind | In game, beside its vanilla peer | Scorecard |
|---|---|---|---|
| [Chemical works](examples/chemical-works/chemical_works.yaml) | 5×5 building: stirred reactor, distillation column, tanks, cooling fan, oil refinery pipe connections | ![](examples/chemical-works/ingame/day.png) | [16 / 17 in band](examples/chemical-works/score/scorecard.md) |
| [Autocannon turret](examples/autocannon-turret/autocannon_turret.yaml) | 2×2 turret, 64 directions over a still pedestal | ![](examples/autocannon-turret/ingame/day.png) | [17 / 17 in band](examples/autocannon-turret/score/scorecard.md) |
| [Ore hauler](examples/ore-hauler/ore_hauler.yaml) | 2×3 vehicle, 64 directions | ![](examples/ore-hauler/ingame/day.png) | [16 / 17 in band](examples/ore-hauler/score/scorecard.md) |

All three pass seven checks for lighting, shadows, scale and placement. The
[hauler](examples/ore-hauler/score/where.png) has slightly
too many bright pixels. Its 2×3 design uses the game's 2×2 car collision footprint.
The turret and hauler shots predate the form pass. The last Gemini blind test predates the
pixel-feel, colour and form passes and the chemical works; it identified the fan-made sprites
every time.

## Audit a sprite

With the Python dependencies in [requirements.txt](requirements.txt), try a single transparent
64 px/tile frame against the [bundled measurements](docs/peers.json). This works without
Blender, Factorio or an API key.

```powershell
.venv\Scripts\python tools/score.py --image examples/chemical-works/score/fa-chemical-works-scored.png --tiles 5x5
```

For a mod folder or zip, use `tools/score.py --mod PATH --entity NAME` with Factorio installed.
Open `score/NAME/scorecard.md` for the measurements, suggested changes and `where.png`.
[How to run and interpret the audit](docs/WORKFLOW.md#score-and-iterate) covers custom peers,
kit specs and unavailable checks. The [calibration report](docs/CALIBRATION.md) shows how
32 vanilla sprites, 384 deliberate edits and 48 additional mild vehicle edits scored.
Five of six north-facing vehicles pass every metric when held out. In a separate
[validation on new views and unseen sprites](docs/archive/VEHICLE_VALIDATION.md), just 2 of 34
other headings passed with their design held out. Use `--heading NE` or another compass direction
for vehicles. [Direction-aware scoring](docs/INTERIOR_VALIDATION.md) reduced diagonal interior
straightness flags from 19 to 9 without losing edit detections. Compare matching headings.

To check how any mod defines its sprites (missing files, sheet sizes, frame grids, flags,
icons, loop seams), run `tools/lint.py PATH` with Factorio installed. See
[lint the sprite definitions](docs/LINT.md).

## What's here

| Path | What it does |
|---|---|
| [AGENTS.md](AGENTS.md), [.claude/skills/factorio-art/](.claude/skills/factorio-art/SKILL.md) | The agent workflow: brief → spec → look → build → in-game → score → fix. |
| [docs/SPEC.md](docs/SPEC.md) | Spec reference: placement, palette roles, every part, motions and validation. |
| [tools/kit.py](tools/kit.py) | Spec → model ([blender/fakit/](blender/fakit/) part library) → checks → quick look → render → pack → mod. |
| [tools/score.py](tools/score.py) | Scorecard against vanilla peers (brightness, highlights, colour, detail, readability, palette), optional Gemini critique and blind test. |
| [tools/gamedata.py](tools/gamedata.py) | Read entity layers from a local Factorio data dump and composite the first frame. |
| [tools/lint.py](tools/lint.py) | Technical lint of any mod's sprite definitions, from the game's own data stage: missing files, sheet and frame limits, frame grids, pixel grid, shadow and glow flags, masks, icons, loop seams and oversize sprites. Markdown and JSON report with a fix for each issue. |
| [tools/calibrate.py](tools/calibrate.py) | Test the audit on held-out vanilla entities and synthetic edits, then export numeric references. |
| [tools/paintover.py](tools/paintover.py) | Optional Gemini image-model paint-over of the still layer, put back pixel-exact with silhouette checks. |
| [docs/STYLE_GUIDE.md](docs/STYLE_GUIDE.md) | The art bible: projection, lighting, layers, palette, materials, animation and limits, each with how it was measured and the FFF sources. |
| [docs/FFF_NOTES.md](docs/FFF_NOTES.md) | Notes on every Friday Facts post about the art: Wube's pipeline, how they brainstorm and redesign entities, and what the engine does to sprites. |
| [docs/WORKFLOW.md](docs/WORKFLOW.md) | Step-by-step pipeline, config reference and troubleshooting. |
| [blender/factorio_rig.py](blender/factorio_rig.py) | Blender rig and renderer (CLI + add-on panel). Builds the camera, sun, ground, tile guides and weathered material library, then renders `main`, `anim`, `shadow`, `glow`, `mask` and `integration` layers in 1, 4 or N directions. |
| [blender/addon/](blender/addon/) | **Factorio Art** add-on for hand-made models: a sidebar panel that sets up the rig for a building, turret or vehicle, assigns library materials, previews one direction and renders the kit's layers in the background. Its output packs, mods and scores like a spec. |
| [tools/spritesheet.py](tools/spritesheet.py) | Packer: sheets plus vanilla-format `.lua` metadata, `-graphics.lua`, icon, style check against vanilla, GIF and HTML preview. |
| [tools/ingame_shot.py](tools/ingame_shot.py) | In-game check: runs Factorio with a throwaway profile, places your entity beside a vanilla building, and saves day, night and animation screenshots plus a report comparing detail, highlights and shadow with vanilla. |
| [tools/resource_kit.py](tools/resource_kit.py), [docs/RESOURCES.md](docs/RESOURCES.md) | Raw resources from a YAML spec: the 8 x 8 ore sheet, item icons with mipmaps and belt variations, mining particles, the plate and a molten-metal fluid, then a mod. Example: [gold](examples/gold/gold.yaml) in [mods/fa-gold](mods/fa-gold/). [tools/ingame_resources.py](tools/ingame_resources.py) places the patches, belts and tanks beside iron and copper in game. |
| [tools/creature_kit.py](tools/creature_kit.py), [docs/CREATURES.md](docs/CREATURES.md) | Creatures from a YAML spec: a jointed arthropod modelled, rigged and animated in Blender (run, feed, death in 16 directions), its nest, tiers that share one tinted sheet, then a mod with a behaviour script. Example: the [arc mite](examples/arc-mite/arc_mite.yaml), a power parasite, in [mods/fa-arc-mite](mods/fa-arc-mite/). [tools/ingame_creatures.py](tools/ingame_creatures.py) checks the behaviour and the look in game. [tools/creature_mesh.py](tools/creature_mesh.py) turns local image-to-3D output into a rigged shell or a labelled nest mound (optional, `requirements-mesh.txt`). |
| [examples/demo-machine/](examples/demo-machine/) | Procedural 3×3 machine with a fan, flywheel, piston, lamps and tint panel. Exercises the whole pipeline. |
| [mods/fa-demo-machine/](mods/fa-demo-machine/) | Working example mod using the packed sprites. It loads in Factorio 2.1. |

## The measured essentials

* **Camera:** orthographic, **45°** tilt, square pixels, **64 px/tile** (`scale = 0.5`).
  A ground circle shows as a 1 : 0.71 ellipse.
* **Placement:** model on a real N×N m footprint. Its **south edge sits on the bottom of the tile
  square**, and height overhangs upward. The camera is aimed at `0.2071·N` north of centre.
* **Sun:** from the **west**, about **50°** up. Shadows fall east, strong ambient, heavy AO.
* **Layers:**
  * the body, split into static base + animated parts;
  * a **pure-black shadow** (`draw_as_shadow`; the engine applies opacity);
  * **RGB-on-black glow** (`draw_as_glow`, additive, usually in `working_visualisations`);
  * a **greyscale mask** (`apply_runtime_tint`, tint alpha 0.5).
* **Colour:** dark (mean value 0.26–0.38), warm (R > G > B), chroma (CIELAB C*) about 5–14, near-black crevices.
* **Edges:** thin, bright glints on convex edges facing the sun. Vanilla's brightest 1 % of pixels
  reach 0.89–0.93; the material library's edge highlights match that.

## Quick start: the kit

```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
.venv\Scripts\python tools/kit.py look examples/chemical-works/chemical_works.yaml --blockout
```

```powershell
.venv\Scripts\python tools/kit.py all examples/chemical-works/chemical_works.yaml --mod mods/fa-chemical-works
```

```powershell
.venv\Scripts\python tools/ingame_shot.py mods/fa-chemical-works --compare oil-refinery --compare chemical-plant --recipe sulfur --setup examples/chemical-works/setup.lua --out examples/chemical-works/ingame
```

```powershell
.venv\Scripts\python tools/score.py examples/chemical-works/chemical_works.yaml --mod mods/fa-chemical-works
```

`look` writes a quick PNG to check before the full render. `all` renders, packs and writes the mod. Set `BLENDER_EXE` if Blender is not on PATH.

Image-to-3D models such as Hunyuan3D-2 can supply single parts (`type: mesh`, made by
[tools/mesh_from_image.py](tools/mesh_from_image.py) on a local ComfyUI), and a Gemini image
model can paint over the still layer ([WORKFLOW.md](docs/WORKFLOW.md#automated-paint-over-with-gemini)).
Both are optional; everything else runs offline.

## Quick start: hand-modelled (the demo machine)

```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
blender -b --factory-startup --python examples/demo-machine/build_demo_machine.py
```

```powershell
blender examples/demo-machine/demo_machine.blend -b --python blender/factorio_rig.py -- render --config examples/demo-machine/demo_machine.json --out examples/demo-machine/renders
```

```powershell
.venv\Scripts\python tools/spritesheet.py examples/demo-machine/renders --out mods/fa-demo-machine/graphics/entity/fa-demo-machine --mod-path "__fa-demo-machine__/graphics/entity/fa-demo-machine"
```

To see it in the real game, next to a vanilla assembling machine (a game window opens for about
45 s; your own settings, saves and mods are untouched):

```powershell
.venv\Scripts\python tools/ingame_shot.py mods/fa-demo-machine --out examples/demo-machine/ingame
```

![in-game check](examples/demo-machine/ingame/day.png)

To play with it, copy `mods/fa-demo-machine` into your Factorio `mods` folder as `fa-demo-machine_0.1.0`.

For your own model, install the add-on (`python blender/addon/build.py` builds
`blender/addon/dist/factorio_art-1.0.0.zip`) and use the **Factorio** tab in the 3D view sidebar.
*Set Up Rig*, model on the footprint guide, sort the parts into `Static` / `Moving`, then
*Preview* and *Render Layers*. It writes `NAME.json`, which `tools/kit.py pack`, `tools/kit.py mod`
and `tools/score.py` take in place of a spec. See
[Your own model](docs/WORKFLOW.md#your-own-model-the-blender-add-on).

Tested with Blender 5.2.2 (Cycles, OptiX) and Factorio 2.1.25. The 32-frame demo renders in about
40 s on an RTX 3060.

## License

GPL-3.0-or-later: see [LICENSE](LICENSE). It covers this repository's code, docs and art.
Factorio and its graphics, which appear in the in-game screenshots, belong to Wube Software.
