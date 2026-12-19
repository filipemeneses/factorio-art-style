# Entity spec reference (`tools/kit.py`)

A spec is a YAML (or JSON) file that describes an entity as **semantic parts** placed on each
other's faces. `tools/kit.py` compiles it into a Blender model built from the parametric part
library in [`blender/fakit/`](../blender/fakit/), checks it, renders it with the Factorio rig,
packs the sprites and writes a mod. The library supplies the Factorio look: bevels that catch
edge highlights, rivets, seams, flanges, weathered materials and loop-safe motion. The spec only
says *what* goes *where*.

Examples: [chemical works](../examples/chemical-works/chemical_works.yaml) (5×5 building),
[autocannon turret](../examples/autocannon-turret/autocannon_turret.yaml),
[ore hauler](../examples/ore-hauler/ore_hauler.yaml) (vehicle).

```yaml
name: fa-chemical-works            # entity / file name; prefix it with your mod's prefix
title: Chemical works              # locale name (default: from name)
kind: building                 # building | turret | vehicle
tiles: [5, 5]                  # footprint, east-west x north-south
loop: 32                       # frames in the animation loop
animation_speed: 0.4
directions: 1                  # building: 1 or 4. turret / vehicle: 64 (or 32, 16...)
layout: tiles                  # building: the default, on the game's grid; or metres (below)
keywords: [heavy, industrial]  # mood; score.py --critique reads it (paintover: --prompt-extra)
palette: {paint: blue, light: cream, accent: red, frame: iron, metal: steel, deck: steel}
prototype:                     # what the generated mod copies from vanilla
  copy: assembling-machine/assembling-machine-2
  crafting_categories: [crafting, advanced-crafting]
  crafting_speed: 1
render: {samples: 96}          # any factorio_rig config key (see WORKFLOW.md); buildings start at exposure 0.12
pack: {edges: 0.1}             # packer options: highlights, cavity, edges, contrast_radius,
                               # clarity, sharpen, vapor_glow, texture_damping, masks (see below)
frozen: {snow: 0.65}           # buildings: also render Space Age's frozen patch (below)
remnants: true                 # buildings: also render the corpse it leaves when destroyed
light: {intensity: 0.4, size: 4}  # furnaces, crafting machines: the working glow flickers and lights
                               # the ground at each furnace_mouth (or `parts: [ID]`); `light: true`
reference: {image: reference.png, features: [twin stacks, drum on a toothed wheel]}
                               # a concept to compare every look against (kit.py ref writes it)
blueprint: kiln.yaml           # measured drawings to compare every look against (docs/BLUEPRINTS.md);
                               # {file: kiln.yaml, skip: [stack]} leaves out parts they do not show
parts:
  - {id: base, type: plinth}
  - {id: hall, type: housing, on: base.top, at: [0, 0.5], size: [3, 2, 1.5], mask: true}
  - {id: fan, type: fan, on: hall.top, radius: 0.4}
```

## Coordinates

Metres equal tiles. The origin is the centre of the footprint on the ground. **x = east,
y = north, z = up.** The camera looks north from the south, 45° down, and the sun comes from the
west. Buildings face south (their best side faces the camera). Turret heads and vehicles face
**north**: direction 0 is north and directions go clockwise.

Buildings use `layout: tiles` by default: `at` and path points are **tile positions as the game
sees them**, x east, n north. Heights stay in metres. The camera shows depth at sin 45, so the
compiler places n at y = 1.41 n (front edge fixed) and a building fills its whole tile square, as
vanilla's do. A part's own size stays in metres: a cylinder of radius r covers 0.7 r tiles
north-south. `layout: metres` places everything in metres instead, so a model N m deep fills only
0.71 N tiles of its square; older examples written that way say so.
Add `directions: 4` and each facing is its own model, the ground plan and the `port`s turned a
quarter at a time ([`tools/rotations.py`](../tools/rotations.py)); the mod joins the four.
`kit.py look` then shows every facing on one sheet (`build/NAME-facings-look.png`); pass
`--facings east,west` to look at fewer.

## Placing parts

Parts are built in order, and a part can only refer to parts defined above it. Each part is
modelled in its own frame (centred, bottom at z = 0, front facing south) and then placed:

| Key | Meaning |
|---|---|
| `on: ground` (default) | Stands on the ground. `at: [x, y]` is its position. |
| `on: ID.top` | Stands on top of part ID. `at: [dx, dy]` is the offset from the top's centre. |
| `on: ID.south` / `north` / `east` / `west` | Mounted on that wall of part ID, front facing out. `at: [u, h]`: `u` is the offset along the wall, to the right as seen from outside, and `h` is the height of the part's bottom above ID's bottom. |
| `z` | Extra height (metres). |
| `rot` | Extra turn about z (degrees, counter-clockwise seen from above). |
| `out` | Push a wall-mounted part out from the wall (metres). |

