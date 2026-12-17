# Workflow: from Blender model to animated Factorio entity

This mirrors Wube's own pipeline (FFF-146 / FFF-218), with every manual step scripted:

```
 model (Blender) ──► factorio_rig.py render ──► [optional paint-over] ──► spritesheet.py ──► mod
                      main/anim/shadow/            Krita/Photoshop           sheets + .lua
                      glow/mask/integration        on the frames             graphics.lua, previews
```

Read [STYLE_GUIDE.md](STYLE_GUIDE.md) first. It explains *why* every number below is what it is.

## The fast path: describe it, don't model it

For most entities, write a **spec** instead of modelling by hand. A spec lists parts (housing,
tank, chimney, gears, crank press, conveyor, barrel, wheel, imported mesh...) and where each one
sits. `tools/kit.py` builds the model from a parametric part library that already follows every
rule in this document, then runs sections 3–6 for you:

```
 spec.yaml ──► kit.py build ──► kit.py look ──► kit.py all ──► ingame_shot.py ──► score.py
               model + checks    quick PNG       render, pack,   beside vanilla     scorecard
                                                 write mod                          (+ critique)
```

```powershell
.venv\Scripts\python tools/kit.py look examples/chemical-works/chemical_works.yaml --blockout
```

```powershell
.venv\Scripts\python tools/kit.py all examples/chemical-works/chemical_works.yaml --mod mods/fa-chemical-works
```

The spec format is in [SPEC.md](SPEC.md); the agent workflow is in
[.claude/skills/factorio-art/SKILL.md](../.claude/skills/factorio-art/SKILL.md). The sections
below are the manual path, and they explain what the kit does underneath.

## Your own model: the Blender add-on

If you model by hand instead of writing a spec, the **Factorio Art** add-on gives your scene the
kit's rig, material library and layers. It writes the same folder the kit writes, so `kit.py
pack`, `kit.py mod` and `score.py` take your model as they take a spec. Build the zip, then
install it in Blender 4.2+ (tested on 5.2) with *Edit › Preferences › Add-ons › ⌄ › Install from
Disk…*, or drag it onto the Blender window:

```powershell
python blender/addon/build.py
```

The zip (`blender/addon/dist/factorio_art-1.0.0.zip`) carries `blender/factorio_rig.py` and
`blender/fakit/layout.py`, so it renders with the kit's own code. Its panels are in the
**Factorio** tab of the 3D view sidebar (N):

| Panel | What it does |
|---|---|
| Factorio Entity | Name, kind (building, turret, vehicle), footprint in tiles and directions. *Set Up Rig* adds the camera, sun, ground and tile guides of [section 1](#1-set-up-the-scene), `FA_Pivot`, and the `Static` and `Moving` collections (`Base` too for a turret). |
| Model | Moves the selection into `Static`, `Moving` or `Base` and hangs it from `FA_Pivot` (a turret's pedestal comes off it). Assigns an `FA_*` [library material](#material-library) to the selected objects, or in Edit Mode to the selected faces. Lists what would go wrong, with a button where there is a fix. |
| Render | *Preview* renders a still of the chosen direction over dirt with its shadow, at 64 px/tile. *Render Layers* renders every layer, direction and frame in a background Blender with a progress bar, then shows the command that packs the result. |

Model as [section 1](#modelling-rules-the-important-ones) says: 1 Blender unit is 1 tile and the
footprint is centred on the origin. A building's front faces south (−Y); a turret head or a
vehicle faces north (+Y). Animated parts go in `Moving` and loop over the scene's frame range:
render 1..N, and frame N+1 must equal frame 1. Lamps and tint masks are found from their
materials (rules 5 and 6).

The add-on picks the layers the kit does ([SPEC.md](SPEC.md#kinds-and-what-gets-rendered)). A
building gets `base`, `anim` when `Moving` holds objects, `shadow`, `glow` when a material emits
and `mask` when one is a mask material. A turret or vehicle gets `main` and `shadow` in every
direction, plus `glow` and `mask` on the same terms. A turret also gets a still `-pedestal`
render of its `Base`. The canvas fits the model and its shadow unless you set one. The output
folder (default `//factorio/`, beside the .blend) is laid out like a spec's folder:

| Path | What it is |
|---|---|
| `NAME.json` | Entity file: name, kind, tiles, directions, `handmade: true`. Use it where a command takes a spec. Keys you add (`title`, `pack`, `prototype`) are kept between renders. |
| `build/NAME.render.json`, `build/renders/` | The render config ([section 2](#2-describe-the-layers-entity-json)) and the frames ([section 3](#3-render)). |
| `build/NAME.blend` | The scene as it was rendered. `kit.py render NAME.json` renders it again. |

Then pack it, write the mod and audit it as for a spec (`kit.py build` doesn't apply: there are
no parts to build):

```powershell
.venv\Scripts\python tools/kit.py pack path/to/factorio/NAME.json --mod mods/NAME
```

```powershell
.venv\Scripts\python tools/kit.py mod path/to/factorio/NAME.json --mod mods/NAME
```

```powershell
.venv\Scripts\python tools/score.py path/to/factorio/NAME.json --mod mods/NAME
```

`blender/addon/smoke_test.py` installs the add-on in a throwaway Blender profile, builds a
building, a turret and a vehicle from primitives through its operators, then renders, packs and
audits them.

---

## 0. Install

* Blender 4.2+ (tested on **5.2**). Cycles is used; an NVIDIA GPU (OptiX) makes a 32-frame building render in under a minute.
* Python 3.10+ with Pillow and NumPy for the packer:
  ```powershell
  python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
  ```
* Optional UI: the **Factorio Art** add-on ([Your own model](#your-own-model-the-blender-add-on)).
  `blender/factorio_rig.py` also installs on its own as a minimal panel: *Build / Update Rig*,
  *Add Factorio Materials*, *Render All Layers*.

---

## 1. Set up the scene

```powershell
blender my_entity.blend -b --python blender/factorio_rig.py -- setup --tiles 3 3 --save
blender my_entity.blend -b --python blender/factorio_rig.py -- materials --save
```

This creates a collection **`FA_Rig`** containing:

| Object | What it is |
|---|---|
| `FA_Camera` | Orthographic, tilted 45°, 1 Blender unit = 1 tile = 64 px. Aimed at the ground point `(0, 0.2071·depth, 0)`, so the render centre is the entity position. |
| `FA_Sun` | Rotation `(0°, -40°, 3°)`: 50° elevation, light from the west, shadows fall east. |
| `FA_Ground` | Invisible light blocker and warm bounce. Becomes a shadow catcher or AO receiver only in those passes. |
| `FA_TileSquareGuide` | Wire grid showing **exactly where the in-game tiles are** as seen by this camera. Its cells are 1 × 1.414 m on the ground, which look square on screen. Not rendered. |
| `FA_FootprintGuide` | The real N×N m footprint to model on. Not rendered. |

It also creates an empty **`FA_Pivot`** at the origin. Parent your model to it if you need several directions.

### Modelling rules (the important ones)
1. **Model on a real N×N m footprint centred on the origin, front = −Y (south).** The rig places
   the camera so the south edge of the footprint lands on the bottom of the tile square, exactly
   like vanilla buildings. Do not stretch the model.
2. **Fill the square.** A box of height ≈ 0.41·N m exactly fills the N-tile square on screen.
   Chimneys and towers may overhang upward. Nothing should stick out sideways or below.
3. **Put things in collections by role.** The usual setup is `Static` (never moves) and `Moving`
   (animated parts). Keep collections flat. Objects left in the root *Scene Collection* are always
   rendered, and the rig warns about them.
4. **Animate in seamless loops.** Render frames 1..N; frame N+1 must equal frame 1. Use linear
   keys (Preferences › Animation › Default Interpolation = Linear). Rotational symmetry helps: a
   6-blade fan only needs 60° (or 120°) per loop.
5. **Lights:** give lamp and fire surfaces an emissive material (`FA_Lamp_*`, or any material whose
   Principled *Emission Strength* is a plain value). In main passes emission is turned off (lamps
   appear "off", like vanilla). The glow pass renders only the light.
6. **Tint masks:** give recolourable parts a material whose name starts with `FA_Mask` or `MASK`,
   or that has the custom property `fa_mask = 1`. Keep that paint **desaturated** (FFF-218).
7. **Detail density.** Vanilla is full of greebles: rivets, pipes, cables, vents and hatches. Each
   should read as a clear light/dark shape at 64 px per tile. Bevel every hard edge, because edge
   highlights are what make Factorio sprites readable.

### Material library
`materials` adds Cycles materials tuned to the vanilla palette. Paint colours from the measured
clusters are combined with:
* AO-driven cavity grime,
* **edge highlights**: every edge is rounded in shading by a 1.5 cm Bevel normal, and convex
  edges become polished light metal that glints in the sun (concave corners keep their grime);
  on brass and copper the polished edge stays brass or copper,
* chipped paint: a rust-brown rim with bare metal inside, mostly along edges,
* rust blotches in tones from dark brown to orange,
* dirt creeping up from the ground,
* vertical rust run-off streaks,
* oil and soot stains and pale dust on top faces,
* a 2 cm grain and a 5 cm warm/cool drift, so surfaces vary in hue and not only in brightness.

The weathering strengths are `WEATHERING` in `factorio_rig.py`; a spec overrides them with
`render: {weathering: {...}}` ([SPEC.md](SPEC.md#weathering)).

`FA_Paint_Cream/Blue/Green/RustRed`, `FA_Steel_Dark`, `FA_Iron_Rusty`, `FA_Copper`, `FA_Brass`,
`FA_Concrete`, `FA_Rubber`, `FA_Hazard` (stripes), `FA_Mask`, `FA_Lamp_Green/Orange/Blue/Red`.
Duplicate one and change the paint colour to make your own.

Edge highlights are tuned so the demo's brightest pixels match vanilla. To change them for one
entity, add an `edge_highlights` object to its config and re-run `materials` with that config:

```json
"edge_highlights": { "radius": 0.015, "amount": 1.0, "color": "#f4efe6",
                     "roughness": 0.18, "specular": 1.0, "metallic": 0.3 }
```

`radius` is in metres: much above 0.02 the highlight swallows thin parts such as hazard trims.
`amount` 0 turns highlights off.

---

## 2. Describe the layers (entity JSON)

Example: [`examples/demo-machine/demo_machine.json`](../examples/demo-machine/demo_machine.json)

```json
{
  "name": "my-entity",
  "tiles": [3, 3],
  "canvas": [5, 7],
  "frames": [1, 32],
  "animation_speed": 0.5,
  "layers": [
    { "name": "base",   "pass": "main",   "collections": ["Static"], "frames": "still" },
    { "name": "anim",   "pass": "main",   "collections": ["Moving"], "holdout": ["Static"] },
    { "name": "shadow", "pass": "shadow", "collections": ["Static", "Moving"], "frames": "still" },
    { "name": "glow",   "pass": "glow",   "collections": ["Static", "Moving"], "frames": "still",
      "flags": { "working_visualisation": true, "fadeout": true } },
    { "name": "mask",   "pass": "mask",   "collections": ["Static"], "holdout": ["Moving"], "frames": "still" }
  ]
}
```

**Passes**

| pass | output | how it's rendered |
|---|---|---|
| `main` | RGBA body | Listed collections are visible and `holdout` collections are transparent but still occlude. With `contact_ao` (default when there's no holdout), a second render captures ground-only AO. The packer merges it as the soft dark skirt. |
| `shadow` | black + alpha | Collections are *indirect only*: they cast shadows but are invisible. The ground is a shadow catcher, world light is off, and only the sun is on. |
| `glow` | RGB on black | Sun, sky and ground are off. Only emission shows, and surfaces stay black but still occlude. |
| `mask` | greyscale + alpha | Mask materials are swapped to white diffuse (keeping their shading). Everything else becomes holdout. |
| `integration` | black + alpha | Ground AO with a wider radius, for `integration_patch`. |

**Why split `base` and `anim`?** It's what vanilla does. The static body is one frame repeated with
`repeat_count`, and only the moving parts take a full sheet. The static parts render as *holdout*
in the anim pass, so anything in front of a moving part correctly hides it.

**All config keys** (defaults are in `DEFAULTS` at the top of `factorio_rig.py`):

| key | default | meaning |
|---|---|---|
| `name` | — | file prefix for sheets and Lua |
| `tiles` | `[3,3]` | footprint `[east-west, north-south]` |
| `canvas` | `max(tiles)+4` square | render area in tiles. Enlarge it if the packer warns that a sprite touches the border. |
| `supersample` | `2` | render at 2× and let the packer downsample |
| `samples` / `denoise` / `device` | `128` / `true` / `auto` | Cycles quality and device |
| `anchor` | `footprint` | `center` for vehicles, turrets and units |
| `target_offset` | `[0,0,0]` | nudge the camera target (metres) |
| `sun_rotation_deg`, `sun_strength`, `sun_angle_deg`, `sun_color` | `[0,-40,3]`, `3.6`, `1.0`, warm white | lighting |
| `world_color`, `world_strength` | cool grey, `0.55` | sky ambient |
| `view_transform`, `look`, `exposure` | `Standard`, `Medium High Contrast`, `-0.2` | colour management. Calibrated with the edge highlights so values match vanilla buildings. |
| `edge_highlights` | see [Material library](#material-library) | used by the `materials` command, not by `render` |
| `contact_ao`, `contact_ao_distance` | `true`, `0.45` m | dark skirt around the base |
| `integration_distance` | `1.2` m | radius for the `integration` pass |
| `main_emission` | `0` | emission multiplier in main passes (`0` = lamps off) |
| `directions`, `direction_mode`, `pivot` | `1`, `auto`, `FA_Pivot` | 2/4 → `4way` (separate N/E/S/W sheets); anything else → `rotated` (one RotatedAnimation sheet, one row per direction). The pivot is rotated clockwise. |
| `frames` | scene range | default frame range for animated layers |
| `animation_speed` | `0.5` | written into the generated Lua |

**Per-layer keys:**
* `name`, `pass`
* `collections`, `holdout`
* `frames` (`"still"` or `[a, b]`), `still_frame`
* `contact_ao`
* `flags`. These are passed into the Lua:
  * `working_visualisation`, `fadeout`, `synced_fadeout`, `constant_speed`, `always_draw`
  * `effect` (`"flicker"`, `"uranium-glow"`)
  * `draw_as_light` (instead of `draw_as_glow`), `blend_mode`
  * `apply_recipe_tint`, `apply_tint`

---

## 3. Render

```powershell
blender my_entity.blend -b --python blender/factorio_rig.py -- render --config my_entity.json --out renders/my_entity
```

Useful flags:
* `--quick` gives a draft (16 samples, no supersampling).
* `--frames 1 4` renders only part of the loop.
* `--only base,shadow` re-renders some layers and keeps the rest of the manifest.

Output: `renders/my_entity/<layer>/<direction>/<frame>.png` plus `manifest.json`.

---

## 4. (Optional) paint-over, as Wube does

FFF-146: nearly every vanilla sprite gets hand-painted **contrast and edge-clarity** passes. The
render is duplicated with *Multiply* and *Screen*, then painted through black masks.

* For static layers, open `renders/<entity>/base/0/0000.png` in Krita or Photoshop and paint. Keep
  the canvas size, and keep the file at 2× if you supersampled. Then run the packer.
* For animated layers, do the same with a batch action or AE-style comp per frame. Or rely on the
  packer's automatic stand-in for those masks: `--cavity` and `--edges` (Multiply into pixels
  darker than their surroundings, Screen onto pixels lighter, at 1 to `--contrast-radius` px),
  `--clarity` (local contrast) and `--highlights` (a Screen pass on bright local peaks, the
  paint-over's highlight strokes). `kit.py` sets them by kind ([SPEC.md](SPEC.md#kinds-and-what-gets-rendered)).
  `--sharpen` (a 1 px unsharp mask) is off by default: it adds the 1 px outlines and pixel noise
  that vanilla doesn't have.

### Automated paint-over with Gemini

`tools/paintover.py` sends a still layer to a Gemini image model with a Wube-style paint-over brief
(edge highlights, worn paint, rust streaks, grime, no outlines) and puts the result back
pixel-exact:

```powershell
.venv\Scripts\python tools/paintover.py examples/chemical-works/build/renders
```

```powershell
.venv\Scripts\python tools/spritesheet.py examples/chemical-works/build/renders-painted --out mods/fa-chemical-works/graphics/entity/fa-chemical-works --mod-path "__fa-chemical-works__/graphics/entity/fa-chemical-works"
```

* The model sees the whole machine (the still layer with the first animation frame on top), so it
  doesn't invent parts where moving parts go. Only the still layer is changed, and only where no
  moving part covers it.
* `--mode detail` (default) keeps the render's colour and light and adds the painting's fine
  detail, clipped to ±`--detail-clip`. Image models like to draw outlines and add moss or colour
  shifts, and this mode can't pass those through; near the silhouette it may only darken.
  `--mode blend --strength 0.5` mixes the painting in when the model behaved.
* Paintings whose silhouette drifts (IoU below `--min-iou`, default 0.85) are refused.
* Each run saves `paintover-*.png` (render | painting | kept result) and the raw painting, so
  `--reuse` can re-tune the post-processing without new calls.
* Models: `gemini-3.1-flash-image` (default), `gemini-3-pro-image` (best),
  `gemini-3.1-flash-lite-image` (cheapest). Image generation needs a Gemini key with billing; the
  free tier has no image quota.
* A local alternative (FLUX.2 klein image-to-image with a vanilla-style LoRA) was tested. It works
  but helps only a little. A clay blockout painted into a concept was more useful: see
  [DIFFUSION.md](DIFFUSION.md).

---

## 5. Pack

```powershell
python tools/spritesheet.py renders/my_entity --out my-mod/graphics/entity/my-entity --mod-path "__my-mod__/graphics/entity/my-entity" --reference "C:/Program Files (x86)/Steam/steamapps/common/Factorio/data/base/graphics/entity/assembling-machine-2/assembling-machine-2-base"
```

Per layer you get `my-entity-<layer>.png` and **`my-entity-<layer>.lua`**, the exact metadata
format of the vanilla files that `util.sprite_load` reads:

```lua
return
{
  width = 118,
  height = 140,
  shift = util.by_pixel( 1.0, -5.5),
  line_length = 8,
}
```

The packer also:
* downsamples with premultiplied-alpha Lanczos;
* adds local contrast and contrast masks (`--clarity`, `--cavity`, `--edges`) and, with
  `--highlights N`, screens bright local peaks toward white (main layers);
* makes shadows pure black with levelled alpha (`--shadow-levels`);
* merges and levels contact AO (`--ao-levels`, `--ao-strength`);
* trims every frame to one even-sized box;
* picks `line_length` and splits into `-1.png`, `-2.png` with `lines_per_file` above 8192 px;
* checks every frame rectangle against the file, like the engine does.

It also writes:
* **`my-entity-graphics.lua`**: a ready `CraftingMachineGraphicsSet`. Animation layers get
  `repeat_count`/`frame_count`, the shadow gets `draw_as_shadow`, masks get
  `apply_runtime_tint`, and glow goes into `working_visualisations` with `draw_as_glow` + additive.
  For 4-way entities it writes `Animation4Way` tables, and for rotated ones `RotatedAnimation` with
  `direction_count`.
* **`my-entity-icon.png`** (64×64).
* A **style check**: value and chroma stats of your main layers against vanilla's measured
  ranges, plus the warm-bias check.
* **`preview/<name>-preview.gif`** (day and night) and **`preview/<name>-preview.html`**: a
  self-contained player that composites like the game. It shows merged shadows, tinted masks and
  additive glow, has night mode, zoom, a tile grid and per-layer toggles, and draws vanilla
  `--reference` sprites alongside at the same scale. Serve the folder (`python -m http.server`)
  or open the file directly.

---

## 6. Use in a mod

See [`mods/fa-demo-machine/data.lua`](../mods/fa-demo-machine/data.lua):

```lua
local graphics = require("__my-mod__/graphics/entity/my-entity/my-entity-graphics")
local machine = table.deepcopy(data.raw["assembling-machine"]["assembling-machine-2"])
machine.name = "my-entity"
machine.graphics_set = graphics
```

For other entity types, take `graphics.animation` (and `graphics.working_visualisations`) and put
them wherever that prototype expects an `Animation` or `RotatedAnimation`. Or call
`util.sprite_load("__my-mod__/graphics/entity/my-entity/my-entity-anim", { frame_count = 32, scale = 0.5 })`
yourself, the same way vanilla does.

To check that the data stage loads and the sprite definitions hold up (no window opens), lint
the mod. See [Lint the sprite definitions](#lint-the-sprite-definitions).

```powershell
.venv\Scripts\python tools/lint.py mods/my-mod
```

---

## 7. Check it in-game

[`tools/ingame_shot.py`](../tools/ingame_shot.py) puts your entity in the real game beside a
vanilla building, takes screenshots and measures the difference:

```powershell
.venv\Scripts\python tools/ingame_shot.py mods/fa-demo-machine --out examples/demo-machine/ingame
```

A game window opens for about 45 s and closes by itself. You get:

| File | What it is |
|---|---|
| `day.png`, `night.png` | Your entity beside vanilla (default `assembling-machine-2`), bottoms aligned, at 64 px per tile (1:1 with the sprites). Both are powered and working, so working visualisations and glows show. |
| `anim.gif` | The animation as the engine plays it. |
| `report.md` | Brightness, chroma, fine detail, shadow darkness and shadow reach of each entity, next to the vanilla building's. |
| `layout.json` | Where everything was placed, and each entity's status (`working`, `no_power`, `no_recipe`, …). |
| `measured.png` | Only with `--masks`: what the report counted as building (bright) and as shadow (magenta). |

**Reading the report.** Building and shadow pixels are found by comparing with a bare-ground shot
taken after the entities are removed, so the ground texture doesn't skew the numbers.
* **Shadow darkness should equal vanilla's (0.50).** The engine sets it. A lighter value means your
  shadow sprite has partial alpha.
* **Shadow reach grows with height.** It's measured east of the footprint, in tiles.
* **Fine detail and the p99 highlights** are where a plain render usually falls behind. With
  the material library's edge highlights, the demo scores 0.95× vanilla's detail and +0.03
  highlights. Before them it scored 0.72× and −0.08.

**It never touches your own game.**
* **Separate profile:** Factorio runs with a throwaway profile (its own config, mods folder and
  saves) in your temp folder. It's deleted afterwards.
* **Base game only:** built-in expansions stay off unless your mod requires them (or you pass
  `--enable space-age`).
* **Steam relaunch:** started outside Steam, Factorio relaunches itself through Steam. The script
  follows the new process, and it only ever closes game processes that use the throwaway profile.
* **Load errors:** if your mod fails to load, it prints Factorio's error and closes the game.

| Option | Default | Meaning |
|---|---|---|
| `--entity NAME` | entity named like the mod, else the placeable entities the mod created | What to place. Repeatable. |
| `--compare NAME` | `assembling-machine-2` | Vanilla building(s) to place alongside. Repeatable; `none` to skip. |
| `--all-directions` | off | Place your entity facing N, E, S and W. |
| `--recipe` / `--fuel` / `--furnace-input` | `iron-gear-wheel` / `coal` / `iron-ore` | What gets your entity working. |
| `--setup FILE.lua` | none | `return function(entity, info) ... end` for anything else: lab packs, fluids, circuit conditions. |
| `--extra-mod PATH` / `--enable NAME` | none | Load mods yours depends on. |
| `--tile` / `--zoom` | `dirt-4` / `2` | Ground and scale. Zoom 2 = 64 px per tile. |
| `--frames` / `--every` / `--warmup` | `32` / `2` / `240` | Animation shots, ticks between them, ticks before the first shot. |
| `--factorio PATH` | auto (Steam libraries, `FACTORIO_EXE`) | The game executable. |
| `--masks`, `--keep-frames`, `--keep-profile` | off | Extra outputs. A kept profile may hold a copy of your Steam Cloud blueprint storage. |

---

## Lint the sprite definitions

[`tools/lint.py`](../tools/lint.py) checks how a mod defines its sprites: the files, sizes,
frame grids, flags and icons the engine reads. It works on any Factorio 2.x mod, not only kit
output. It needs Factorio installed but opens no window.

```powershell
.venv\Scripts\python tools/lint.py mods/fa-chemical-works
.venv\Scripts\python tools/lint.py path\to\some-mod_1.2.3.zip --extra-mod path\to\its-dependency
.venv\Scripts\python tools/lint.py base --entity assembling-machine-2 --entity gun-turret
.venv\Scripts\python tools/lint.py space-age --no-pixels
```

The tool runs the game's data stage through `tools/gamedata.py` (`factorio --dump-data`, cached
in `.cache/gamedata/`), once with the mod and once without it. It sees the final prototypes
after every `data-updates` and `data-final-fixes`, and it knows which entities the mod adds. It
also checks vanilla entities whose graphics use the mod's files, as in a reskin. `--entity NAME`
checks only the named entities. A built-in mod works as the target too. For `base` there is no
run without it, so the tool picks the entities that use `__base__` files. Use trusted mods: the
game runs their data-stage Lua.

For each entity it walks every sprite, animation and icon definition: `graphics_set`, working
visualisations, turret states, vehicle animations, pictures, water reflections and the icons of
the entity and its item. It writes `lint/NAME/lint.md` and `lint.json` (or `--out DIR`). The
Markdown is a table of severity, rule, entity, key path, file, problem and fix. A problem found
at several keys is one line. The JSON lists every key, plus how far each entity's visible sprite
reaches past its selection box (`extents`, in tiles). The exit code is 1 on any error, 2 with
`--strict` and any warning, and 3 if the data stage fails. `--no-pixels` skips the checks that
decode images: `base` then takes seconds instead of about two minutes.

Severities: an **error** means the game refuses the sprite or draws it plainly wrong. A
**warning** is a likely bug. A **note** (info) is a choice to check, or something vanilla also
does. The art rules (pixel grid, flags judged by content, masks, size) apply only to player-built
entities on the grid and to vehicles, and only to body layers. Reflections, circuit connectors,
connection tilesets, integration patches, remnants, UV maps and light textures are left out.

Frame layouts follow the prototype docs and were checked against vanilla sheets. Rotated
animations with `line_length` 0 put one direction per row (gun turret raising). Rotated stripes
tile frames × directions in bands (car, character). With `filenames`, each file holds
`lines_per_file` lines of `slice` (else `line_length`) pictures, and the game opens only the
files those reach. A `frame_sequence` reads only the frames it names, so the sheet may hold
fewer than `frame_count` (cryogenic plant), but `frame_count` stays the stride between
directions (worms read 9 of 10 frames each). `duplicate_first_direction` is not in the docs:
vanilla's railgun turret uses it on sheets that hold one direction's frames, so every
direction reads those.

| Rule | Severity | Checks | Source |
|---|---|---|---|
| `missing-file`, `unknown-mod`, `unreadable-file` | error | Every image a sprite or icon names opens. | |
| `frame-size` | error | Frame width and height within 0–4096 px. | Prototype docs, `SpriteSource` |
| `image-too-wide` | error | Image width at most 8192 px. | Prototype docs, `line_length`: the engine limits input files to 8192 px wide |
| `image-too-tall` | warning | Image height at most 8192 px. | The docs state the limit for width only. No vanilla sheet is taller than 8192 px (rails are exactly that). |
| `animation-length` | error | `frame_sequence` at most 255 frames. | Prototype docs, `AnimationFrameSequence` |
| `flag-conflict` | note | More than one of `draw_as_shadow`, `draw_as_glow` and `draw_as_light`. | Prototype docs: shadow wins over glow, glow over light |
| `outside-image` | error | Every frame that `frame_count`, `frame_sequence`, `line_length`, `direction_count`, `variation_count`, `stripes`, `filenames`, `slice` and `lines_per_file` address lies inside its image. | The game refuses to load such a sprite. |
| `filenames` | error, note | With `filenames`: `lines_per_file` is set and there are files for every frame (error). Files past the last one read are never opened (note). | Prototype docs, `Animation::filenames`. Vanilla's big volcanic rock lists a 17th file for 16 variations, and the file doesn't exist. |
| `grid-mismatch` | warning, note | The image is a whole number of frames. A warning when the leftover pixels split evenly over the columns or rows read: the frames are really wider or taller and the animation drifts. Otherwise a margin (note). | |
| `unused-frames` | note | The sheet holds more frames than the definitions read. A short `frame_count` that cuts a loop also shows as `loop-seam`. | Vanilla has two (rocket silo steam, belt reader). |
| `scale-grid` | warning | `scale` gives 32, 64 or 128 sprite px per tile, so pixels land on the screen's grid. | |
| `low-res` | note | Scale 1, 32 px per tile. | Vanilla grid entities: scale 0.5 on 1524 body layers, 0.25 on 36, 1 on 17 |
| `shift-grid` | note | The frame's top-left corner lands on the 64 px/tile grid. The fix gives the corrected `util.by_pixel`. | Vanilla: 1504 of 1524 HR body layers (98.7 %). Wube offsets odd sizes by half pixels. |
| `shadow-flag` | warning, note | An all-black layer drawn as a normal sprite. A warning when its mean alpha is above 0.5 or the file is named like a shadow; soft black (an overlay) is a note. | All 427 vanilla shadow layers are all black, mean alpha median 0.94 (5th percentile 0.56). Darkening overlays: 0.14–0.38. |
| `light-flag` | error, warning | A mostly opaque black layer with bright pixels, drawn with the normal blend: a black box. An error when the file is named like a light or glow. | Vanilla additive layers are opaque rectangles, 81 % black. |
| `no-alpha`, `empty-layer` | warning, note | A body layer without alpha (a warning when the frame border is a flat background), or with no visible pixel. | Vanilla's oil refinery has an opaque patch (note). |
| `layer-cycle`, `layer-speed` | warning, note | Layers of one animation cover the same cycle (`frame_count` × `variation_count` × `repeat_count`); `animation_speed` is set once. | Prototype docs, `Animation::layers`: only the first layer's speed is used |
| `mipmap-animation` | note | `mipmap_count` on an animation. | Prototype docs: only loaded for icons |
| `loop-seam` | warning | The step from the last frame to the first is at most 3× the median step between frames (`--seam-ratio`). One-shot and state animations (opening, raising, warm-up, connections, indicators), flickers between two pictures, direction sheets and shadows are skipped. | |
| `no-mask` | warning | No `apply_runtime_tint` layer where at least half the vanilla entities of the same type have one. | |
| `oversize` | warning | The visible sprite reaches past the selection box (left, right or below) by more than 1.6 tiles or half the box's shorter side. Vehicles are compared with the circle round their box, and `east` and `west` pictures with the turned box. Rails, turret heads, pipe pictures (drawn at each pipe connection), effect textures, shadows, glows and shadows baked into the picture are left out. | Vanilla `base`: at most 1.52 (train stop, over its track), then 1.06 (steam engine) |
| `sprite-offset` | error | The visible sprite overlaps the selection box. | |
| `gui-crop` | note | The sprite rises above the box by more than `drawing_box_vertical_extension` + 1 tile, so the entity GUI and tooltip crop it. | Prototype docs. Vanilla sets the extension on only 41 entities. |
| `icon-missing` | error | A placeable entity has `icon` or `icons`. | Prototype docs |
| `icon-size` | error, warning | The file is `icon_size` tall and `icon_size` wide, plus half as much for each mipmap level (error). `icon_size` is what the GUI expects: 64 for most prototypes (warning). | Prototype docs, `IconData` |
| `icon-mipmaps` | note | No custom mipmap levels. | The game generates them. Vanilla icons carry 4 levels (120×64). |
| `inherited-graphics` | note | Another mod's graphics (`__core__` aside), probably kept from a copied prototype: check connector offsets and reflection size. | |
| `unused-file` | note | Images next to the referenced sprites that nothing references. | |

**Results.** Factorio 2.1.25 `base`, 548 entities in about 100 s: 0 errors, 0 warnings and 61
notes. The notes are 19 `shift-grid`, 16 `unused-frames`, 10 `icon-mipmaps` (dummy rail and
valve entities), `low-res` (loaders, market), `grid-mismatch` margins (lab, pump, heat
interface), `layer-speed` (car, tank, electric furnace), `gui-crop` (oil refinery, train stop,
cargo landing pad), the solar panel's soft overlay and the oil refinery's opaque patch. `space-age`, 487
entities in about 75 s: 0 errors, 0 warnings and 60 notes, among them `filenames` past the last
read file (demolisher corpses, big volcanic rocks). The repo's mods report no errors or warnings.
Their notes are missing custom icon mipmaps, base circuit connectors and water reflections kept
from a copied prototype, and unused files (the ore hauler's two glow PNGs, the turret's pedestal
icon). [`tests/test_lint.py`](../tests/test_lint.py) builds a synthetic mod with one broken
entity per rule, plus the vanilla layouts above, and runs offline.

---

## Score and iterate

Run `tools/score.py` from the repo root. The default audit is local.

```powershell
.venv\Scripts\python tools/score.py --image sprite.png --kind building --tiles 3x3 --shadow shadow.png
.venv\Scripts\python tools/score.py --mod mods/fa-demo-machine --entity fa-demo-machine
.venv\Scripts\python tools/score.py examples/chemical-works/chemical_works.yaml --mod mods/fa-chemical-works
.venv\Scripts\python tools/score.py --entity assembling-machine-2
.venv\Scripts\python tools/score.py --enable space-age --entity foundry
```

* **PNG** — Supply a single transparent frame at 64 px/tile. Leave out the shadow, glow and tint.
  Give `--shadow` a separate RGBA image on the same canvas. Without a shadow or `--tiles`, the
  corresponding checks show `n/a`. A PNG has no entity origin, so placement remains untested.
  The default kind is building. Use `--kind turret` or `--kind vehicle` as appropriate.
  Default peers come from [peers.json](peers.json), which contains measurements only.
  Use `--factorio PATH`, `--enable` or a peer outside that file to use a local game instead.
* **Game or mod** — Set `FACTORIO_EXE` or pass `--factorio PATH` if discovery fails.
  Repeat `--mod` for dependency folders or zip files. Use trusted mods, since the game runs their
  data-stage Lua. The tool runs `factorio --dump-data` in a throwaway profile and caches the dump
  and measurements under `.cache/gamedata/`. Vanilla peers always come from a separate profile
  without user mods. When scoring a vanilla entity the tool excludes it from its own reference.
* **Kit** — The spec identifies the packed entity. If you omit `--mod`, it looks in `mods/NAME`.
  Build first. Existing kit build reports supply loop and structural checks. With a spec and
  `--image`, the spec instead supplies kind, tiles and brief for the supplied frame.

Inspect `NAME-scored.png` first. The loader composites common sprite layouts at frame 0,
north or the first variation by default, applying sprite shifts and scales and separating shadow layers.
It omits runtime tint, light and glow. Special draw order, dynamic offsets, procedural parts,
static tints and working effects can differ from the game. For unusual layouts, supply a
composited PNG. Keep using the in-game check for motion, placement and runtime effects.

Open `scorecard.md` and `where.png` in `SPEC_DIR/score` for a spec or `score/NAME` otherwise.
Use `--out DIR` to save a separate run. `scorecard.json` includes measurements, reference version,
peers, bands, rule states, failed and untested checks, and per-peer calibration counts.
Start with the [seven style checks](STYLE_GUIDE.md#automated-checks), then review the metrics.
Red and green overlays separate straight interior edges from the silhouette. Magenta shows
hard steps, yellow highlights, orange warm accents and cyan cool colours. Purple locates
large fine-scale changes in lightness. Real edges can also light up there. The last panel
enlarges the 16 px/tile version so you can judge the large shapes.

| Metric | What it catches |
|---|---|
| mean brightness, p95, p99, % above 0.85 | too dark or too flat, missing edge highlights |
| chroma (CIELAB C*), warmth (R−B) | too grey or too colourful, wrong palette temperature |
| fine detail (mean Laplacian) | too plain, or noisy |
| shape contrast at 16 px/tile | muddy when zoomed out |
| mid detail (2–4 px) | too few parts, chips and bolts at the scale vanilla's detail lives |
| fine / coarse detail (1 px over 8 px) | pixel noise or sharpening instead of structure |
| colour grain (local spread of a*, b*) | surfaces that vary only in brightness, one hue each |
| hard 1 px edges | outlines and over-sharpening |
| % strong warm colour (C* ≥ 25, excluding cool hues) | missing brass, copper, orange rust or red paint |
| % cool colour (olive to blue) | one warm hue, no second colour family |
| % straight lines, % straight outline | a CAD look: boxes, seams and slabs aligned to the grid |
| palette distance (CIELAB) | colours vanilla doesn't use |

Mid detail to hard edges are the "pixel feel" metrics
([STYLE_GUIDE.md](STYLE_GUIDE.md#pixel-feel-measured)): they catch a render that matches vanilla's
light and palette but still looks different up close. The straight-line metrics measure form
([STYLE_GUIDE.md](STYLE_GUIDE.md#form-measured)).

### Reading the bands

Buildings and turrets share 26 reference entities. Vehicles use six, including four rail
vehicles. List the groups with `tools/gamedata.py --list building`, `--list turret` or
`--list vehicle`. Repeat `--peer NAME` to replace the comparison group with selected vanilla
entities. Small groups make the bands narrower. One peer gives 16 metrics, two add palette
distance, and at least three allow a leave-one-out comparison.

The standard band (`range-v1`) spans the peer minimum to maximum plus half the robust
spread on either side. The spread is the interquartile range divided by 1.349 across the
reference pool. A held-out entity contributes neither to the range nor to this spread.
The palette score averages the distance from each of the subject's eight Lab clusters to
its nearest peer cluster, weighted by subject pixel share. The upper limit is the largest
peer-to-other-peers distance plus half the robust spread of those distances. Closest peers
use the root mean square of the 16 metric differences scaled by the pool spread.

#### Why vehicle bands differ

Holding out a vehicle leaves just five observations to estimate the extremes of 17 metrics.
The car is one of only two road vehicles. Without it the old upper limit for hard edges
fell to 11.72%, below its 14.00%. The fluid wagon's p99 of 0.796 and its 0.41% share of
bright pixels describe the same dim highlights. Both were flagged, along with p95.
Meanwhile, the broad colour range of buildings allowed a heavily desaturated tank to pass.

Default vehicle audits use `vehicle-v1` with at least five training vehicles. Explicit
`--peer` lists, buildings and turrets keep `range-v1`. The JSON records `band_profile`.
Both use identical measurements, peer medians, rule checks and nearest-peer rankings.
When the subject is itself one of the six vehicles, its bands use the other five.
Its comparison summary uses the same six leave-one-out tests as the calibration report.
Dropping two vehicles at once left only four training examples and lost some previously
detected edits in stress testing, so smaller groups retain the original method.

* **Shape and detail.** At the same pixel scale, the larger pool helps estimate the spread of
  straight edges, outline and shape contrast. Take the log of positive values and transform
  the median ± two robust spreads back to the original units. Expand the vehicle range to
  include this interval, stopping at the standard bounds of the entire pool. For fine and
  mid detail, fine/coarse ratio and hard edges, expand only the upper end to preserve blur
  detection. This is an empirical tolerance, not a confidence interval.
* **Highlights.** For p95 and p99 measure the pooled spread of `log(max(1 − value, 1/255))`.
  Multiply the gap between white and the lowest vehicle percentile by the exponential of
  half that spread. Allow this dimmer lower bound up to the standard pooled limit.
  If p99 can fall below 0.85, allow zero pixels above 0.85. The upper brightness bounds
  and both mean brightness bounds stay fixed.
* **Colour.** Cap the standard margin for chroma, warmth, colour grain and both colour
  shares at two sample standard deviations of the training vehicles. For palette distance,
  use one robust spread above the worst peer distance because removing one of six palettes
  can remove the closest colour match.

The [calibration report](CALIBRATION.md) holds out each peer in turn. All 32 pass the seven
checks. The number of vehicles within every band rose from 1/6 to 5/6, while stationary
results stayed at 20/26. The cargo wagon still stands out for mean brightness, fine/coarse
detail and both straightness measurements. At 51% straight lines it exceeds the revised
34.6% upper bound by a wide margin. Review such differences visually before changing the art.

Detection means an edit caused at least one **new** failure on that same sprite. The vehicle
result rose from 70/72 to 72/72 on the original edits and from 35/48 to 37/48 on milder
edits. Neither suite lost a previously detected case. The sample informed the band design,
so these numbers cannot predict performance on unseen vehicles. See the
[skill](../.claude/skills/factorio-art/SKILL.md) for changes to try.

The first command regenerates the report and standalone reference. The second runs the
vehicle comparison alone. Both use the local game. With `--check`, the command fails if
clean vehicle counts and total false alarms do not both improve or if any previously
detected vehicle edit loses its last new flag. The third command runs offline tests.
Bump `METRICS_VERSION` in
`tools/score.py` when changing the measurement or compositing code.

```powershell
.venv\Scripts\python tools/calibrate.py --check --out docs/CALIBRATION.md --export docs/peers.json
.venv\Scripts\python tools/calibrate.py --vehicles-only --check
.venv\Scripts\python -m unittest discover -s tests
```

### Score a vehicle at a specific heading

```powershell
.venv\Scripts\python tools/score.py --entity car --heading NE --out .cache/car-ne
.venv\Scripts\python tools/score.py --image frame.png --kind vehicle --heading SW
```

Use one of N (default), NE, E, SE, S, SW, W or NW. For game entities and packed mods,
the loader selects the exact sheet slot for the body and shadow. For PNGs, specify the
heading already shown in the image. The scorer never rotates the pixels. Non-north
audits omit the north footprint checks and north leave-one-out summary. Use separate
output folders to keep multiple views. Compare like headings.

Default diagonal vehicle audits use `vehicle-direction-v2`. Long pixel runs along a
silhouette can disappear in projection. For each peer we average outline straightness
1/64 turn either side of the requested diagonal. The minimum peer average can lower the
north floor. The upper limit stays fixed. Half-turn sheets reuse the opposite pair.
The peer median in that row uses the same averages.

For interior straightness the scorer uses the same interpolation only when two adjacent
interior pixels differ in brightness by **more than 204/255**. It checks horizontal and
vertical neighbours after eroding the half-opacity mask twice. Brightness is the maximum
RGB channel. Reducing global contrast to 80% limits the change to 204 levels. Mild blur
also suppresses abrupt steps. On the 40 off-compass training views, 28 clean views and
none of their 80 mild blur or contrast edits cleared this threshold. A single sharp edge
can still survive a local edit elsewhere. Low-contrast clean art retains the north floor.
See `interior_calibration` in the JSON for the measured step and whether the adjustment
applied. Cardinal headings keep `vehicle-v1` and explicit peers keep `range-v1`.

The [outline adjustment](DIRECTION_VALIDATION.md) reduced clean flags from 109 to 99.
The [interior regression report](INTERIOR_VALIDATION.md) compares v2 against that baseline.
Interior misses fell from 19 to 9 on 20 diagonals. Across 34 held-out reference views,
total flags fell to 89 and full passes rose from 2 to 4. No previously detected edit was
lost across 66 frames and 1,320 edits. The regression tests rejected earlier candidates
that missed mild edits. These results measure regression coverage on known cases.
Sensitivity to silhouette redesigns remains untested.

The [direction reference](vehicle-directions.json) contains 40 unique off-compass frames
from the six vehicle sheets. The exporter reads only those slots. Regression checks reject
reused artwork by hash and exclude the tested design from both references in each holdout.
Use the first command to rebuild the reference from the matching base game. The second runs
the base regression without fitting. Add the three optional inputs below for full coverage.

```powershell
.venv\Scripts\python tools/calibrate_directions.py --out docs/vehicle-directions.json
.venv\Scripts\python tools/validate_vehicles.py --directional --check --out .cache/directions.md
```

Use `--outline-only` in place of `--directional` to compare the original outline adjustment
with the north baseline.

### Validate additional vehicle views

[Vehicle validation](VEHICLE_VALIDATION.md) compares `range-v1` and `vehicle-v1` on frames outside the calibration
set. **Use north-facing frames for comparable scores.** The improvement from 1/6 to 5/6 clean
north frames did not carry over to new headings. With each design held out, only 2/34 other
views passed all 17 metrics under either profile. Individual misses fell from 128 to 109.
With all six north frames in the reference, the new profile passed 5/34 views.

* **Direction matters.** The straight-line metric counts long horizontal and vertical runs.
  It read low on 19/20 diagonal views. Even removing both straightness checks for diagnosis
  would clear only three diagonal views. Brightness and detail also vary with heading.
* **Detection depends on the view.** Holding out the design, the new bands gained 14 edit
  detections and lost nine across the two suites. The east-facing car and tank lost the
  16-colour posterization flag. Both edited views had shape contrast around 0.166, below
  the old floor of about 0.167 but above the new floor of about 0.155.
* **Unseen designs remain uncertain.** Across eight hovercraft headings and eight space
  capsule launch phases, edit detections fell from 276/320 to 268/320. All eight changes were losses.
  For example, blurring the northwest hovercraft reduced straight lines from 18% to 12%.
  The old floor was 15.5% and the new floor 11.8%. The unedited image already failed
  several detail checks, so those could not trigger a new detection. A lost detection
  means no additional metric failed. The edited sprite can still have many flags.

These are repeated views of a few designs, and the edits are the same ones used in development.
Keep these frames separate from any future tuning set. Compare a vehicle with peers at the same
heading before treating a flagged metric as an art defect.

Use the following command to run the base-game portion. It requires the version recorded in
`docs/peers.json`. No Blender, Gemini or network access is needed.

```powershell
.venv\Scripts\python tools/validate_vehicles.py --out .cache/vehicle-validation.md
```

To include all the designs in the report, supply the two local graphics archives and packed
hauler. The script reads the legacy mods' main sheets at their specified scale without executing
their Lua. The hauler uses the game's data dump. The report contains numbers only.

```powershell
$mods = Join-Path $env:APPDATA 'Factorio\mods'
.venv\Scripts\python tools/validate_vehicles.py --out docs/VEHICLE_VALIDATION.md `
  --hovercraft "$mods\Hovercrafts_1.2.2.zip" `
  --capsule "$mods\space-exploration-graphics_0.6.15.zip" `
  --hauler mods/fa-ore-hauler
```

The default is three measurement workers. Use `--jobs 1` on a memory-constrained machine.
The script caches measurements under `.cache/vehicle-validation/`. It checks the six north
frames against the frozen reference and rejects repeated images. Direction indices refer
to the original sheets. Runtime motion and procedural parts are outside this test.
The two mod designs and the vanilla torso and pod are separate transfer tests. Their
unedited views have no ground-truth pass label for road and rail vehicles.

### Optional external reviews

* `--critique` sends **your sprite and brief** to a Gemini vision model and asks
  for a style score out of 10, the main differences and concrete fixes.
* `--blind-ingame examples/NAME/ingame` crops your entity and the vanilla peer from the same
  in-game screenshot and asks, sides shuffled, which one is from the base game. About 50 % means
  indistinguishable. This sends a screenshot that includes the vanilla sprite, so it is opt-in.

### Benchmark history

The calibrated audit on Factorio 2.1.25 gives the [chemical works](../examples/chemical-works/score/scorecard.md)
16/17 (highlights low), the [turret](../examples/autocannon-turret/score/scorecard.md)
17/17 and the [hauler](../examples/ore-hauler/score/scorecard.md) 16/17 (bright pixel share high).
All pass seven rules. These are the same packed assets measured with a larger reference group.

The chemical works replaced the first building benchmark, a 5×5 stamp mill, which ended at 15/17
(straight lines and outline high); its files are in the git history.

Earlier results for the 5×5 stamp mill. Until the pixel-feel pass the card had 9 metrics; that
pass made it 13, the colour pass 15 (strong and cool colour) and the form pass 17 (straight lines,
straight outline). Scores are on the card of their time; the version before the colour pass
scores 11 / 15, and the versions before the form pass score 14 / 17 (mill, turret) and 13 / 17
(hauler).

| Version | Metrics in band | In-game vs oil refinery (mean / p99) | Critique | Blind test |
|---|---|---|---|---|
| steel deck, blue roof | 4 / 9 (too dark, too cool) | −0.09 / −0.08 | | |
| concrete deck, cream roof | **9 / 9** | −0.02 / +0.01 | 6 / 10: too clean, boxy | 0 / 6 picked as vanilla |
| same, with the bare-steel library and highlight pass 0.4 | **9 / 9** | −0.02 / +0.07 | 4 / 10: too clean, blocky, tan roof | 0 / 5 |
| same, pixel-feel pass (weathering with hue, contrast masks, no 1 px sharpen) | **12 / 13** (colour grain) | −0.02 / +0.04 | | |
| same, scored with chroma instead of HSV saturation; rust tones 0.7 | **11 / 13** (chroma 8.16, just under 8.19; colour grain) | −0.02 / +0.04 | | |
| colour pass: bluer paint, oranger rust, brass gears and fan blades, copper riser | **14 / 15** (colour grain 3.65, band from 3.81) | −0.01 / +0.05 | | |
| form pass: chamfered, leaning hall, lying roof tank, pipe over the corner, rounded deck inside the footprint | **14 / 17** (colour grain; straight lines 41.7 and outline 64.5, from 52.9 and 80.8) | not shot | | |

The turret and the vehicle. Rows marked * were scored against one peer, drawn head only (the gun
turret, the car), so their bands were narrower; the rest use gun turret + laser turret and
car + tank.

| Entity, version | Metrics in band | In game vs peer (mean / p99) | Critique | Blind test |
|---|---|---|---|---|
| turret, green box head * | 3 / 9 | −0.06 / +0.00 | 7 / 10 | |
| turret, brass roof * | 4 / 9 | −0.04 / +0.00 | 6 / 10: blocky, too clean | 0 / 6 |
| turret, rust drum head, bare-steel guns, no hazard trim | **9 / 9** | −0.05 / −0.03 | 7 / 10: too clean, wants cables and feeds | 0 / 5 |
| hauler, blue paint * | 1 / 9 | −0.03 / −0.15 | | |
| hauler, warm grey paint, cream roof * | 5 / 9 | +0.02 / −0.12 | | |
| hauler, steel body, bare-steel roof, no hazard trim | **8 / 9** (detail: the ore load) | +0.00 / +0.00 | 5 / 10: roof reads as concrete, ore as loose cubes | 0 / 5 |
| turret, pixel-feel pass | **12 / 13** (colour grain) | −0.04 / −0.03 | | |
| hauler, pixel-feel pass, steel frame, rounded ore, `highlights: 1.2` | **10 / 13** (fine / coarse, colour grain, hard edges) | +0.00 / −0.03 | | |
| turret, chroma scoring, rust tones 0.7 | **12 / 13** (colour grain) | −0.04 / −0.03 | | |
| hauler, chroma scoring, rusty-iron frame again, rust tones 0.7 | **10 / 13** (fine / coarse, colour grain, hard edges) | +0.01 / −0.02 | | |
| turret, colour pass: steel head, brass rims, brass ammo belt, olive ammo drum, `pack: {edges: 0.3}` | **14 / 15** (colour grain 3.80, band from 4.02) | −0.04 / −0.03 | | |
| hauler, colour pass: brass rams and red tail lamps on the tailgate | **13 / 15** (fine / coarse: the ore load; colour grain 2.69, band from 2.84) | +0.01 / −0.02 | | |
| turret, form pass: legged pedestal with a toothed slewing ring, `pack: {edges: 0.15}` | **14 / 17** (straight lines now in band; fine / coarse 0.84, colour grain 4.00, outline 27.8) | not shot | | |
| hauler, form pass: rounded chassis, fenders, cab (narrowing to the roof) and bed; staggered tyre tread | **14 / 17** (colour grain now in band; fine / coarse; straight lines 37.4 and outline 56.4, from 53.1 and 64.9) | not shot | | |

On the 13-metric card the versions before the pixel-feel pass score 10 / 13 (turret) and 9 / 13
(hauler).

What moved the numbers, in order of effect:

1. **Light bare steel** (`bare_steel`) for barrels, roofs and bumpers. Vanilla's brightest pixels
   on small entities are worn, unpainted metal facing the sun. Wider bevels only added edge lines.
2. **The packer's highlight pass** (`--highlights`), standing in for the paint-over's Screen
   strokes: every vanilla turret and vehicle reaches p99 = 1.0, and renders alone stop near 0.9.
3. **No hazard stripes on small entities.** One striped band on the turret pedestal was the
   largest source of saturation and fine detail.
4. **Round forms** (banded, domed `cylinder`) instead of a box head.

The pixel-feel pass (2026-12-16) moved the remaining "looks different up close" metrics:

| | stamp mill before → after | turret | hauler |
|---|---|---|---|
| fine / coarse detail | 1.14 → 0.84 | 1.03 → 0.74 | 1.49 → 0.99 |
| mid detail (2–4 px) | 0.056 → 0.066 | 0.060 → 0.079 | 0.080 → 0.079 |
| colour grain | 3.10 → 3.11 | 2.44 → 2.50 | 2.17 → 1.94 |
| hard 1 px edges | 12.7 → 10.3 % | 12.5 → 12.3 % | 22.2 → 15.6 % |

5. **No 1 px sharpening; contrast at the scale of parts.** With no post at all, the raw render
   already has vanilla's fine/coarse ratio but too little mid detail. The old 1 px unsharp mask
   added energy only at 1 px: outlines and noise. The contrast masks (`--cavity`, `--edges`) use a
   band-pass (1 px blur minus 3 px blur) as their mask, so they deepen gaps and lift rims at
   2–4 px without touching single pixels. A plain high-pass mask still sharpened at 1 px.
6. **Rounded ore lumps** instead of boxes: every box edge drew a 1 px highlight line.
7. **Weathering with hue** (chips to rust-brown and bare metal, rust tones, stains, dust, coloured
   grain). It brings surfaces close to vanilla's baseline colour grain (median 2.7 against the gun
   turret's 3.3), but the averages barely move: half of vanilla's colour grain comes from small
   parts in contrasting materials (brass ammo, a rusty gear ring, rust against grey steel). That is
   composition work for the parts library. The hauler lost some by trading its rusty-iron bed for
   steel, to fix a saturation reading that turned out to be wrong (item 9).
8. **Lanczos downsampling stays.** A bilinear (triangle) downsample softened the hauler toward the
   car but made the turret softer than the gun turret.

The chroma pass (2026-12-16) looked for changes that help every entity, not one benchmark:

9. **Chroma replaces HSV saturation** in `score.py`, the in-game report and the packer's style
   check. HSV saturation counts near-black pixels as colourful, and half of ours came from pixels
   darker than 0.15. Measured as perceptual chroma, all three benchmarks sit at or below vanilla,
   which agrees with colour grain; HSV had called the hauler too saturated, and the steel frame
   chosen to fix that made it greyer than the car and tank. The stamp mill now shows one more miss
   (chroma 8.16 against a band from 8.19): the sprite did not change, the measurement did. In game,
   the stamp mill is 3.3 chroma below the oil refinery and the turret 5.1 below the gun turret;
   the hauler matches the car.
10. **The hauler's rusty-iron frame is back**: chroma 3.55 → 4.07 (car 4.1, tank 4.7), colour
    grain 1.94 → 2.25.
11. **Rust tones 0.35 → 0.7** (more brown-to-orange variation in rust): colour grain +0.1 on all
    three, nothing else moved.

Tried on all three benchmarks and dropped, because none helped all of them:

| Change | Result |
|---|---|
| more sky light (0.8) or a fill light from the camera | brighter p95/p99 and more hard edges on all three |
| keep the contrast passes from crushing blacks to 0 | brought the stamp mill's pure-black share into vanilla's range but pushed the turret and hauler below theirs (vanilla turrets and cars have more pure black than buildings) |
| a per-object tint or per-object rust amount | colour grain unchanged |
| brass or rusty bolts and rivets (a separate role) | they cover 0.4 % of the stamp mill's pixels: no change |
| less dust and fewer stains | chroma +0.1, colour grain unchanged |
| no denoiser (512 samples), or another downsample filter | no change: the render keeps what the scene has |

So the render, denoise, downsample and post steps keep the scene's colour. The remaining gap is
in the scene itself: vanilla pairs a warm majority with a second hue family and strong accents
([STYLE_GUIDE.md](STYLE_GUIDE.md#colour-composition-measured)), and our sprites were almost one
warm hue (the turret had no strongly coloured pixels; the gun turret has 7–8 %).

The colour pass (2026-12-16) composed for that, measured by two new metrics (% strong colour,
% cool colour):

| | stamp mill before → after | turret | hauler |
|---|---|---|---|
| chroma | 8.16 → 9.33 | 6.49 → 7.46 | 4.07 → 4.56 |
| colour grain | 3.18 → 3.65 | 2.60 → 3.80 | 2.25 → 2.69 |
| % strong colour | 5.1 → 6.9 | 0.0 → 6.3 | 0.2 → 1.8 |
| % cool colour | 0.8 → 3.0 | 0.0 → 3.3 | 0.1 → 0.3 |
| in game, chroma vs peer | −3.3 → −2.2 | −5.1 → −4.3 | +0.0 → +0.7 |

12. **Polished brass and copper keep their colour.** The edge highlight blended every convex edge
    toward one neutral metal colour. Small parts are nearly all edge, so brass cartridges and
    fittings rendered grey. The highlight now takes the bare metal's colour as far as the
    material is metallic; painted edges still wear to grey steel.
13. **Library paints that render like vanilla's.** Blue paint went nearly grey on lit faces (dust,
    warm light): it is now `#2e5a82` and renders close to assembling machine 2's blue (L* 31,
    C* 14 against 35 and 16). Rusty iron is a little lighter and oranger, so its rust patches
    reach vanilla's orange. Across the three benchmarks these two changes raised colour grain by
    0.4–0.8 before any spec change.
14. **Accents where the camera looks.** The gun turret's strong colour is its brass ammo belt (new
    part `ammo_belt`), the car's its springs. Brass hoses hidden behind the hauler's bed added
    nothing; brass rams and red lamps on the tailgate did. A green cupola inside rims didn't
    register; an olive ammo drum did.
15. **Concentrated colour.** A rusty head plus brass trim pushed the turret's chroma over the gun
    turret's; a plain dark-steel head under brass rims put it in band, with the colour in the
    accents as on vanilla.

Colour grain is still a little short on all three. More chipping, rust tones 1.0 and 16 roof
greebles each moved the stamp mill by 0.05 or less. Vanilla's is spread over more mixed-material
parts than ours.

The form pass (2026-12-16) measured what reads as a "CAD look": the share of edges on long
horizontal or vertical runs, and of the outline on straight runs
([STYLE_GUIDE.md](STYLE_GUIDE.md#form-measured)). Clay and painted renders of the stamp mill gave
the same 45 %, and removing any one part (press, belt, panels, railing, tank, chimney) moved it by
a point at most: the whole vocabulary was boxes aligned to the grid. What changed:

16. **Rounded and chamfered bodies.** `housing`, `box`, `plinth` and `hopper` take `corner`;
    housings round their corners by default (`corner_style: chamfer` for assembling-machine
    corners), and `batter` leans walls in. Parts mounted on a leaning wall follow it.
17. **Pipes bend** (default radius 2.5 × the pipe's), with collars at the bends. Vents are rounded;
    greebles turn to random angles and include small drums; tanks can lie on saddles.
18. **Turrets stand on legs** under a toothed slewing ring. Fine teeth read as pixel noise, so the
    ring has 12–20 chunky ones. The legged base has less plain area than the old slab, which
    raises the turret's density metrics (fine / coarse, hard edges) for the same detail.
19. **Tyres with staggered tread.** Full-width tread blocks drew a stack of horizontal lines;
    this alone took the hauler's straight-line share from 50 to 41 %.

The stamp mill ended at 42 % against at most 27 % for vanilla buildings: its press gantry,
belt and roof plane kept long lines. The chemical works that replaced it is at 28 %. Closing the gap is composition: denser, overlapping
machinery at more angles, as in vanilla's assembling machines and refinery.

Light has matched vanilla for all three since the bare-steel pass. Before the
pixel-feel pass, Gemini picked the base-game sprite every time, and its critiques agreed on what
was left: surfaces too clean (no oil, soot, grime streaks), no loose cables, hoses or feeds, loads
that read as loose cubes rather than a pile, and big flat light roofs that read as concrete. The
pixel-feel pass answers the grime and the cubes, and the colour pass adds feeds (`ammo_belt`)
and mixed-material accents; loose cables and denser parts are still to do. Critique scores also move by ±2 between runs of the same sprite, so
compare trends, not single scores.


---

## Troubleshooting

| Symptom | Fix |
|---|---|
| "sprite touches the render border" | Increase `canvas` (tiles). Shadows of tall buildings fall far east. |
| Building sits too high or low in its selection box | Model footprint must be centred on the origin with front = −Y, and `tiles[1]` must be the N-S size. Use `target_offset` for deliberate cheats. |
| Visible seam or jump at the loop point | You rendered frame N+1 (= frame 1). Render 1..N. |
| Shimmering in game | Raise `samples`, keep `denoise`, and keep `use_animated_seed` off (the rig does). Block compression amplifies frame-to-frame noise. |
| Mask looks wrong when tinted | Desaturate the paint under the mask, and keep tint alpha at 0.5. |
| Lamps visible in the base sprite | Their emission strength is driven by nodes. Use a plain value so the rig can switch it off. |
| Style check says too bright or too colourful | Lower `exposure`, darken the paints, add grime. Vanilla building means are 0.26–0.38 value and 5–14 chroma. |
| In-game check: "Factorio exited before the screenshots were taken" | Close any Factorio that's already running. Steam may refuse a second copy. |
| In-game report shows `no_power`, `no_recipe` or `no_ingredients` | Pass a `--recipe` your machine can make, or a `--setup` Lua function that prepares it. |
| In-game shadow darkness lighter than vanilla's 0.50 | The shadow sprite has partial alpha. Keep it solid black and let `draw_as_shadow` set the opacity. |
| `kit.py`: every part ends up on the ground | Use `kit.py` to load YAML specs: plain YAML 1.1 reads the key `on:` as `true`. The kit's loader treats only `true`/`false` as booleans. |
| `kit.py`: "floats" or "sticks out of the footprint" | Read the part boxes in `build/NAME.report.json` and adjust `at`, `z` or the size. A part must touch the ground or another part. |
| `kit.py`: a gear or fan "will strobe" | It moves half its tooth or blade spacing per frame or more. Lower `turns` or raise `loop`. |
| Mod fails to load: "Incompatible Factorio version" | `kit.py mod` reads the version from your game; pass `factorio_version:` in the spec to override. |
| `lint.py`: "the data stage did not finish" | The mod fails to load; the message ends with the game's log. Load its dependencies with `--extra-mod PATH` or `--enable space-age`. |
| `lint.py` checks no entities | The mod adds no entity and none uses its files. Name them with `--entity NAME`. |
| `lint.py`: `outside-image` or `grid-mismatch` on a sheet that works in game | Check `line_length` (0 means all frames in one row, or one direction per row for rotated animations) and, with `filenames`, `lines_per_file` and `slice`. If the game loads it as intended, the lint misreads that layout: report the definition. |
| `paintover.py`: HTTP 429 | The Gemini key has no image quota (free tier). Enable billing, or pass another `--model`. |
