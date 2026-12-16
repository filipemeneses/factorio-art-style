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
.venv\Scripts\python tools/kit.py look examples/stamp-mill/stamp_mill.yaml --blockout
```

```powershell
.venv\Scripts\python tools/kit.py all examples/stamp-mill/stamp_mill.yaml --mod mods/fa-stamp-mill
```

The spec format is in [SPEC.md](SPEC.md); the agent workflow is in
[.claude/skills/factorio-art/SKILL.md](../.claude/skills/factorio-art/SKILL.md). The sections
below are the manual path, and they explain what the kit does underneath.

---

## 0. Install

* Blender 4.2+ (tested on **5.2**). Cycles is used; an NVIDIA GPU (OptiX) makes a 32-frame building render in under a minute.
* Python 3.10+ with Pillow and NumPy for the packer:
  ```powershell
  python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
  ```
* Optional UI: in Blender, go to *Edit › Preferences › Add-ons › Install from disk…* and pick
  `blender/factorio_rig.py`. A **Factorio** tab appears in the 3D view sidebar (N): *Build / Update Rig*,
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
.venv\Scripts\python tools/paintover.py examples/stamp-mill/build/renders
```

```powershell
.venv\Scripts\python tools/spritesheet.py examples/stamp-mill/build/renders-painted --out mods/fa-stamp-mill/graphics/entity/fa-stamp-mill --mod-path "__fa-stamp-mill__/graphics/entity/fa-stamp-mill"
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

To quickly check that the data stage loads (no window opens):

```powershell
& "C:\Program Files (x86)\Steam\steamapps\common\Factorio\bin\x64\factorio.exe" --dump-data --mod-directory <folder with your mod + mod-list.json>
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

## Score and iterate

`tools/score.py` turns "does it look like Factorio?" into numbers. It composites the packed sprites
the game will draw and measures them against vanilla peers read from your install:

```powershell
.venv\Scripts\python tools/score.py examples/stamp-mill/stamp_mill.yaml --mod mods/fa-stamp-mill --critique
```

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
| % strong colour (C* ≥ 25) | no accents: brass, copper, orange rust, red paint |
| % cool colour (olive to blue) | one warm hue, no second colour family |
| % straight lines, % straight outline | a CAD look: boxes, seams and slabs aligned to the grid |
| palette distance (CIELAB) | colours vanilla doesn't use |

Mid detail to hard edges are the "pixel feel" metrics
([STYLE_GUIDE.md](STYLE_GUIDE.md#pixel-feel-measured)): they catch a render that matches vanilla's
light and palette but still looks different up close. The straight-line metrics measure form
([STYLE_GUIDE.md](STYLE_GUIDE.md#form-measured)).

Each metric passes when it is inside the peers' range plus a tolerance. Default peers:
assembling machine 2, chemical plant, centrifuge, oil refinery and steam engine for buildings;
gun turret and laser turret (base plus head) for turrets; car and tank for vehicles. The scorecard
(`examples/NAME/score/scorecard.md`) also lists the kit's structure checks. The levers for each
metric are in the skill
([SKILL.md](../.claude/skills/factorio-art/SKILL.md#levers-metric-off--what-to-change-in-the-spec)).

* `--critique` sends **only your sprite** to a Gemini vision model (free tier is enough) and asks
  for a style score out of 10, the main differences and concrete fixes.
* `--blind-ingame examples/NAME/ingame` crops your entity and the vanilla peer from the same
  in-game screenshot and asks, sides shuffled, which one is from the base game. About 50 % means
  indistinguishable. This sends a screenshot that includes the vanilla sprite, so it is opt-in.

Benchmark history for the 5×5 stamp mill. Until the pixel-feel pass the card had 9 metrics; that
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

The stamp mill is still at 42 % against at most 27 % for vanilla buildings: its press gantry,
belt and roof plane keep long lines. Closing the gap is composition: denser, overlapping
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
| `paintover.py`: HTTP 429 | The Gemini key has no image quota (free tier). Enable billing, or pass another `--model`. |