Path parts (`pipe`, `cable`, `ammo_belt`, `beam`) take points instead of a mount. A point is `[x, y, z]` in
entity coordinates, `"ID.face"` (the centre of that face of ID's box), or
`{at: ID.face, offset: [dx, dy, dz]}`.

### Draped cables and belts

`cable` and `ammo_belt` hang through their points (`shape: drape`, the default since
2026-12-19). A rope solver (`blender/fakit/rope.py`: position-based dynamics run to rest with
exact lengths, bending, gravity and pins) makes the path `slack` longer than the polyline through
its points, sags it and rests it on the parts defined above it, then draws it as a smooth curve.
A turret head's belt rests on the head, not on the still pedestal. A belt's face turns toward the
surface it lies on and stays level where it hangs, so its cartridges lie across it. The build
report notes each draped part's length and how many of its nodes rest on parts.

| Key | Meaning |
|---|---|
| `slack` | Extra length over the polyline through the points, as a fraction (0.04 = 4 % longer). 0 pulls it taut. |
| `pin` | `all`: every point holds it, and it sags between them (a hose clipped along a wall, a belt led over a dome). `ends`: only the first and last; the inner points shape the first guess, then it settles freely, so it can slide off a dome. Or a list of point indices to hold. |
| `stiffness` | 0 (limp: a V at each held point) to 1 (rounds over them). A belt 0.5, a hose 0.3. |
| `collide` | `false` lets it pass through other parts. |
| `twist` | (belts) extra turns about its length, end to end. |
| `shape` | `polyline`: straight segments with kinks at the points and rigid bars across them. The look before 2026-12-19, which older examples pin. |

Put the held points on or just above the surfaces the path crosses: a point inside a part kinks
the path where its neighbours are pushed out.

A free loop, as vanilla's gun turret hangs its belt off the ammo box: a slack span hangs under
the straight line between its held ends, which is usually behind the part it leaves. Hold a
second point a few centimetres out from where the belt leaves (a lead: two held points fix the
direction it sets off in), hold a clip where the loop should come back, and put one free point
(left out of a `pin:` list) at the loop's bottom: the path through it sets the loop's length,
and the solver lets the loop settle from there. The autocannon turret's `ammo-feed` does this
(`pin: [0, 1, 3, 4]`, stiffness 0.8); guiding the bottom lower dangled it to the pedestal.

## Palette roles

A material is a library name (`blue`, `cream`, `green`, `red`, `steel`, `bare_steel`, `iron`, `copper`, `brass`, `pipe`, `pipe_flange`,
`concrete`, `rubber`, `hazard`, `mask`, `glass`, `ore_iron`, `ore_copper`, `coal`, `stone`, `brick`,
`lamp_green`, `lamp_orange`, `lamp_blue`, `lamp_red`) or a **role** written `"@role"`. Parts
default to roles, so the spec's `palette:` re-themes everything at once.

| Role | Default | Used for |
|---|---|---|
| `@paint` | blue | housing walls and roofs, press frame, boxes |
| `@light` | cream | tanks |
| `@accent` | red | flywheels, valves, crank wheels |
| `@frame` | iron (rusty) | structure: frames, chimneys, gears, hoppers |
| `@metal` | steel (dark) | fittings, bolts, rails, small parts |
| `@deck` | steel | plinth |
| `@trim` | hazard | trims, railings |
| `@ore` | ore_iron | loads on belts and in hoppers |

Quote roles in YAML flow maps: `paint: "@frame"`.

A material or a role can also be a **hex colour**, anywhere a library name goes:
`palette: {paint: "#6f6d48"}` or `paint: "brass#c49a50"` on a part. A bare hex is a paint. The
library paint nearest in colour lends its chips, rust and roughness, and the hex replaces its
colour. Put a library name in front to tint another material instead, keeping its metal and wear
(`steel#4a4a52`, `concrete#8a8070`). Metals render darker than a paint of the same colour. Quote
a hex: an unquoted `#` starts a YAML comment, which leaves the role empty, and the build stops
and says so. A paint renders about 0.72 times as saturated as its hex, and lightness drops with
the colour (`L_look = (L_hex + 6.9) / 1.29`), as weathering greys it. So to match a concept, give
the brighter hex that `kit.py ref` suggests, not the colour picked from the picture. The score's
palette distance still flags colours outside vanilla's range. `tests/blender_hex.py` covers the
materials.

`steel` is dark steel for fittings. `bare_steel` is light, worn, unpainted steel. On turrets and
vehicles it carries the brightest pixels, as on vanilla's gun turret and car; it suits barrels,
roofs and bumpers. Hazard stripes (`@trim`) are high-contrast and saturated, so use them sparingly
on small entities: one band on a turret pedestal was enough to push colour and fine detail
past vanilla's.

`brick` is coursed masonry, for kilns, furnaces and stacks; tint it as `brick#66463a`. On walls
the courses wrap each part round its own upright axis, so a drum's bricks narrow toward its
silhouette. On domes they run in rings, and on flat tops square to the part. Joints are dark and
recessed, bricks vary in tone, and worn edges turn pale clay instead of metal. A course is 0.18 m,
about 4 px at the game's normal zoom, like the stone furnace's stones (`BRICK` in
`blender/factorio_rig.py`). Iron hoops (`bands`) compete with the courses: use two or three.

### Weathering

Every library material is painted, chipped, rusted and dirtied procedurally. The defaults are
`WEATHERING` in `blender/factorio_rig.py`; override them for one entity in its `render:` block:

```yaml
render: {weathering: {chips: 1.4, rust_tones: 0.2, dust: 0.6}}
```

| Key | Default | Effect |
|---|---|---|
| `chips` | 1.0 | chipped paint (times the material's wear): a rust-brown rim, bare metal inside, mostly on edges |
| `chip_scale` | 11 | size of the chips (higher = smaller) |
| `rust_tones` | 0.7 | rust varies from dark brown to orange (0 = one colour) |
| `streaks` | 0.45 | vertical rust run-off |
| `stains` | 0.45 | oil and soot stains, mostly on top faces |
| `dust` | 0.55 | pale, desaturated dust on top faces |
| `grain` | 0.08 | 2 cm grain: dark specks cooler, light specks warmer |
| `hue` | 0.12 | warm/cool drift of the whole surface at about 5 cm |
| `patches` | 0.0 | large rust, cream and blue-grey areas over the paint, about 30 cm across |
| `variety` | 1 | 1: every object's chips, rust, streaks, stains, dust and grain are offset by its own seed, so repeated parts (tanks, legs, buckstays, bolts) wear differently, and each part's tone shifts by up to `part_tone`. 0: copies of a part wear identically |
| `part_tone` | 0.04 | per-part tone jitter, as a fraction of display value, plus half as much warm or cool, like the hand-painted difference between vanilla's panels |

The seed is Blender's Object Info Random, a hash of the object's name (`part/piece`): the same in
every run, facing and frame, and fixed to the part as it moves or turns. The tone comes from the
part id (`fa_tone`, set by `geo.Builder`), so a part's pieces share it. Hand-made models get the
offsets but no tone jitter. Examples built before 2026-12-19 pin `variety: 0` to keep the look
they were accepted with. Measured on the brick kiln's render: the offsets moved mean value by
+0.002 and chroma by +0.11, and the default tone a further +0.0006 and +0.02 (+0.0012 and +0.04
at 0.08): far inside the score's bands, so the jitter reads as paint, not as a colour change.

Orange rust raises chroma and dust lowers it: if `score.py` says chroma is too high, lower
`rust_tones` or raise `dust` before changing the palette.

### Sky

The rig lights every entity with the sun and a sky of one colour ([STYLE_GUIDE §3](STYLE_GUIDE.md#3-lighting-measured)).
Metal and glass reflect that sky, so a mirror-like face shows the same grey whichever way it
faces. `sky: gradient` gives reflections a sky that is brighter overhead than at the horizon, and
leaves diffuse light on the calibrated uniform sky:

```yaml
render: {sky: gradient}            # the same as {sky: {ratio: 3, warm: 0.1}}
```

| Key | Default | Effect |
|---|---|---|
| `ratio` | 3 | zenith brightness over horizon brightness (3 is the CIE overcast sky) |
| `warm` | 0.1 | the horizon warmer and the zenith cooler |

Only glossy rays see the gradient: reflections, and refraction through glass or water. Its mean
over the sky is the uniform sky's, and the ground plane still blocks everything below the horizon.
It is off unless a spec asks for it (`sky: uniform`, the default), and no example uses it yet.
In the controlled test painted faces moved by 0.01 or less. Copper, brass and glass gained a
brighter highlight where they face the sky. The library's steel and pipe materials (metallic
0.3–0.45, roughness 0.36 or more) gained 0.01–0.02 at most, and the turret, hauler and chemical
works changed by 0.01 or less ([STYLE_GUIDE §3](STYLE_GUIDE.md#3-lighting-measured)). Try it on
metal that really reflects.

### Heat tint

`heat:` on a part gives it hot metal's look, in the part's own frame, so it stays put as the part
turns: temper colours (grey scale at the hot end, then blue, purple, bronze and straw) fading
away from a hot source, and soot building up above the source to the part's top. Stone, brick,
rubber, glass and straps take only the soot. Lamps, flames and the tint mask are left alone.

```yaml
- {id: fire_e, type: furnace_mouth, ..., heat: true}           # the builder's hot spot
- {id: stack, type: chimney, ..., heat: {at: bottom, reach: 0.5, soot: 0.4}}
```

| Key | Default | Effect |
|---|---|---|
| `at` | the builder's, else `bottom` | the source: a face of the part's box in its own frame, as built (`bottom`, `top`, `north`, `south`, `east`, `west`: distance across the part), or a point `[x, y, z]` (distance every way) |
| `reach` | 0.35 | metres over which the temper colours fade out |
| `temper` | 1 | strength of the temper colours (0 = soot only) |
| `soot` | 0.8 | soot from halfway between the source and the part's top, darkest at the top, in upright streaks; top faces hold less (0.4 of it), so a lintel or cap keeps its shine |

`heat: true` takes the builder's hot spot: a `chimney` is hot at its foot and sooty at its
mouth; a `furnace_mouth` tempers its frame round the fire (reach 1.6 × the opening) and soots
its lintel; a `barrel` blues its muzzle with no soot. A face or a point alone (`heat: top`) sets
`at`. The tint is a copy of each material (`Heat/PART/MATERIAL`), as `wear` zones are, and goes
under the worn-edge highlight, so tempered and sooted parts keep their bright rims. The temper
colours are dark: on the brick kiln's iron mouths, lighter ones read lilac, not hot. Shown on the
brick kiln (its mouths and stack), checked in game beside the stone furnace.

### Frozen patch

With Space Age, a building that has `heating_energy` freezes on Aquilo when it gets no heat.
The game then stops it, resets its animation and draws `graphics_set.frozen_patch` over it.
Vanilla patches are partly transparent: snow on upward faces, hoarfrost specks on the sides,
icicles under rims, and the paint showing through everywhere else. `frozen:` adds such a patch
to any building spec (`frozen: true` takes the defaults):

```yaml
frozen: {snow: 0.65, frost: 0.3, icicles: 1, seed: 5}
```

| Key | Default | Effect |
|---|---|---|
| `snow` | 0.65 | share of upward faces open to the sky that hold snow, in crisp drifts |
| `frost` | 0.3 | hoarfrost specks on every other face |
| `icicles` | 1 | icicle density under rims where a downward face meets a side (0 = none) |
| `icicle_length` | 0.24 | average icicle length in metres; never longer than the room below |
| `max_icicles` | 900 | cap for large models |
| `shelter` | 0.6 | how much overhead cover keeps snow off (sky visibility from an AO probe) |
| `wilt` | 0.4 | leaves dull toward frost-bitten olive under the patch |
| `seed` | 1 | drift and icicle placement |
| `heating` | by size | the mod's `heating_energy`: 100kW for 3×3, 200kW for 5×5 as in vanilla |
| `debug` | none | `up`, `sky` or `frost`: write that factor to the cover pass to see it |

The rig renders the patch from the first frame in two sub-passes (`blender/frost.py`): the
frozen model, lit like the main sprite, and a coverage mask the packer uses as its alpha.
Snow and ice are tuned to vanilla's frozen refinery (solid snow around 0.67 brightness, never
clipping to white). The mod gets `heating_energy` (only when the game's `freezing` feature is
on: without Space Age the key is an error), `frozen_patch`, `reset_animation_when_frozen` and,
in `data-final-fixes.lua`, the frozen pipe covers Space Age gives the copied vanilla machine.

Moving water stops when the machine freezes. Pools stay and turn to cracked ice. A falling
sheet or jet (an effect taller than 0.3 m and than it is wide) leaves the render, and a fringe
of ice spikes hangs from its lip instead: the last water, frozen where it left the edge.
Foam, spray and glints (effects under 0.25 m) leave the render, and so do steam and mist.
Set `fa_frost` on an object of a hand-made model to `fall`, `splash` or `keep` to override.

Always-drawn effect layers (`ambient`) lose `constant_speed` on a frozen building, as in
vanilla: they follow the machine's clock, which stops and returns to the first frame when it
freezes, so leaves under the patch hold still where the patch drew them. The cost is that
they also hold still while the machine is idle.
`preview/NAME-frozen.png` shows the first frame without and with the patch. Check it in game
with `tools/ingame_shot.py MOD --planet aquilo`.

Materials freeze by role. Kit materials get theirs from their name; give a material of a
hand-made model the custom property `fa_frost` to choose: `surface` (default), `ice` (water),
`foliage` (leaves and moss) or `skip` (lamps, glass you want clear). Turrets and vehicles
have no frozen patch in the game, so the key only applies to buildings.

### Remnants (destroyed)

A destroyed building leaves a corpse: vanilla's `*-remnants`, a low heap of the building's own
recognisable pieces with a soft dark halo, on the ground for 15 minutes. A kit mod copies a
vanilla machine, so without this key its building leaves *that* machine's remnants.
`remnants:` renders the building's own corpse from the same model (`remnants: true` takes the
defaults):

```yaml
remnants: {seed: 3}
```

| Key | Default | Effect |
|---|---|---|
| `seed` | 1 | breaks, landing spots and marks |
| `stump` | 0.45 | metres of ground-standing masonry left standing, broken at the top |
| `pieces` | 1 | break density: more, smaller pieces above 1 |
| `spread` | -0.3 | tiles past the footprint edge pieces land (-1 to 3); settling carries them about 0.4 further |
| `tilt` | 1 | how far loose pieces lean off their broad side |
| `crumble` | 0.68 | share of the masonry above the stumps that crumbles away (kit masonry is solid) |
| `rubble` | 1 | chips of the model's own concrete and plate around the heap |
| `scorch` | 0.7 | soot, dust and rust over every surface, 0-1 |
| `char` | 0.8 | burnt foliage: darkening and the share of leaves burnt away, 0-1 |
| `blast` | 0.7 | soft dark halo with faint radial streaks around the heap, 0-1 |
| `stains` | 1 | wet stains where water stood, 0-1 |
| `frames` | 220 | rigid-body frames to settle the heap (0: the heap as placed, for inspection) |
| `height` | 2.5 | metres of heap the render canvas allows for |

`blender/wreck.py` builds the wreck before the remnants render (the render never saves, so the
.blend keeps the intact model). It gathers each part with the dressings attached to it, takes
all water out and breaks each part by class: masonry keeps a broken stump and a share of thick
broken slabs, shells and vessels split and crumple (tanks are crushed), lines snap along their
length, small machinery falls whole. Pieces fall away from a blast point, lie on their broad
side, land in the lowest of several nearby spots inside a rounded outline over the footprint,
and Bullet settles the heap. Pieces that slide well past the footprint are dropped: a corpse
stays off its neighbours. Broken faces are rough fracture surfaces. Everything is scorched:
warm umber soot over the whole surface (more on pale masonry), rust on metal, brown dust on
upward faces, charred and missing leaves; lamps go dark. The halo fades about a tenth of the
footprint past the heap, as vanilla's does. A seed gives the same heap on every run.

The packer bakes the shadow into the sprite as black at 0.38 opacity, as vanilla corpses have
it (their median east of the heap is 0.24-0.55; a half-opacity shadow read darker than the oil
refinery's in game), clears stray specks more than 2.5 tiles from the heap, and checks the result against
vanilla remnants: value p05 0.02-0.08, mean 0.25-0.34, p95
0.57-0.72, chroma 4.8-13.3, partly transparent share of visible pixels 0.35-0.61. Vanilla heaps
measure 0.9-1.0 of their footprint across. The mod gets a `corpse` prototype like vanilla's and
`e.corpse` pointing at it. Rebuild only the corpse with
`tools/kit.py render SPEC --configs remnants` (also `look` and `pack`); a 5×5 takes about a
minute and a half. `preview/NAME-remnants.png` shows it with the footprint, and
`preview/NAME-destroyed.png` beside the intact building. Check it in game with
`tools/ingame_shot.py MOD --destroyed --compare oil-refinery`: every building dies first and the
report flags one that leaves no corpse or a borrowed one.

Parts break by type. Override the class with the custom property `fa_wreck` on a part's empty
(or an object of a hand-made model): `masonry`, `shell`, `vessel`, `line`, `piece`, `attached`
(rides on what it is mounted on) or `remove`. On a material, `fa_wreck` sets its role: `water`
(taken out), `foliage` (charred), `masonry`, `metal` (the default, lamps included) or `skip`
(left as it is). Corpses
are wired for buildings only; a four-facing building gets one corpse, rendered from north.

### Variants

`extends: PATH` starts from another spec (relative to this file). The variant's own top-level
keys replace the base's, so a frozen or recoloured edition stays a few lines long and follows
later changes to its base. It must set its own `name`:

```yaml
extends: ../reedworks-v5/reedworks.yaml
name: fa-reedworks-frozen
title: Reedworks V (frozen)
frozen: {snow: .65, frost: .3, icicles: 1, seed: 5}
```

## Part library

Sizes are metres. Defaults are tuned to read at 64 px per tile; anything thinner than about 4 cm
disappears.

### Structure

| Type | Parameters (defaults) | Notes |
|---|---|---|
| `plinth` | `size` (footprint − 0.2), `height` 0.16, `paint` @deck, `trim` @trim, `bolts` true, `plates` 0, `corner` 0.3 | Base slab with rounded corners. `plates: 0.8` lays a tread-plate deck of 0.8 m plates. Keep it a little inside the footprint so the machinery, not a square slab, makes the outline. |
| `housing` | `size` [2, 2, 1.2], `paint` @paint, `frame` @frame, `roof_paint` @paint, `panels` riveted, `roof` lip, `louvres` [], `hatch`, `mask` false, `greebles` 0, `corner` 0.15, `corner_style` round, `batter` 0 | Machine body: skirt, seams, belt rail, rivets, roof plates. `corner` rounds the vertical corners (`corner_style: chamfer` cuts them at 45°, as on assembling machines; `corner: 0` gives a box with corner posts). `batter: m` leans the walls in by m at the top; parts mounted on a leaning wall move in and lean with it. `panels`: riveted / true / false. `roof`: lip / flat / none. `louvres: [{face, at: [u, h], size: [w, h]}]` (rounded vents). `mask: true` adds runtime-tint panels. `greebles: N` scatters N roof details at random angles. |
| `tank` | `radius` 0.7, `height` 1.6, `paint` @light, `bands` 3, `top` dome, `ladder` false, `axis` z | Upright tank. `top`: dome / flat. `axis: x` or `y` lays it on two saddles (`height` is then its length), domed at both ends: vanilla lays tanks across roofs and beside bodies. |
| `hopper` | `top` [1.4, 1.4], `bottom` [0.5, 0.5], `height` 0.9, `legs` 0.5, `paint` @frame, `load` @ore, `fill` 0.8, `chunks` 70, `heap` 0, `corner` 0.08 | Open bin on legs with rounded corners and a rolled rim. `legs: 0` gives a truck bed; `load: null` leaves it empty. `chunks`: rounded lumps per m² on the load. `heap: h` piles the load into a mound h m high. |
| `chimney` | `radius` 0.22, `height` 2, `paint` @frame, `bands` 3, `cap` true, `glow` false | Its top is reported as a smoke point. |
| `terrace` | `size: [w,d,h]`, `corner` .16, `paint` concrete, `wet` true, `seed` 14, `rear_inset: [west,east]` default [0,0] | Chamfered formwork with tie holes and seepage. Use `finish: limestone` with concrete for light aggregate and roof seams. [Taper the rear](REFERENCE.md#broad-overhangs-and-reflective-metal) for a broad cantilever. |
| `pressure_vessel` | `radius`, `height`, `paint` pipe | Dished head, straps, neck and enamel dial facing local south. |
| `catwalk` | `size: [w,d]` at least .4 per side, `rails: [south,east]` | Grate and toe plates. Mount equipment on the .12 m deck. Pass an empty list for no railing. |
| `kiosk` | `size: [w,d,h]`, `paint` steel, `vent` false | Corrugated service enclosure. The optional raised grate occupies the right of the roof. |
| `handwheel` | `radius` .18, `height` .28, `paint` red | Horizontal valve wheel with spindle. |
| `sight_pipe` | `radius` .21, `length` 1 (minimum .5), `fluid` clear / raw / oil | Local Y tube with two flanges and a fixed colour strip. Keep a separate grid port. Check that the cover leaves the glass visible. |
| `climber` | `width`, `drop` .83, `seed` 1 | Moss mat and rooted ivy on a south edge. Use `playback: ambient` for a gentle breeze. |
| `fern` | `radius` .37, `fronds` 10 (minimum 3), `leaf` divided or strap, `seed` 1 | Arching leaves with stationary roots. Use ambient playback for wind. |
| `moss` | `size: [w,d]`, `seed` 1 | Static cushions along a damp seam. Pair with [local wear](REFERENCE.md#placing-wear-and-vegetation-from-a-reference) on the host. |
| `solar` | `size: [w,d]` | Tilted six-by-four cell rack. Rotate on a roof. Decorative only. |
| `garden` | `width`, `drop` .7, `size` 1, `seed` 1 | Rooted fronds, moss, trailing ivy. Use `drop: 0` for roof beds and [ambient playback](REFERENCE.md#reusing-the-reedworks-ii-parts) for wind. Leave room around edges for the leaves. |
| `cistern` | `size: [w,d]`, `raw` false, `surface` (none, `glints` or `physical`) | Animated surface 0.19 m above bed. Select raw for olive settling water. [`surface: physical`](#physical-water) adds `chop` .012, `wind` .6 rad, `seed` 17. |
| `cascade` | `width`, `into`, `offset`, `recess` as for spillway, `surface` | Animated sheet, aerated impact and travelling wake. Target a cistern or basin with a south-facing drop. With `surface: physical`, a streaked transmissive sheet and foam drawn at the impact. |
| `mist` | `height`, `density` .72 (0 exclusive to 2 inclusive), `width` .73, `wind` [.37,0], `profile` puffs / plume | Local XY drift in metres over the rise. A working plume gets its own softened layer. |
| `worklight` | `height` .44 (min .24), `reach` .18 (min .1), `watts` 1.2, `color` amber / warm / cool | Single-facing buildings. Arm extends toward local −Y. Reflected light fades out when production stops. |
| `steam` | `height` required | Mount on a chimney top. Translucent wisps rise and drift east. |
| `planter` | `width` 1, `drop` 0.65, `seed` 0 | Place on a south roof edge. Rosettes sway at their stems and ivy hangs below the anchor. |
| `basin` | `size: [width, depth]` required, `surface` | Open concrete pool. Water level is 0.19 m above its base. `surface: physical` and `raw` as for a cistern. |
| `spillway` | `width` required, `into` basin ID, `offset` 0, `recess` 0.22 | Mount on a wall block's top. Offset moves the lip east, recess lowers it from the roof. The compiler checks landing in an earlier basin. For manual placement omit `into`, specify `height` and put the origin directly below the lip at water level. `surface: physical` replaces the jets with one sheet, as on a cascade. |
| `pipe` | `path`, `radius` 0.25, `paint` pipe, `flanges` true, `bend` 2.5 × radius, `unions` [], `collars` true | Set `collars` to false or a list of [bend ends](REFERENCE.md#fine-detail-at-gameplay-zoom) while retaining end flanges. Use [bolted unions](REFERENCE.md#service-lights-pipe-routes-and-mist) between bends. See [pipe sizes](STYLE_GUIDE.md#pipes-measured). |
| `port` | `side` south, `offset` 0, `length` 0.85, `height` 0.33, `radius` 0.315 | A fluid connection mouth: a short plain pipe in the game's colour, from the edge of the tile square inwards. Stand a body over its inner end. `offset` is the tile position along the side. Placed by `side`/`offset`, not `on`; use with `layout: tiles` ([Pipes](STYLE_GUIDE.md#pipes-measured)). It stands south of where it shows, so it casts nothing in the shadow layer (its shadow would fall past the tile edge, where vanilla's end); it keeps its contact AO. |
| `beam` | `from`, `to`, `size` 0.12 | Strut between two points. |
| `cable` | `path`, `radius` 0.025, `paint` rubber, `shape` drape, `slack` 0.04, `pin` all, `stiffness` 0.3 | Hangs through its points as a smooth tube, clear of other parts ([Draped cables and belts](#draped-cables-and-belts)). |
| `ammo_belt` | `path`, `radius` 0.022 (case), `length` 0.11, `pitch` 0.055, `paint` brass, `tip` copper#8c5434, `link` @frame, `belt` links, `strap` #4b3423 (canvas #69643f), `jitter` 1, `twist` 0, `shape` drape, `slack` 0.04, `pin` all, `stiffness` 0.5 | Cartridges along the draped belt, each on the belt's frame there: a case in seeded tones of `paint` (polished, dull, tarnished) and a darker bullet (`tip`), over a dark link strip. `belt: webbing` holds them in narrow loops of a dark leather strap (`strap` colour) with a slight waxed sheen, worn paler at its edges and where it bends, brass showing either side of each loop: its brown matches the gun turret's belt (hue 70, chroma 18 against 14), closer than bare links (78, 28). `belt: canvas` is matte olive cotton webbing, frayed paler at the edges and dirty in its folds; on the autocannon it read olive and merged with the green ammo drum. `jitter` scales the per-round variation in tone, spacing and angle (0: identical rounds). The gun turret gets most of its strong colour from one. |
| `louvre` | `size` [0.8, 0.5], `slats` 5 | Wall vent; mount it on a wall. |
| `motor` | `radius` 0.28, `length` 0.75, `paint` green | Electric motor lying along x; `rot: 90` turns it. |
| `ladder` | `height` 1.2, `width` 0.34 | Mount it on a wall. |
| `railing` | `length` 1.5, `height` 0.4, `posts` 4, `paint` @trim | |
| `valve` | `radius` 0.14, `paint` @accent | Hand wheel on a stem. |
| `lamp` | `color` green, `size` 0.16 | Status light: off in the main sprite, lit in the glow layer. Colours: green, orange, blue, red. |
| `furnace_mouth` | `size` [0.7, 0.5], `color` orange | Wall opening with embers in the glow layer. On a single-facing building with a loop, flames rise and flicker over them in an animated glow layer (`fire`, `blender/fakit/fire.py`) that loops seamlessly. Keep the opening about 0.3 m or wider, or the flame is a few pixels. With four facings the embers stay steady. |
| `mask_panel` | `size` [0.8, 0.5] | Panel that takes the runtime (player) tint. |
| `greebles` | `area` [1, 1], `count` 6, `seed` 1 | Small boxes, pipe stubs, junction boxes and valves on a surface. |

#### Physical water

`surface: physical` on a `cistern`, `basin`, `cascade` or `spillway` opts in to water built in
`blender/fakit/water.py`. Without it a part keeps its painted water, so older specs look as they
did. The water is transmissive (IOR 1.33) over a pebbled sediment bed 15 cm down and absorbs
with depth. Its roughness of .35 stands for ripples smaller than a pixel (Cox and Munk's slopes
for a light breeze). `raw: true` gives turbid olive water, its hue near vanilla's `water-green`,
with a drifting scum that, like an oil slick, calms the ripples under it. Shadow rays pass the
surface, so the sun lights the bed as refracted light would (no caustics). A falling sheet
scatters light from the lip on, as the bubbles a sluice entrains do, so its top reads as water
rather than clear glass over the recess behind it.

Still water moves like vanilla's ([measured](STYLE_GUIDE.md#water-measured)): cat's paws,
patches about .4 m across where gusts roughen the surface, come and go in place, and nothing
crosses the pool. Waves short enough to see would have to travel about a metre a second to
close a 2 s loop, so the mesh carries only a long, low swell.

Everything loops on the spec's `loop`:

* Waves are Geometry Nodes on the frame: a seeded Gerstner sum whose angular frequencies are
  whole multiples of 2π per loop, with wavenumbers from the finite-depth dispersion relation.
  No component makes more than `loop / 4` cycles, so no crest moves over a quarter wavelength a
  frame. Horizontal (choppy) displacement sharpens crests, and a `foam` attribute from the
  Jacobian marks where they fold. By default the pool carries the two slowest harmonics, a
  swell too gentle to see from above. `chop` sets the slope (.012 by default; .055 gives the
  quicker, glittering chop of the first physical water), `wind` the direction in radians.
* A fall with `into` adds rings that spread from where it lands, on the third and fourth
  harmonics: long and low, they rock the view of the bed near the impact. A `working` fall
  into an `ambient` pool puts them on a patch of the pool in the fall's own layer: the patch
  carries the pool's waves plus the rings, out to where the rings fade under 2% of their
  height, and covers the pool while the machine works. Otherwise (other layers, or with
  `frozen`, which takes the ambient layer off the constant clock) they go in the pool's own
  waves.
* Still water's cat's paws evolve by running time around a small circle in 4D noise space, so
  they change in place and never play backwards. A fall's streaks (.35 m/s) and its foam
  (.12 m/s) flow downstream as two scrolling copies of a noise, each fading out while the other
  fades in, twice per loop: slower than the water would fall, so no streak jumps pixels.

When the machine stops, the sheet, its foam and the rings fade out with the working layer, and
the pool keeps its wind waves in the ambient layer.

### Generic blocks

For shapes the library has no part for. They still get bevels and weathered materials.

| Type | Parameters (defaults) |
|---|---|
| `box` | `size` [1, 1, 0.5], `paint` @paint, `bevel` 0.02, `corner` 0, `batter` 0 (as for `housing`) |
| `cylinder` | `radius` 0.3, `height` 0.6, `axis` z (x or y lies it down), `paint` @paint, `top_radius` (cone), `bands` 0, `rims` false, `bolts` 0, `ribs` 0 (upright only), `top` flat, `band_paint` @metal |

Round bodies read less boxy than housings and catch the sun the way vanilla's drums and turret
bodies do. `bands: N` adds raised rings, `rims: true` adds lips at both ends, and `bolts: N` puts a
bolt ring on the top rim. `top: dome` (upright cylinders only) adds a shallow cone whose slope
catches a sun highlight. The autocannon turret's head is a banded, domed cylinder.
| `frustum` | `top` [0.8, 0.8], `bottom` [1, 1], `height` 0.4, `paint` @paint |
| `mesh` | `file`, `size` 1, `fit` height, `paint` @metal, `orient` [0, 0, 0], `weld` 0.002, `smooth` 30 |

`mesh` imports a `.glb`/`.gltf`/`.obj`/`.stl`/`.ply`/`.fbx` file (path relative to the spec). It
drops the file's own textures and applies the kit material (the weathering is procedural, so no
UVs are needed). `orient` rotates it in degrees. `fit` is `height`, `width` (larger footprint side)
or `box` (`size: [w, d, h]`). `spin: {axis, turns, symmetry, pivot}` animates it; `pivot: center` (or a point `[x, y, z]`)
spins about the middle of the mesh, as a wheel standing on its edge needs, instead of its foot. Image-to-3D models such
as **TRELLIS** or **Hunyuan3D** produce usable parts this way: generate **one part per mesh** (a
crusher head, a bin, a pump), not the whole building, and assemble them with kit parts.
`python tools/mesh_from_image.py PICTURE --out meshes/PART.glb` makes one with Hunyuan3D-2 on a
local ComfyUI (`--comfy` or `FA_COMFY_URL`). It cuts the part out (`--crop` takes it from a
concept), drops floating specks, decimates to `--faces` (40000, about 1 MB), turns the picture's
front south (-y), scales the largest side to 1 and prints the line to paste. A part drawn from a
3/4 view comes out squared up, its nearest face south: `orient` in 90 degree steps shows another.
Given the raw GLB it keeps in `build/meshes/`, it cleans again without the GPU.

### Turrets and vehicles

| Type | Parameters (defaults) | Notes |
|---|---|---|
| `pedestal` | `radius` 0.75, `height` 0.45, `paint` @frame, `trim` @trim, `legs` 4, `gear_ring` true | Turret base: round footing, splayed legs to round feet and a toothed slewing ring, as vanilla's turrets stand. `legs: 0` gives an octagonal slab; `gear_ring: false` a plain ring. Give turret base parts `base: true`. |
| `barrel` | `length` 1, `radius` 0.07, `jacket` 0.11, `muzzle` true | Points to the part's front: mount it on a north face to aim north. |
| `wheel` | `radius` 0.32, `width` 0.24, `bolts` 6 | Stands on the ground, axle along x. Staggered tread blocks. |

### Moving parts

#### Rotary equipment and organic material

These independent building parts are used together in [Composter V2](../examples/composter-v2/composter.yaml).
Dimensions are metres. Each part can also be used on its own.

| Part | Options and defaults | Placement and motion |
|---|---|---|
| `rotary_drum` | `radius: 1`, `length: 2.84`, `sectors: 8`, `teeth: 48`, `turns: -0.125`, `paint: "@paint"` | Runs along local Y, axle at Z = radius. Three overlapping courses, the two inner straps and their bolts turn with the toothed rim. Set `rotating_straps: false` for the fixed V2 straps. Stationary bearing hoops support localized wear on `hoop`, `lip` and `bolt`. |
| `chipper` | `size: [1.6,1.5,1]`, `sticks: 12`, `seed: 1`, `turns: 0.5`, `paint: "@paint"` | Open hopper with a rear grate, split timber and a front roller. Leave a sight line to the blades across the shaft. |
| `mulch_heap` | `size: [1.3,0.9,0.38]`, `clods: 175`, `seed: 1` | Static loose material. Set the bottom slightly below the rim of an empty hopper with `load: null`. Leave space for the irregular edge. |
| `granular_fall` | `width: 0.7`, `height: 0.65`, `reach: 0.48`, `cycles: 3`, `count: 46`, `seed: 1` | Emits at local [0, 0, height] and lands near [0, -reach, 0]. Use `playback: working` to hide the flow when starved. Choose a positive integer number of cycles per loop. |

Set `finish: rust_orange` on a `rotary_drum` for orange oxide, exposed steel and
circumferential scratches. The default `steel` finish preserves the original grey
plates. The `paint` option still controls the outer hoops. Each course uses a
different wear pattern in local coordinates so the finish turns with the plates.

On a `chipper`, `shake` controls feed vibration in metres (0–0.04, default 0).
Try `shake: 0.021` at 64 px/tile. The feed throat rocks around the fixed shaft
and each stick lifts, settles and tilts at a seeded phase. Use at least 24 frames
to show the four lateral oscillations and three hops per loop. Keep the chipper
in the main animation so it remains visible when idle.
See [Composter V3](../examples/composter-v3/composter.yaml) for both settings.

Choose at least four drum sectors and a tooth count divisible by the sector count,
with at least two teeth per sector. One sector per loop gives an exact repeat.
For a six-sector drum use 36 teeth and `turns: -0.16666666666666666`.
An optional kit flywheel with a matching spoke count uses the opposite sign for
`turns` because the flywheel builder reverses its spin. The chipper repeats every
sixth of a turn. Keep bolt heads and blades large enough to resolve at gameplay zoom.

| Type | Parameters (defaults) | Motion |
|---|---|---|
| `fan` | `radius` 0.45, `blades` 6, `turns` 0.5 | Rotor spins in a shroud. Mount it on a top face. |
| `flywheel` | `radius` 0.7, `spokes` 6, `turns` 1, `stand` true, `crank` 0 | Spoked wheel facing south. `crank: r` adds a crank pin. |
| `gears` | `teeth` [24, 12], `module` 0.06, `turns` 0.25, `spokes` 4, `angle` 0, `plate` true | Meshing train facing south. The teeth are phased so they mesh, and each gear turns by the tooth ratio. |
| `crank_press` | `radius` 0.42, `stroke` 0.3, `rod` 0.9, `ram` [0.5, 0.35, 0.3], `height` 2, `width` 1.2, `turns` 1 | Crank wheel, connecting rod and ram with exact crank-slider kinematics. |
| `piston` | `radius` 0.14, `length` 0.8, `stroke` 0.25, `cycles` 1, `phase` 0 | Rod extends and returns. |
| `conveyor` | `length` 2, `width` 0.55, `height` 0.3, `spacing` 0.25, `pitches` (all), `load` @ore | Belt along x carrying ore. Each segment wraps around. |
| `rocker` | `length` 1, `angle` 18, `cycles` 1, `phase` 0 | Walking beam rocking about y. |

`driven_by: ID` (or `{part: ID, index: k, ratio: r}`) sets this part's `turns` from another
spinning part, so a drive train stays in step.

**Loops always close.** Every moving object is keyframed on every frame from exact formulas, and
the compiler checks the result:

* a spin closes when `turns × symmetry` is a whole number (6 blades: 1/6 turn is enough);
* a spin that moves **≥ 0.5** of its symmetry period per frame strobes or looks reversed, so it
  is an error; above 0.25 it is a warning. Small gears hit this first: lower `turns` or raise
  `loop`;
* keyed paths (press, piston, belt) must end where they start.

## Validation (build report)

`kit.py build` prints, and writes to `build/NAME.report.json`:

* **errors** (the build stops unless you pass `--force`): parts outside the footprint, parts that
  float (touching neither the ground nor another part), loops that don't close or strobe;
* **warnings**: parts on a north wall (hidden from the camera), spinning parts seen edge-on, no
  lamp, no mask;
* **style warnings** for buildings ([style_checks.py](../tools/style_checks.py)): looks rejected in
  review, with limits measured on the accepted buildings. `fluid_boxes: keep` without
  `directions: 4` or `layout: tiles`; ports that don't match the pipe connections of
  `prototype.copy` (read from the game's data when it is installed; the message gives the port
  line to add); a port with nothing standing over its inner end; more than 30% of the footprint
  with nothing at least 0.45 m tall over it (accepted buildings: 16-24%); more than three large
  square-cornered boxes (`box` defaults to square corners). They are heuristics: leave one
  standing when the design calls for it;
* the motion table, object count per tile, height, canvas, smoke points and part boxes (use the
  boxes to place things precisely).

## Kinds and what gets rendered

| Kind | Renders | Mod (`kit.py mod`) |
|---|---|---|
| building | `base` (still), `anim` (moving parts, loop), `shadow`, `glow`, `mask` | copy of `prototype.copy` (default assembling-machine-2) with `graphics_set`; `prototype.crafting_categories`, `crafting_speed`. A mining drill, storage tank, lab, beacon, solar panel, accumulator or container gets its own picture fields, and the stats `kit.py new` lists under `prototype` (`mining_speed`, `researching_speed`, `module_slots`...) |
| turret | head: `main`, `shadow`, `mask` in N directions. `-pedestal`: still `base`, `shadow` from the `base: true` parts | copy of `prototype.copy` (default gun-turret; `kit.py new` also starts an `electric-turret`): pedestal in `base_visualisation`, head in every turret state, every stat kept |
| vehicle | `main`, `shadow`, `glow`, `mask` in N directions | copy of `prototype.copy` (default car; `car/tank` too) with `animation`, every stat kept, collision box included; no `turret_animation` |

`kit.py pack` runs the packer with stand-ins for Wube's paint-over (FFF-146), set by kind:

| Option | What it does | building | turret | vehicle |
|---|---|---|---|---|
| `cavity` | Multiply where the form is darker than its surroundings (crevices, gaps behind parts, shaded sides) | 0.6 | 0.8 | 0.45 |
| `edges` | Screen where the form is lighter than its surroundings (sunlit rims and edges) | 0.25 | 0.5 | 0.45 |
| `contrast_radius` | scale of those two masks, in px | 3 | 3 | 3 |
| `clarity` | local contrast at about 6 px | 0.05 | 0.3 | 0.15 |
| `highlights` | Screen pass on bright pixels where the form peaks (the paint-over's highlight strokes) | 1.0 | 1.1 | 1.2 |
| `sharpen` | 1 px unsharp mask | 0 | 0 | 0 |
| `vapor_glow` | [Cool light scattered by working plumes](REFERENCE.md#hammered-metal-and-lit-mist), 0–1 | 0 | — | — |
| `masks` | where `cavity`, `edges` and `highlights` look: `auto` (the render's form passes when it has them), `image` (the image's brightness), `passes` (error without them) | auto | auto | auto |

The masks follow the model's form passes ([WORKFLOW.md](WORKFLOW.md#5-pack)): a crevice
darkens whatever its paint, and a rust patch on a flat plate doesn't. With `masks: image`, or a
render without form passes, `kit.py` uses the defaults tuned on the image's brightness instead:
cavity 0.84 / 1.0 / 0.6, edges 0.14 / 0.5 / 0.3 and highlights 0.78 / 0.9 / 0.9 (building /
turret / vehicle), clarity as above. Specs packed before form passes pin `masks: image`, so
their look stays as accepted.

They match vanilla's measured pixel feel ([STYLE_GUIDE.md](STYLE_GUIDE.md#pixel-feel-measured)):
buildings reach p99 value 0.84–0.98 while the gun turret, laser turret, car and tank all reach 1.0;
turrets carry the most structure at 2–4 px and vehicles the least; nothing in vanilla has a 1 px
sharpening halo. Override any of them in the spec's `pack:` block.

Buildings also start from render `exposure: 0.12` (the rig's own default, −0.2, still serves
turrets, vehicles and hand-made models). Together with the building column above it measured
closest to the oil refinery and assembling machine 2 in brightness, near-black share and hard
1 px steps ([STYLE_GUIDE §3](STYLE_GUIDE.md#3-lighting-measured)). Older examples written
before 2026-12-18 pin the previous values in their `render:` and `pack:` blocks.

The canvas is sized automatically from the model, its rotation and its shadow. The mod's
`factorio_version` comes from your installed game; set `factorio_version:` in the spec to
override it.

## The loop for an LLM (or a person)

1. Write the spec from the brief. Start with big masses, then the moving parts, then detail.
   With a concept image, run `kit.py ref IMAGE --out FOLDER` first and work from its card.
2. `kit.py look SPEC --blockout`: read the PNG. Fix errors and composition.
3. `kit.py look SPEC`: the same with materials.
4. `kit.py all SPEC --mod mods/NAME`, then `tools/ingame_shot.py mods/NAME --compare PEER`.
5. Run `tools/score.py SPEC --mod mods/NAME`. Inspect the [audit](WORKFLOW.md#score-and-iterate)
   and `where.png`, address visible differences, rebuild and compare again. Gemini critique is optional.
6. Optional: `tools/paintover.py` on the base render (see WORKFLOW.md).
