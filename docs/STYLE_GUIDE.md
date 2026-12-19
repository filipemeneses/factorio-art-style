# Factorio Art Style Guide (for animated buildings & props)

This guide is the "art bible" behind the toolkit in this repo. Every number in it was either
**measured from the vanilla sprites of Factorio 2.1 (base + Space Age)** or taken from Wube's
own **Friday Facts** posts. Sources are listed at the end, and the measurement scripts' method is
described inline so you can re-check anything against a newer game version.

---

## 1. How Wube actually makes the sprites

Their pipeline (FFF-146, FFF-218), in order. [FFF_NOTES.md](FFF_NOTES.md) collects every Friday Facts
post on the art, with notes on how Wube brainstorms and redesigns entities.

1. **Concept & requirements.** A designer prototypes the entity with placeholder art. The art team
   then fixes the visual requirements: colours, animations, layers, and mood. A sketch comes next.
2. **Model in Blender.** Each entity is modelled once and rendered as **several layers**. The
   engine reassembles them (body, shadow, lights, masks…).
3. **Separate MODEL and RENDER scenes.** The render scene pulls the model scenes' *render layers*
   through compositor nodes. Every pass is written from one place. Python scripts (`bpy`) generate
   the render layers and compositor nodes so names and setup stay consistent.
4. **Hand touch-up in Photoshop.** Nearly every sprite gets hand-painted **contrast and
   edge-clarity masks**. The render is duplicated with *Multiply* and *Screen* blend modes and
   painted through black masks. This is why vanilla edges "pop" more than a raw render.
5. **After Effects for batch work.** Used for additive layers (fire), mattes, and parts rendered
   separately. It also handles time-sliced animations.
6. **`spritesheeter.py`.** An in-house script packs frames into sheets and writes a **Lua snippet
   per sheet** plus a **GIF preview**. Those snippets are the `.lua` files that sit next to the PNGs
   in `data/*/graphics/entity/`, loaded with `util.sprite_load()`. This repo's packer writes the
   exact same format.

The toolkit mirrors this: **Blender rig (render passes) → optional paint-over → `spritesheet.py`
(sheets + Lua + previews) → mod.**

---

## 2. Projection & scale (measured)

| Property | Value | How it was measured |
|---|---|---|
| Projection | **Orthographic** | Parallel edges stay parallel in every sprite. |
| Camera tilt | **45° down from horizontal**, looking north | Rocket-silo hole (a ground circle) fits an ellipse with axis ratio **0.712–0.719** ≈ sin 45° = 0.707. |
| Pixel aspect | **Square** (no vertical stretch) | Horizontal vs vertical pipes have almost equal thickness (53 vs 46 px incl. flanges). |
| Resolution | **64 px per tile** (HR), declared with `scale = 0.5` | All 2.x sprites. `util.by_pixel(x, y)` = `{x/32, y/32}`, so shift values are *half* the HR pixel offset. |
| On-screen size | 1 m along X → **64 px** · 1 m along Y (depth) → **45.25 px** · 1 m of height → **45.25 px** | Follows from 45° orthographic. |

### Where a building sits inside its tile square
The selection box of an N×N entity is an N·64 px square on screen. Vanilla buildings are
**modelled on a real N×N m footprint**. They are placed so that **the front (south) edge of the
footprint lands on the bottom edge of the tile square**. Height then grows upward from there.

Measured sprite bottoms relative to the bottom of the tile square (positive = below):

| Entity | size | bottom offset |
|---|---|---|
| assembling-machine-1/2/3 base | 3×3 | +4 / +3 / +5 px |
| crusher | 2×3 | +7 px |
| electromagnetic-plant | 4×4 | +10 px |
| foundry | 5×5 | +13 px |
| heating-tower | 3×3 | +19 px |
| biochamber | 3×3 | +23 px |
| cryogenic-plant | 5×5 | +31 px |

The extra few pixels below are the soft **contact shadow / AO fringe** and feet or pipes that poke out.

Consequences you should design around:

* The ground footprint only fills **70.7 %** of the square's height. A plain box of height
  **h ≈ 0.41·N m** fills the square exactly. Anything taller overhangs **upward** past the
  selection box, which is fine: chimneys, cranes and towers all do it.
* In the rig, the camera is aimed at the ground point **(0, 0.2071·D, 0)**, where D is the
  N-S size in tiles. That makes the render centre equal the entity position, so the packer's
  `shift` comes out right with no manual nudging.
* Vehicles, turrets and units are centred on their position instead. Use `anchor = "center"`.

### Ground circles are ellipses
A round tank of diameter d shows as an ellipse d·64 px wide and d·45 px tall. Do **not**
stretch models to make circles look round. Vanilla doesn't.

---

## 3. Lighting (measured)

| Property | Value | How it was measured |
|---|---|---|
| Sun direction | From the **west**. Shadows fall **east (screen-right)**, 2–5° towards north. | Big electric pole shadow tip is level with its base. Lightning collector: 336 px east, 10 px up. |
| Sun elevation | **≈ 50°** (49–57° measured) | Pole height 5.5 m vs shadow length 4.8 m → 49°. An independent modder setup uses 50.7°. |
| Shadow softness | Mostly hard. 3–9 % of shadow pixels are semi-transparent. | Alpha histograms of `*-shadow.png`. |
| Ambient | Strong and neutral. East faces are dark but never black. | Main-sprite value percentile p05 ≈ 0.02–0.05, p95 ≈ 0.68–0.82. |

