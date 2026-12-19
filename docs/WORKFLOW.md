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
 spec.yaml ──► kit.py build ──► kit.py look ──► kit.py all ──► kit.py verify (lint, score, ingame_shot)
               model + checks    quick PNG       render, pack,   beside vanilla     scorecard
                                                 write mod                          (+ critique)
```

To start a building, let `kit.py new` write a spec around the vanilla machine it copies: the
footprint, the crafting fields and, for each of the machine's pipe connections, a `port` with a
vessel standing over it, in all four facings. It passes the build checks from the first run, so
the work starts at the form. The body in the middle is rounded, its walls lean and the house on it
is turned off the grid. On the grey model that took the chemical plant, assembling machine and
oil refinery starters from 33-45 % straight lines to 25-32 (vanilla's median is 25); a 2 x 2
has too little room and stays at 36. `kit.py parts` lists every part type with its defaults,
one line a type (`kit.py parts TYPE` for one in full).

`--copy` also takes a `mining-drill`, `storage-tank`, `lab`, `beacon`, `solar-panel`,
`accumulator` or `container`, and the mod writes that type's own picture fields (its
`graphics_set`, `pictures`, `on_animation`...) and the peer's stats the starter lists under
`prototype` (`mining_speed`, `researching_speed`, `module_slots`...). A drill gets four facings
even without pipes, as the place it drops its output turns with it. Storage tanks, solar panels
and containers show one still picture, the render's first frame, so their starter has no fan,
and the tank ships without vanilla's fluid window. Any other type stops with the list of these.

`--copy ammo-turret/gun-turret` or `electric-turret/laser-turret` starts a turret instead, shaped
as the autocannon turret example: a legged `pedestal` with `base: true` inside the footprint (it
never turns) and on it a round head with a domed top, a cupola, a mantlet with the guns pointing
north (one thick emitter for the laser turret), a drum on its side, a tint panel and a louvre.
`--copy car/car` or `car/tank` starts a vehicle, shaped as the ore hauler without its ore bed:
four wheels astride the sides of the peer's collision box (1.4 x 2 tiles for the car, 1.8 x 2.6
for the tank), a chassis with rounded corners, fenders, a cab at the front that narrows to its
roof, and a lying drum behind it. Both render in 64 directions. The mod keeps every stat of the
copied turret or car, its collision box included, so their `prototype` block is only `copy`;
it draws no turret on a tank. Flamethrower and artillery turrets, spidertrons, locomotives and
wagons have picture fields the mod writer does not set.

`kit.py look` prints a `form` line for each facing: % straight lines, % straight outline and the
share of bare ground, against vanilla's range, with the fix for a number out of range. They are
measured on the look finished as the packer finishes the sprite, so they read as `score.py`'s:
the painted look and the outline come within about 2 points of the final score. A grey
`--blockout` model reads about 5 points higher on straight lines (no texture edges), and its
range is moved up by that much. A boxy design shows up here, a minute in, not after the full
render and score. The numbers are also in `build/NAME-form.json`.

A turret or vehicle gets its `form` line facing north, as `score.py` scores it (a turret's head
over its pedestal), against its kind's peers: turrets share the buildings' range, vehicles have
the car's, tank's, locomotive's and wagons' (12-54 % straight lines). A second line gives the
spread over the look's 8 directions; `form.json` keeps each. On the grey model the straight
lines read higher by a measured +1.3 for turrets and +12.6 for vehicles (the median of grey
minus final score over three turrets and four vehicles: a small vehicle is mostly box edges until
it is painted), and the range moves up by that. The straight outline reads 4-8 points under the
final score, and a grey vehicle's up to 16 under: read it as a floor. The starters' final scores
(straight lines / outline) are 23 / 24 for the gun turret, 25 / 14 for the laser turret, 31 / 44
for the car and 34 / 54 for the tank, against vanilla medians of 20 / 28 and 27 / 44.

A request that comes with a concept image starts with `kit.py ref`. It cuts the subject out with
a local segmentation model (about a second, shadows left out) and writes one card in place of
the full-size image: the subject, its main colours with the nearest library material, a
suggested `palette:` (in hex where no library paint renders close, brightened so it renders at
the concept's colour), four detail crops at the source's resolution and the height the concept's
proportions give on a few footprints. It also prints the `reference:` line for the spec. With
it there, every `look` prints how the render compares: silhouette overlap, how much taller or
lower the concept is at the same width and, with materials, the colour distance and any colour
the render lacks or adds, beside `build/NAME-vs-reference.png`. `verify` repeats it on the final
sprite. The model (isnet-general-use, ONNX) is not downloaded for you: install
`requirements-concept.txt` and put the file in `.cache/models/` (the URL is in
`tools/concept.py`). Without it the cut uses the image's transparency, then a plain background.

```powershell
.venv\Scripts\python tools/kit.py ref concept.png --out examples/my-works
```

```powershell
.venv\Scripts\python tools/kit.py new examples/my-works/my_works.yaml --copy assembling-machine/chemical-plant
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
| `sky` | uniform | `gradient` or `{ratio, warm}`: reflections see a sky brighter overhead ([SPEC](SPEC.md#sky)) |
| `view_transform`, `look`, `exposure` | `Standard`, `Medium High Contrast`, `-0.2` | colour management. Calibrated with the edge highlights on the demo machine. `tools/kit.py` starts buildings at exposure `0.12` ([STYLE_GUIDE §3](STYLE_GUIDE.md#3-lighting-measured)). |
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

Main layers also write their **form passes** beside each frame, in
`<layer>__passes/<direction>/<frame>_{normal,ao,height,id}.png`: world normals, ambient occlusion
within 0.2 m (`pass_ao_distance`), height above the ground (16-bit, `pass_height_m`) and an object
number (16-bit). They cost about a tenth more render time and leave the image as it was. The
packer takes its contrast masks from them (section 5). `"passes": false` in the config skips
them, as creatures do; a scene with its own compositor keeps it and gets no passes.

---

## 4. (Optional) paint-over, as Wube does

FFF-146: nearly every vanilla sprite gets hand-painted **contrast and edge-clarity** passes. The
render is duplicated with *Multiply* and *Screen*, then painted through black masks.

* For static layers, open `renders/<entity>/base/0/0000.png` in Krita or Photoshop and paint. Keep
  the canvas size, and keep the file at 2× if you supersampled. Then run the packer.
* For animated layers, do the same with a batch action or AE-style comp per frame. Or rely on the
  packer's automatic stand-in for those masks: `--cavity` and `--edges` (Multiply where the
  form is darker than its surroundings, Screen where it is lighter, at 1 to `--contrast-radius` px),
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
* takes those masks from the form passes when the render has them (`--masks auto`, the
  default). It shades the model in clay from the passes: sun and sky on the normals, darker in
  the AO pass's crevices and just behind a part that stands in front (from the height and object
  passes), with no paint, rust or grain. The clay image's band-pass between 1 and
  `--contrast-radius` px is the mask, so a crevice darkens whatever its colour and a dark rust
  patch on a flat plate doesn't. Without passes (hand-made scenes with their own compositor,
  renders from before 2026-12-19) the masks follow the image's brightness, as `--masks image`
  forces; `--masks passes` stops with an error instead. `kit.py` picks its pack defaults to
  match ([SPEC.md](SPEC.md#kinds-and-what-gets-rendered));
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
| `pair-FACING.png` | Each facing of your entity beside the first vanilla building, day over night, at 1:1 and under 1500 px wide, so it reads at full detail. With several facings, `facings.png` holds them all by day. |
| `measures.json` | The report's numbers, for other tools (`kit.py verify` reads it). |
| `measured.png` | Only with `--masks`: what the report counted as building (bright) and as shadow (magenta). |

**Reading the report.** Building and shadow pixels are found by comparing with a bare-ground shot
taken after the entities are removed, so the ground texture doesn't skew the numbers.
* **Shadow darkness should equal vanilla's (0.50).** The engine sets it. A lighter value means your
  shadow sprite has partial alpha.
* **Shadow reach grows with height.** It's measured east of the footprint, in tiles.
* **Contact AO counts as shadow.** The soft ring around a base is darker than bare ground, which
  is why entities stand 4 tiles apart.
* **A stopped animation** shows in `anim.gif` as one long last frame. The harness refills fluids
  and empties outputs every 15 ticks, so look at the entity's status in `layout.json`.
* **Fine detail and the p99 highlights** are where a plain render usually falls behind. With
  the material library's edge highlights, the demo scores 0.95× vanilla's detail and +0.03
  highlights. Before them it scored 0.72× and −0.08.

**It never touches your own game.**
* **Separate profile:** Factorio runs with a throwaway profile (its own config, mods folder and
  saves) in your temp folder. It's deleted afterwards.
* **Base game only:** built-in expansions stay off unless your mod requires them (or you pass
  `--enable space-age`).
* **Steam installs:** the script sets `SteamAppId` (as Steam does for the games it launches), so
  the game starts directly instead of asking Steam to restart it, a handoff that can fail without
  a log. If Steam relaunches it anyway, the script follows the new process. It only ever closes
  game processes that use the throwaway profile.
* **Load errors:** if your mod fails to load, it prints Factorio's error and closes the game.
* **Screen check first:** on Windows it stops before launching when the session is disconnected,
  the screen is locked or has no display, or Factorio is already running, and says which
  (`--no-preflight` launches anyway). A disconnected session usually means another account holds
  the console: switch back to this account, or reconnect, before a run. Keeping the display awake
  does not help.

**All checks in one command.** For a kit entity, `kit.py verify` runs `lint.py`, `score.py` and
this check beside the prototype the mod copies, with each tool's output in a log. It writes
`verify/verify.md` next to the spec: what to fix, the in-game numbers beside the peer's, the
metrics outside their band with the matching kit change, lint issues and the build warnings.

```powershell
.venv\Scripts\python tools/kit.py verify examples/chemical-works/chemical_works.yaml --mod mods/fa-chemical-works
```

`--peer` picks another vanilla building, `--setup` and `--recipe` pass through (a `setup.lua`
next to the spec is used by default), and `--no-game` runs only lint and score.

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

**Checking fluid connections.** Run with `--all-directions` and a `--setup` file that places real
pipes on every connection of your building and of a vanilla peer
([`setup-pipes.lua`](../examples/chemical-works/setup-pipes.lua) does it for the north facing).
Use a recipe that uses every connection on both: an unused fluid box leaves the game's pipe as a
dead end, whose cap reads as a gap (vanilla's do the same), while fluid in the pipe window proves
the joint. Chemistry recipes never use all three oil refinery outputs, so test those with a
scratch copy of the mod that adds `oil-processing` to its crafting categories; keep the real mod
as it is.

---

## Lint the sprite definitions

Moved to [LINT.md](LINT.md).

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

The [outline adjustment](archive/DIRECTION_VALIDATION.md) reduced clean flags from 109 to 99.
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

[Vehicle validation](archive/VEHICLE_VALIDATION.md) compares `range-v1` and `vehicle-v1` on frames outside the calibration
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
.venv\Scripts\python tools/validate_vehicles.py --out docs/archive/VEHICLE_VALIDATION.md `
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

Moved to [BENCHMARKS.md](BENCHMARKS.md).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| "sprite touches the render border" | Increase `canvas` (tiles). Shadows of tall buildings fall far east. |
| Empty folders with garbled names in the repo root, each holding `.thumbnails/large` and `.thumbnails/fail/blender` | Left by older builds: saving a `.blend` with a preview also writes Blender's thumbnail cache, and on Windows Blender sometimes puts that cache under a garbled name in the working directory. The Blender scripts now save through `factorio_rig.save_blend`, without a preview. Delete the folders: they are empty. |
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
| `kit.py`: a style warning (ports, bare footprint, square boxes) | It is a look already rejected in review, caught before a render. [Validation](SPEC.md#validation-build-report) lists them. Fix it, or leave it standing when the design calls for it. |
| `kit.py`: a gear or fan "will strobe" | It moves half its tooth or blade spacing per frame or more. Lower `turns` or raise `loop`. |
| Mod fails to load: "Incompatible Factorio version" | `kit.py mod` reads the version from your game; pass `factorio_version:` in the spec to override. |
| `lint.py`: "the data stage did not finish" | The mod fails to load; the message ends with the game's log. Load its dependencies with `--extra-mod PATH` or `--enable space-age`. |
| `lint.py` checks no entities | The mod adds no entity and none uses its files. Name them with `--entity NAME`. |
| `lint.py`: `outside-image` or `grid-mismatch` on a sheet that works in game | Check `line_length` (0 means all frames in one row, or one direction per row for rotated animations) and, with `filenames`, `lines_per_file` and `slice`. If the game loads it as intended, the lint misreads that layout: report the definition. |
| `paintover.py`: HTTP 429 | The Gemini key has no image quota (free tier). Enable billing, or pass another `--model`. |