Practical reading: **tops and west faces are lit, south faces get grazing light, east faces are
in shade.** Contact AO is heavy. Every crevice is near-black, which is a big part of the "gritty"
look.

Rig defaults: Sun rotation `(0°, -40°, 3°)` gives 50° elevation, light towards east and slightly
north. Colour management is Standard with "Medium High Contrast" and a slight negative exposure
(kit buildings start at +0.12, below).
Filmic and AgX render too flat and washed out compared with vanilla.

**Calibrated values.** These were tuned on the demo machine, together with the edge highlights
(§5), until its main sprite matched vanilla buildings' main sprites:

| Opaque pixels of the main sprite | Value mean | p95 | p99 | Pixels above 0.85 |
|---|---|---|---|---|
| Vanilla (assembling machines 1/2, chemical plant, electric furnace, centrifuge) | 0.29–0.32 | 0.69–0.80 | 0.89–0.93 | 1.2–3.9 % |
| Demo machine | 0.29 | 0.79 | 0.91 | 2.0 % |

In-game beside assembling machine 2 (`tools/ingame_shot.py`), the demo now measures mean +0.01,
p99 +0.03 and 0.95× its fine detail, with an identical shadow.

| Setting | Value |
|---|---|
| Sun strength | 3.6, colour `(1.0, 0.96, 0.90)`, angle 1° |
| Sky (world) | 0.55, colour `(0.78, 0.82, 0.90)` |
| Exposure | −0.2 (Standard view, Medium High Contrast look) |
| Ground | invisible, but blocks light from below and bounces warm `(0.20, 0.17, 0.13)` |
| Contact AO | ground-only AO pass with a 0.45 m radius, merged under the body as a black skirt |

Contact AO is rendered as its own pass on purpose. A sky-lit shadow catcher records faint
occlusion far across the ground, which made sprites fill their whole canvas.

**Kit building defaults (measured 2026-12-18).** The exposure above was tuned before the colour
and wear passes changed the material library. Every later building raised it and softened the
packer by eye. A controlled test rendered two buildings with their own `render:` and `pack:`
tuning removed (the chemical works with one facing, the composter), packed them with each
candidate and scored the main sprite beside its vanilla peer. Near-black is the share of opaque
pixels with value under 0.10; hard steps are 1 px steps over 25 L*.

| Main sprite | Mean | p95 | p99 | Chroma | Hard steps | Near-black |
|---|---|---|---|---|---|---|
| Oil refinery | 0.30 | 0.73 | 0.85 | 11.8 | 3.6 % | 20 % |
| Chemical works, rig defaults (exposure −0.2, packer clarity 0.3) | 0.26 | 0.65 | 0.85 | 10.3 | 6.2 % | 23 % |
| Chemical works, no contrast look, exposure −0.3, sky 0.68, clarity 0.1 | 0.28 | 0.60 | 0.75 | 10.1 | 3.7 % | 14 % |
| **Chemical works, new defaults** | 0.30 | 0.70 | 0.90 | 11.8 | 5.0 % | 16 % |
| Assembling machine 2 | 0.32 | 0.78 | 0.92 | 11.6 | 11.8 % | 16 % |
| Composter, rig defaults | 0.27 | 0.69 | 0.84 | 12.2 | 9.3 % | 25 % |
| Composter, no contrast look, exposure −0.3, sky 0.68, clarity 0.1 | 0.29 | 0.64 | 0.76 | 11.7 | 5.8 % | 16 % |
| **Composter, new defaults** | 0.31 | 0.73 | 0.90 | 13.8 | 7.6 % | 19 % |

`tools/kit.py` therefore starts buildings at exposure +0.12 with packer highlights 0.78,
cavity 0.84, edges 0.14 and clarity 0.05. Dropping the contrast look removed near-black pixels
but flattened the highlights below every peer. An even softer packer (clarity 0.035, edges 0.10,
cavity 0.72) measured about the same on the chemical works and left the composter with too few
near-black pixels (11 %). Turrets, vehicles and hand-made models keep the rig defaults.

Since the renders carry form passes, the packer's masks follow the model, not its paint, and
the building amounts moved to highlights 1.0, cavity 0.6 and edges 0.25. On the same controlled
renders that kept both benchmarks in every band with fewer hard steps on the chemical works
(4.6 % against 5.1 %) and its near-black share at the oil refinery's (21 %); the numbers are in
[BENCHMARKS.md](BENCHMARKS.md#form-passes-2026-12-19).

**Sky (measured 2026-12-19): not what makes metal read as paint.** Vanilla's metal is bright
where it faces the sky and dark lower down. Down an east-west run of the game's pipe the value
climbs from 0.46 at the top edge to 0.95 a quarter of the way down, then falls to 0.14–0.19. The
band 20–45 % down averages 0.87 and the band 55–80 % down 0.32, a contrast of 0.55. The rig's sky
is one colour, so a mirror-like face reflects the same grey whichever way it faces.
`render: {sky: gradient}` ([SPEC](SPEC.md#sky)) shows reflections a sky that rises linearly with
the sine of elevation to a zenith three times the horizon (the CIE overcast sky), with the uniform
sky's mean, and leaves diffuse light on the uniform sky. A controlled test rendered a sphere, an
upright cylinder, a bevelled box and bevelled pipes in each material at building exposure:

| East-west pipe: band contrast / correlation with the game's pipe | Uniform | Gradient 3:1 | Gradient 6:1 |
|---|---|---|---|
| Game's pipe | 0.55 | | |
| `pipe` (metallic 0.45, roughness 0.36) | 0.16 / 0.86 | 0.18 / 0.89 | 0.19 / 0.90 |
| `bare_steel` (0.35, 0.38) | 0.18 / 0.85 | 0.20 / 0.87 | 0.21 / 0.88 |
| `copper` (0.8, 0.35) | 0.14 / 0.85 | 0.19 / 0.90 | 0.22 / 0.92 |
| `brass` (0.8, 0.35) | 0.20 / 0.91 | 0.25 / 0.94 | 0.27 / 0.95 |
| `glass` (0.6, 0.12) | 0.10 / 0.76 | 0.13 / 0.84 | 0.14 / 0.87 |
| blue and cream paint | 0.15–0.17 / 0.83–0.85 | 0.16–0.17 / 0.83–0.86 | 0.16–0.17 / 0.83–0.86 |

Painted faces (top, west, east, south) stayed within 0.01. A gradient for every ray, scaled to
keep a top face's light, darkened their east and south faces by 0.01–0.03 and reflected no
better, so the option leaves diffuse light alone. Bare steel made reflective (metallic 0.85,
roughness 0.3) went from correlation 0.83 to 0.92 at 6:1: the sky shows only in metal that reflects.

On the examples' main layers (every direction, raw renders) the gradient moved no statistic by
more than 0.01:

| 3:1 / 6:1 against the uniform sky | Mean | p95 | p99 | Mean per-pixel change |
|---|---|---|---|---|
| Autocannon turret | +0.002 / +0.003 | +0.006 / +0.009 | +0.004 / +0.006 | 0.007 / 0.010 |
| Ore hauler | +0.002 / +0.003 | +0.006 / +0.008 | +0.005 / +0.008 | 0.004 / 0.006 |
| Chemical works, north base | +0.000 / +0.001 | 0 | 0 | 0.004 / 0.005 |
| Reedworks v11, water layer | +0.006 / +0.009 | +0.004 | | fine detail ±0.0001 |

The kit's metal reads as paint because the library's steel barely reflects, not because of the
sky, and even copper and brass close only about a fifth of the gap to the game's pipe. The option
stays off by default and changes no existing spec; it is not worth an in-game check until metal
reflects. Physical water gains nothing visible either: its ripples tilt the reflection by a few
degrees, too little for a smooth gradient to show, and the 6:1 sky only greys the pool slightly.

---

## 4. Sprite layers (what vanilla ships)

| Layer | Format in vanilla | Prototype flags | Notes |
|---|---|---|---|
| **main / base** | RGBA. Opaque body with a soft, low-alpha AO/dirt fringe at the ground. | — | The *static* part of a building. Often 1 frame with `repeat_count = N`. |
| **anim** | RGBA | `frame_count = N` | Only the moving parts, pre-occluded by static parts in front (render the static parts as **holdout**). |
| **shadow** | **Pure black**, alpha ≈ 1 inside, soft edge. LA or paletted PNG. | `draw_as_shadow = true` | The engine merges all shadows and applies the transparency itself. **Never** bake 50 % grey shadows. The under-body part can be cut away, since it's hidden anyway. Shadows are BC4-compressed in game. |
| **glow / light** | **RGB on black**, no alpha | `draw_as_glow = true` + `blend_mode = "additive"` (status lights, fire) or `draw_as_light = true` (light that only shows in the night light map) | Usually goes into `working_visualisations`, so it only shows while working. The main sprite shows the lamps *off*. |
| **mask** | Greyscale (R=G=B) with alpha | `apply_runtime_tint = true` | Recoloured at runtime (player colour, recipe tint). FFF-218: keep **tint alpha at 0.5**, and **desaturate** the main-sprite area under the mask, or tints look wrong. |
| integration patch | RGBA ground decal | `integration_patch` | Dirt and darkening on the ground under labs, radars and similar. |
| reflection | Tiny low-res sprite, `scale = 5` | `water_reflection` | Only matters for entities on water. |
| frozen | Full RGBA overlay | `frozen_patch` | Aquilo frost variant. |

---

## 5. Colour, materials & detail

### Measured colour statistics (opaque pixels of main sprites)

| Sprite | mean chroma (C*) | (HSV saturation) | value p05 / mean / p95 |
|---|---|---|---|
| assembling-machine-2 | 11.6 | 0.36 | 0.05 / 0.31 / 0.75 |
| centrifuge | 8.8 | 0.23 | 0.05 / 0.32 / 0.69 |
| chemical-plant | 13.6 | 0.45 | 0.05 / 0.28 / 0.76 |
| oil-refinery | 11.9 | 0.40 | 0.03 / 0.31 / 0.73 |
| steam-engine | 9.1 | 0.30 | 0.06 / 0.30 / 0.68 |
| electric-furnace | 5.5 | 0.20 | 0.04 / 0.32 / 0.75 |
| lab | 7.1 | 0.16 | 0.13 / 0.37 / 0.86 |
| steel-furnace | 10.7 | 0.35 | 0.02 / 0.26 / 0.72 |
| storage-tank | 13.4 | 0.37 | 0.09 / 0.38 / 0.75 |
| foundry (Space Age) | 13.3 | 0.50 | 0.02 / 0.27 / 0.68 |
| electromagnetic-plant (Space Age) | 6.7 | 0.25 | 0.00 / 0.15 / 0.44 |
| gun-turret | 7.3 | 0.26 | 0.02 / 0.31 / 0.82 |
| laser-turret | 6.8 | 0.21 | 0.04 / 0.39 / 0.97 |
| car | 4.2 | 0.17 | 0.01 / 0.30 / 0.81 |
| tank | 4.7 | 0.18 | 0.02 / 0.28 / 0.76 |

Chroma is CIELAB C*, the mean over opaque pixels: how colourful a pixel looks. HSV saturation is
shown only for comparison with older notes. It is the wrong measure for these dark sprites: HSV
calls a near-black pixel saturated when its channels differ by 1/255 (value 0.02 with one channel
at 0.01 is 50 % saturation). On our renders half of the HSV saturation came from pixels darker
than 0.15, so crushed crevices read as "too colourful" and the fix it suggested (greyer
materials) made sprites less like vanilla. `score.py`, the packer's style check and the in-game
report all use chroma.

Rules that fall out of this:

* **Dark overall.** Mean brightness is about 0.25–0.35, and pure white is reserved for tiny
  specular glints.
* **Warm bias.** In almost every sprite R > G > B. Even "grey" steel leans brown.
* **Moderate colour.** Mean chroma is 5.5–13.6 on buildings, about 7 on turrets and 4–5 on
  vehicles. Colour comes from tier or planet accents, not from the bulk of the metal.
* **Two hue families and a few accents.** Every vanilla sprite pairs a warm majority (rust,
  brown steel, cream) with a second, cooler family, and carries a few strongly coloured accents.
  The second family is mostly olive and khaki green (refinery, steam engine, centrifuge: Lab hue
  95–125); true blue appears on assembling machine 2. The accents are mostly brass and ochre (hue
  about 70: gears, the gun turret's ammo belt, the car's springs) plus orange rust. See below.
* **Deep blacks in crevices** (p05 ≈ 0.02–0.05) give the strong local contrast.

### Colour composition (measured)

Share of lit pixels (L* > 15) that are clearly coloured (C* ≥ 12), strongly coloured (C* ≥ 25),
and cool (coloured, Lab hue 90–330°: olive, green, teal or blue). For the audit, `score.py`
counts a strong cool pixel in the cool group only, so the orange and cyan overlays never overlap.

| Sprites | coloured | strong | cool |
|---|---|---|---|
| Buildings (assembling machine 2, chemical plant, centrifuge, refinery, steam engine, electric furnace, lab) | 12–67 % | 2–24 % | 2–17 % |
| Turrets (gun, laser) | 25–35 % | 8–9 % | 2–4 % |
| Vehicles (car, tank) | 10–19 % | 2 % | 1–3 % |

Average colour of those pixels in vanilla:

| | strong (accents) | cool (second family) |
|---|---|---|
| assembling machine 2 | `#a5784c` brass, hue 67 | `#3e546b` blue paint, hue 263 |
| chemical plant, steam engine, centrifuge | `#895c25` `#785020` `#92762c` ochre, hue 71–87 | `#746f54` `#757054` `#736945` khaki, hue 94–101 |
| oil refinery | `#8e5941` orange rust, hue 48 | `#7a785e` khaki, hue 101 |
| gun turret | `#a88156` brass ammo belt, hue 72 | `#bfb597` light khaki metal, hue 95 |
| car, tank | `#7f6233` `#ab7e58` springs, hoses, hue 68–82 | `#9e957d` `#8d8769` khaki, hue 92–99 |

Plan this in the brief: which parts carry the warm majority, which carry the second family
(olive `green` paint, `blue` paint), and which parts get the strong accents (`brass`, `copper`,
`red`, orange rust on `iron`). Concentrate colour: vanilla's bulk is fairly plain and its accents
are saturated. Texture and weathering vary colour within a surface; they cannot supply these areas.
Accents must face the camera: parts on north faces or behind tall parts don't count.

### Typical palette clusters (k-means on vanilla sprites)
* **Rusty steel / iron:** `#181616 #2d2520 #392b22 #4f4138 #654b39 #906b4d`
* **Warm metal highlights / painted cream:** `#9a866f #b59a7c #c7b398 #d9c8af`
* **Tier accents:** AM2 blue `#323e49 #1d2126`. Lab blue `#4862bc #35416a`. Centrifuge olive `#777461 #655e47 #8e886b`.
* **Space Age foundry rust-orange:** `#6f513b #8d7056 #673622 #3f1e12 #b7a186`
* **Brass / copper pipes:** `#a77d58 #7b5f49 #84563d`

### Pipes (measured)
Pipes on a building must match the ones the player connects to it, in size and colour. Measured on
`base/graphics/entity/pipe` at 64 px per tile:

| | vanilla | kit |
|---|---|---|
| pipe across | 39 to 41 px (0.63 tiles) | `port` radius 0.31 |
| flange ring across | 51 px (0.80 tiles) | 1.27 x the pipe |
| body | olive-grey metal, pale highlights (about `#726a53`, `#d5d1ba`) | material `pipe` |
| flange rings | dark, rusty brown (about `#4c3a27`) | material `pipe_flange` |

How vanilla's machines carry them, compared in game with pipes placed on the oil refinery and
chemical plant ([FFF-181](https://factorio.com/blog/post/fff-181): Wube pasted the new pipe
graphics into both when the pipes went high-res):

* **Fill the tile square.** At 45 degrees a metre of depth shows as 0.71 tiles, so a machine
  modelled N m deep leaves its connections stranded. The oil refinery's sprite spans its whole
  5 x 5 square in every facing. Kit buildings are laid out in the game's tiles (`layout: tiles`,
  the default: a tile of depth is 1.41 m).
* **The pipe comes out from under the machine.** A short plain length of the game's pipe (`port`)
  runs from the edge of the tile square in under a vessel, as the oil refinery's do. No big end
  flange: the game's pipe has its own.
* **Stand a body over every connection**, about 0.3 tiles in from the edge. From the front it
  leaves a short stub showing; from behind it covers the joint, so no ground shows at the seam. Low
  boxes set back from the edge leave a gap, and a base plate under bare stubs looks bolted on.
* **Match the pipe's shading, not only its colour.** The game bakes a hard directional light into
  its pipes: across a north-south run, (224,220,199) just left of centre falling to (45,42,28) at
  the right edge; on an east-west run the highlight is near the top. A lit material renders a mouth
  flat beside it, so mouths use `FA_Pipe_NS` / `FA_Pipe_EW`, painted by surface normal. Keep your own
  pipes from starting where the game's pipe ends, or it seems to climb onto them.
* **A pipe is four different pictures.** Compose each facing as its own model (`directions: 4`):
  the ground plan turns with the fluid connections, the camera and sun stay put.
* **Internal pipes come in several sizes** (radius about 0.21 for main runs, 0.12 to 0.15 for the
  rest, 0.07 for lines), thinner than the connections and crossing over the bodies.
* **Bends are separate segments** with a bolted flange at each end, and rust beside the flanges.
  A smooth uniform tube reads as plastic.
* **Colour:** connections and main runs use the game pipe's; smaller ones follow the machine
  (rusty iron, dark steel, copper).
* **Stub length.** `port` `length` is metres of model, and a tile of depth is 1.41 m, so on a
  north or south side the default 0.85 reaches about 0.6 tiles in. At 0.5 the game's flange sat on a short sleeve in
  front of the vessel and the pipe looked loose.
* **What did not work**, each judged beside the oil refinery in game: connections thinner than
  the game's pipe or in another colour; stubs sticking out past the tile edge; raised elbows
  (they read as overhead pipe); a sleeve, weld bead or flange plate where the game's pipe meets
  the vessel (the game's own flange already sits there); a vessel stopping about 0.1 tiles short
  of the stub, which shows ground and leaves the pipe floating; matte, pale stubs; and drawing
  the game's pipe sprite into the machine while locking its rotation, which hides the problem
  instead of solving it. Still open: the stubs read a little lighter and more speckled than the
  game's pipe.

Check a new machine with real pipes placed, beside a vanilla one with pipes
(`ingame_shot.py --setup examples/chemical-works/setup-pipes.lua`).

### Water (measured)
Vanilla water is a tile shader, not a sprite ([FFF-323](https://factorio.com/blog/post/fff-323)):
noise from the old water sprite, summed at a few scales, clamped into soft light and dark patches
and drifted slowly. Its prototype (`base/prototypes/tile/tiles.lua`, effect `water`) sets
`animation_speed` 0.07, `animation_scale` 0.006 and an effect colour of `{21, 147, 167}`.
Measured with `tools/measure_water.py` on the [Reedworks XI capture](../examples/reedworks-v11/ingame/water.txt):
patches of `water` and `water-green` tiles beside the machines at 64 px per tile, 24 frames
5 ticks apart, with [night](../examples/reedworks-v11/ingame/night-water.txt) and
[32 px per tile](../examples/reedworks-v11/ingame/gameplay-water.txt) captures of the same boxes.

| | vanilla `water` | vanilla `water-green` | Reedworks X, painted water | Reedworks XI, `surface: physical` |
|---|---|---|---|---|
| mean colour, pool | `#117484`, blue-teal (sRGB 17, 116, 132) | | grey-green (51, 92, 82) | blue-teal (29, 94, 101) |
| mean colour, settling bed | | `#233A0A`, murky green (35, 58, 10) | lawn green (77, 93, 50) | murky green (37, 54, 13) |
| value p10 / p50 / p90 | 0.48 / 0.51 / 0.54: a narrow band | 0.15 / 0.24 / 0.25 | 0.25 / 0.36 / 0.46 (bed 0.28 / 0.38 / 0.46) | 0.21 / 0.43 / 0.53 (bed 0.09 / 0.22 / 0.36) |
| chroma | 26 | 31 | 18 (bed 28) | 19 (bed 26) |
| fine detail (as in the capture report) | 0.022: soft | 0.014 | 0.089 | 0.058; 0.029 with the fall stopped |
| mean wavelength | 7 px | 7 px | 5 px | 7 px |
| ripple: size of what changes over 4 frames | 12 px | 9 px | 11 px | 10 px; 11 px with the fall stopped |
| pixels changing more than 8 levels a frame | 1.2% | 0.9% | 58% (bed 42%) | 26% (bed 3.5%); 8% with the fall stopped |
| the same at night | 1.2% | 0.0% | 32% | 11%; 0.4% with the fall stopped |
| the same at 32 px per tile | 0.5% | 0.3% | 58% | 26%; 8% with the fall stopped |
| change over the loop | 42% of pixels | 19% | 97% | 94%; 90% with the fall stopped |
| correlation with frame 1 after 1, 2, 4, 8 frames | 0.97, 0.93, 0.84, 0.69 | 0.99, 0.98, 0.95, 0.90 | 0.47, 0.33, 0.41, 0.17: flicker | 0.96, 0.91, 0.80, 0.78; 0.99, 0.98, 0.96, 0.92 with the fall stopped |

So vanilla water is calm, low in contrast and blue-teal, and its pattern changes slowly and
smoothly, without drifting. Kit water should keep those traits: a building's pool may be
shallower and show its bed, but it should not flicker, glitter or read as grass. Lay `water`
tiles beside the subject in the check scene ([XI's](../examples/reedworks-v11/check.lua) does,
with `water-green` for murky water) and measure the same boxes on every version with
`measure_water.py`, by day and night, at both zooms.

Ripple is the size at which the difference between frames 4 apart has the most power, after a
1 px blur at 64 px per tile. A box resolves sizes up to two thirds of its short side, about
13 px in these boxes, so read vanilla's 12 px as at least 12. The mean wavelength measures the
whole frame, still bed included.

Still physical water moves like vanilla's: soft patches of rougher surface about .4 m across,
cat's paws, come and go in place. Waves short enough to see would have to travel about a metre
a second to loop in 2 s, so the mesh carries only a long, low swell, which the rig's even sky
hardly shows. With the fall stopped 8% of the pool changes a frame by day and 0.4% at night,
against 26% and 1.9% for the first physical water, which rippled a fine bump. The game draws a
sprite about one level off its sheet, differently each frame, probably the block compression of
[FFF-281](https://factorio.com/blog/post/fff-281): in a still pool box that alone
turns a few percent of the pixels, where the sheet turns under 2%. Vanilla's shader water has no
such floor. Below a working fall the foam where the sheet plunges and the sheet's streaks keep
26% of the pool changing (first physical water 45%); they play in the fall's layer and stop
with it.

The settling bed has `water-green`'s hue and chroma and its value too, so it reads as dark as
vanilla's murky water, which is the peer. The first physical water's bed had the same value but
read darker, brown and dull at chroma 20. The falling sheet's bubbles scatter light from the
lip down, so its top reads as pale water instead of the dark recess behind it, and it changes
11% a frame instead of 32%. Darker streaks still run down the middle of the sheet.

### Materials & weathering
* **Rusted, painted steel** is the default. Paint is worn through on edges and corners, and
  rust collects in cavities.
* **Edge highlights.** Thin (1–2 px), bright, desaturated glints on convex edges carry most of
  vanilla's brightest pixels and make shapes read at 64 px/tile. They're brightest on edges facing
  up and west, toward the sun. The rig rounds every edge in shading with a 1.5 cm Bevel normal, and
  turns convex edges into polished light metal (`EDGE_HIGHLIGHTS` in `factorio_rig.py`). Without
  it, the demo's p99 was 0.80 and only 0.5 % of its pixels were above 0.85. Polished brass and
  copper keep their colour: the highlight takes the bare metal's colour as far as the material is
  metallic. Small parts are nearly all edge, so with a neutral highlight brass cartridges and
  fittings rendered grey.
* **Cavity grime.** AO-driven darkening plus brown dirt in concave areas.
* **Colour, not just brightness.** Wear shows a different hue underneath: blue or cream paint
  chips to brown primer and grey metal, rust runs from dark brown to orange, dust is pale and grey,
  oil and soot are near-black. The rig's `WEATHERING` (chips, rust tones, streaks, stains, dust,
  grain, hue drift) does this procedurally.
* **Greebles.** Rivets, bolts, cables, small pipes, hatches and vents. Vanilla is *dense* with
  detail, but every detail reads as a clear light/dark shape at 64 px/tile.
* **Hazard stripes** (yellow/black) and small coloured cables are used sparingly as accents.
* **No outlines.** Edges are defined by lighting contrast and the paint-over, not by drawn lines.

### Pixel feel (measured)
Why a render that matches vanilla's brightness and palette can still look "off" up close.
Measured by `tools/score.py` on the main sprites, inside the silhouette:

| | Buildings (AM2, chemical plant, centrifuge, oil refinery, steam engine) | Turrets (gun, laser) | Vehicles (car, tank) |
|---|---|---|---|
| mid detail, 2–4 px (L*/100) | 0.050–0.074 | 0.080–0.100 | 0.067–0.077 |
| 1 px detail ÷ 8 px detail | 0.40–0.93 | 0.57–0.69 | 0.68–0.84 |
| colour grain (local a*+b* spread) | 4.3–8.3 | 4.5–4.8 | 3.3–3.7 |
| hard 1 px edges (steps over 25 L*) | 2–11 % | 11–13 % | 7–14 % |

* **Detail lives at the scale of parts.** Every vanilla sprite has less energy at 1 px than at
  8 px. A 1 px unsharp mask, 1 px speckle or thin bright outlines push that ratio above 1: the
  render reads as noisy and over-sharpened, not detailed. The paint-over adds contrast at the scale
  of parts (crevices darker, rims lighter), which is what the packer's contrast masks imitate.
* **Colour varies at every scale from 1 to 8 px**, about equally. Brightness-only noise leaves
  each surface one hue. Half of the gun turret's colour grain sits in a fifth of its pixels: brass
  ammo, a rusty gear ring, orange rust against grey steel. Colour variety is composition (small
  parts in contrasting materials) as much as texture.
* **Hard steps where parts meet, no halos around them.**

### Form (measured)
Next to vanilla, a model built from boxes reads as a diagram of a machine. `tools/score.py`
measures it as the share of edges (lightness steps over 8 L* between neighbouring pixels) that
lie on horizontal or vertical runs of 10 px or more, and the share of the outline on straight
runs (diagonals included):

| | Buildings | Turrets (gun, laser) | Vehicles (car, tank) |
|---|---|---|---|
| % straight lines | 13–24 (electric furnace 26) | 15–18 | 19–25 |
| % straight outline | 8–42 | 16–17 | 33–47 |

Our first benchmarks measured 53 (stamp mill), 25 (turret) and 52 (hauler) on the first, with
clay and painted renders alike: it is the geometry, not the texture. After the form pass they
measure 42, 20 and 37. Removing any one part left it
unchanged; the whole vocabulary was axis-aligned boxes. What vanilla does instead:

* **Rounded and chamfered bodies, walls that lean in.** Assembling machines have chamfered
  corners, the electric furnace a battered base, tanks and vents are rounded.
* **Lying cylinders and curved pipes.** Tanks lie across roofs; pipes bend, run diagonally, wrap
  round bodies and spill over the edges, so the outline is machinery, not a slab.
* **A jumble at many angles.** Arms, chains and small parts are not aligned to the grid, and
  parts overlap, cutting each other's edges short.
* **Turrets on legs and a geared ring**, tyres with staggered tread.

### Readability
* Strong silhouette at **zoom 0.5** (32 px/tile): squint-test your render.
* Moving parts must be visible from the 45° camera. Fans and gears face up or south.
* Status lights sit on the south or west face so they're visible.

---

## 6. Animation

* The game runs at **60 ticks/s**. `animation_speed = 1` means one frame per tick. Crafting
  machines multiply this by their crafting speed.
* Common vanilla loops: **64 frames** (assembling machines, centrifuge, crusher) and **24–33 frames**
  (chemical plant, cryogenic plant, lab). Speeds are typically 0.16–1. The foundry uses 0.16.
* **Loop seamlessly.** Frame N+1 must equal frame 1. Render frames 1..N of an N-frame cycle, never
  N+1. For rotations, rotate 360° over N frames exactly.
* **Split static and moving.** Static parts go in a 1-frame `base` (with `repeat_count = N`).
  Moving parts go in the `anim` sheet. Static geometry in front of moving parts is rendered as
  *holdout* in the anim pass. This saves a great deal of VRAM.
* Lights, fire and smoke live in **`working_visualisations`**, often with `fadeout = true` or
  `effect = "flicker"`.
* Multi-state machines (warm-up, loop, cool-down) are separate sheets, as in the
  electromagnetic plant.
* Avoid per-frame noise: denoise consistently and use enough samples. Block compression
  (YCoCg-DXT/BC3) turns frame-to-frame noise into visible shimmer (FFF-281).

---

## 7. Technical limits & conventions

* **8192 px** max per image file. **4096 px** max per frame.
* Big sheets use `line_length` (frames per row). If a sheet still exceeds 8192 px, split it into
  `filenames = {"-1.png", "-2.png"}` with `lines_per_file`, exactly as the foundry does.
* `RotatedAnimation` sheets: **one row per direction, one column per frame**. With
  `line_length = 0`, each direction gets its own row. Directions start at north and go clockwise.
* 4-way buildings (`Animation4Way`) use separate north/east/south/west sheets.
* Sprite metadata file (what `util.sprite_load(path, overrides)` reads from `path.lua`):
  ```lua
  return
  {
    width = 148,
    height = 158,
    shift = util.by_pixel( 1.5, -15.5),
    line_length = 8,
    -- optional, for multi-file sheets:
    -- filenames = { "-1.png", "-2.png" },
    -- lines_per_file = 8,
  }
  ```
  Frame sizes are **even**, so shifts land on whole HR pixels (multiples of 0.5 in `by_pixel` units).
* Shadows are always BC4-compressed in game, so only the alpha matters. Everything else uses
  YCoCg-DXT by default, so expect slight chroma blur on 1 px coloured details.

---

## Automated checks

The [audit](WORKFLOW.md#score-and-iterate) tests seven properties of the first frame.
The cutoffs below are practical estimates for industrial entities. All 32
[reference sprites](CALIBRATION.md) pass. A failure calls for inspection, especially
with asymmetric layouts, thin structures, moving vehicles or unusually coloured materials.

| Check | How the audit estimates it |
|---|---|
| West light | Positive average of three brightness differences on pixels above 90% opacity. Compare the left and right 40% of the silhouette's width, pixels two steps apart horizontally, and the first and last four pixels of each horizontal span at least 12 pixels long. Divide those differences by 0.1, 0.005 and 0.15 respectively before averaging. |
| Separate shadow | A visible shadow layer with `draw_as_shadow`, or the separate PNG you supplied. Missing PNG input is untested. A separate layer cannot rule out a second shadow baked into the body. |
| East cast | Both the shadow's pixel centroid and its right edge are at least 0.1 tile east of their body counterparts after aligning origins. |
| Black shadow | Maximum RGB channel at most 3/255, allowing slight encoding differences. |
| Solid shadow | 90th percentile alpha at least 0.95. This catches a uniform half-opacity shadow while allowing soft edges. |
| Scale | Body width 0.75 to 1.35 times footprint width at 64 px/tile. |
| Placement | Bottom edge from 0.80 tile above to 0.45 tile below the footprint's south edge. Requires the entity origin. |

The body bounds use alpha above 50% and the shadow checks use alpha above 8%.
Footprints use prototype tile dimensions when available, otherwise the collision box rounded
up to whole tiles. The checks cannot determine camera angle, loop quality, mask tint, lamp
visibility or how well the silhouette reads among other entities. Use the full checklist too.

## 8. Checklist before you ship a sprite

- [ ] Rendered with the rig's camera: ortho 45°, 64 px/tile, aimed at `0.2071·D`.
- [ ] South edge of the footprint sits on the bottom of the tile square. Check this in the preview.
- [ ] Shadow is pure black, falls east, and is drawn with `draw_as_shadow = true`.
- [ ] Lamps are *off* in the main sprite and *on* in the glow sheet (`draw_as_glow`, additive).
- [ ] Mask area is desaturated in the main sprite. Mask uses `apply_runtime_tint` with tint alpha 0.5.
- [ ] Brightness and chroma fall in the ranges above (the packer prints these stats).
- [ ] The loop is seamless: no duplicated first/last frame.
- [ ] Every file is ≤ 8192 px and every frame ≤ 4096 px.
- [ ] Squint test at 32 px/tile: does the silhouette read?
- [ ] In-game check (`tools/ingame_shot.py`): status `working`, shadow darkness equal to vanilla's, and nothing floating or sunk next to the vanilla building.

---

## Sources
* [FFF_NOTES.md](FFF_NOTES.md): notes on all the Friday Facts posts about the art
* [FFF-146 – The GFX workflow](https://factorio.com/blog/post/fff-146): Blender, Photoshop contrast masks, After Effects, spritesheeter.py
* [FFF-218 – Import bpy, Export player](https://factorio.com/blog/post/fff-218): bpy-generated render layers, colour masks, tint alpha 0.5
* [FFF-227 – Rendering, Trees](https://factorio.com/blog/post/fff-227): separate shadow sprites, merged shadows
* [FFF-281 – For a Few Frames More](https://factorio.com/blog/post/fff-281): texture compression, BC4 shadows
* [FFF-172 – Blending and Rendering](https://factorio.com/blog/post/fff-172): tints, additive blending, pre-multiplied alpha
* Forum: [Sharing my Blender setup and tips](https://forums.factorio.com/viewtopic.php?p=614272) (Standard view transform, shadow catcher, sun ≈ 50.7°)
* Forum: [Question on camera angle / perspective](https://forums.factorio.com/viewtopic.php?p=473901)
* Forum: [[Guide] Making spritesheets with Blender](https://forums.factorio.com/viewtopic.php?p=84796)
* Factorio 2.1 prototype docs: `AnimationParameters`, `RotatedAnimation`, `SpriteParameters`, `WorkingVisualisation`
* Vanilla data: `data/base` and `data/space-age` (`graphics/entity/**/*.png|.lua`, `prototypes/entity/*.lua`)
