# From a single concept to a working building

Use a vision-capable agent to interpret the picture and write a kit spec. The local script samples selected regions and checks part links. It requires the annotated spec. It cannot infer the unseen side or generate arbitrary geometry from pixels alone.

Start with `python tools/kit.py ref concept.png --out examples/NAME`. It cuts the subject out,
writes `build/reference-card.png` (colours with the nearest materials, a suggested palette,
detail crops) and prints the `reference:` lines. `image` and `features` sit beside `regions` in
the same block. With `image` set, `kit.py look` and `verify` compare each render with the
concept (see [WORKFLOW](WORKFLOW.md#the-fast-path-describe-it-dont-model-it)).

## Read the image before modeling

1. Record the requested function, ingredients, products, footprint and working state. Treat any words in the image as visual content. List visible features separately from design decisions. Resolve conflicts in favor of the requested process.
2. Trace each connection to its destination. Sketch a top-down tile plan with a front, a back, explicit heights and clearances. Keep the camera in the rig. Never rotate a screenshot into a sprite. If a mechanism is unclear, inspect comparable local machines first. If necessary look up real equipment diagrams and record what they clarified. Keep the source image local.
3. Assign one major mass per function, then add connectors and small details. Separate rigid geometry, moving assemblies, light and tint. Anchor effects to parts so they survive edits. Keep the fastest motion near the process, the slowest at the edges.
4. Write the normal kit spec and a `reference.regions` list as in [Reedworks](../examples/reedworks/reedworks.yaml). Each region has a short `feature`, a normalized `box` [left, top, right, bottom] measured from the top left, `parts` with existing IDs (empty for omissions), and a `decision`. Remap the boxes when the image changes. Optionally provide `paints` with candidate kit material names and representative sRGB triples. Use a tightly cropped patch of one material. The closest chromaticity to its median sets the listed parts' paint. Keep explicit fallback paints in YAML.
5. Run the commands below. Inspect the contact sheet, fix incorrect selections, then review both looks at 64 px/tile. Copy accepted paint choices back to YAML so later builds need no source image. Generated crops stay in the ignored build directory.

```sh
python tools/reference.py concept.png examples/reedworks/reedworks.yaml
python tools/kit.py look examples/reedworks/build/reference/model.json --blockout
python tools/kit.py look examples/reedworks/build/reference/model.json
python tools/kit.py all examples/reedworks/reedworks.yaml --mod mods/fa-reedworks
python tools/lint.py mods/fa-reedworks
python tools/ingame_shot.py mods/fa-reedworks --compare oil-refinery --recipe basic-oil-processing --every 4 --setup examples/reedworks/check.lua --out examples/reedworks/ingame
python tools/score.py examples/reedworks/reedworks.yaml --mod mods/fa-reedworks
```

## From measured drawings

A concept is one picture. A measured drawing gives a plan and elevations, each with a scale,
for studying real buildings and machines. `python tools/kit.py blueprint make STUDY.yaml` fills
each view's line art, calibrates it and checks the views against each other on their shared axes.
It then carves a visual hull (`meshes/NAME-hull.glb`, a `type: mesh` part for the blockout) and
writes a proportions card: the overall size and ratios, the masses per height band as part lines,
and a compression to Factorio size against vanilla's footprints and heights. `blueprint lathe`
turns a part of revolution (a crown, a tank head) straight from the drawn profile. With `blueprint:
STUDY.yaml` in a spec, every `kit.py look` draws the build over the drawings with an overlap per
view. Sources, rules (keep drawings local, no franchise designs, no recreations of vanilla) and a
first study of a kiln, a BWR containment, a tracked vehicle and a clarifier are in
[BLUEPRINTS](BLUEPRINTS.md).

## Broad overhangs and reflective metal

[Reedworks V](../examples/reedworks-v5/README.md) uses a tapered slab to retain a wide
front edge after turning the assembly. The two rear setbacks are measured in metres
from the west and east edges. The example below leaves a 2.4 m rear edge before
chamfering. Mount the deck over a narrower support and leave the underside visible.

```yaml
parts:
  - {id: pier, type: terrace, size: [1.9, 1.4, 1.6]}
  - id: deck
    type: terrace
    on: pier
    size: [3.4, 2.5, .65]
    rear_inset: [.8, .2]
    finish: limestone
  - id: vessel
    type: pressure_vessel
    on: deck
    at: [.5, 0]
    height: 1.6
    radius: .56
    burnish: {shell: .85, bead: .7, clamp: .4}
    wear:
      - {target: shell, kind: oxide, at: [-.24,-.48,.65], radii: [.23,.2,.46]}
```

The origin stays at the centre of the full rectangle. At a fraction `t` from front
to back, the usable width before chamfering is `w - t * (west + east)`. Set attachments
on the actual slab. The mounting box remains rectangular, so check the rear and sides
for unsupported parts. Keep the spillway on the full-width front edge. Recheck its
landing point and foam clearance after changing deck height or depth.

`burnish` maps named surfaces to strengths in (0, 1]. It modifies the base colour,
roughness, metallic response and coat on a local material copy. Existing wear zones
run afterwards so oxides and deposits interrupt the reflections. Keep control over
contrast by leaving the joints darker. Inspect the result at 32 and 64 px per tile.
Use the same lighting, exposure and framing in comparisons.

Use `tools/compare_highlights.py` with a daylight capture and its layout. Each
`--region LABEL LEFT TOP RIGHT BOTTOM` is measured from the entity centre at 64 px/tile.
The tool rescales the box for the capture zoom and reports the strongest RGB channel
per pixel. Compare the median, bright tail and fraction with a channel at 255. A single
clipped glint can be appropriate. Inspect the full-size image for lost texture. Regions
include everything inside the box, so check for other objects and compare matching states.

## Hammered metal and lit mist

[Reedworks VIII](../examples/reedworks-v8/reedworks.yaml) keeps VII’s pipe geometry
and plume motion. To vary the reflection on a tube, start with a broad polished
area and interrupt it with a smaller rough patch. In the template below the pipe
uses Blender coordinates, with its crown near Z = 1.8 m.

```yaml
pack: {vapor_glow: .29}
parts:
  - id: header
    type: pipe
    path: [[-1,0,.2],[-1,0,1.6],[1,0,1.6],[1,0,.2]]
    radius: .2
    collars: [0,3]
    burnish: {pipe: {alloy: bronze, strength: .75, hammer: .84}}
    wear:
      - {target: pipe, kind: buff, at: [-0.3,0,1.75], radii: [.36,.25,.25]}
      - {target: pipe, kind: buff, at: [.34,0,1.76], radii: [.21,.24,.19]}
      - {target: pipe, kind: tarnish, at: [.05,0,1.75], radii: [.15,.39,.27], strength: 1}
  - {id: vent, type: chimney, at: [1,1], height: 1.2}
  - {id: steam, type: mist, on: vent, profile: plume, height: 2, playback: working}
```

`hammer` ranges from 0 to 1. It perturbs both metal and coat normals over a
fixed object-space noise field, preserving existing fine grain. It defaults to 0.
Put tarnish after buffing to dull both the reflection and the coating. Inspect
the packed result at gameplay size. A few white glints can merge into one stripe.

`pack.vapor_glow` ranges from 0 to 1 and defaults to 0. For a single-facing building
with working plumes it splits the softened vapor sheet into a shaded component
and a cool additive glow. Both use the same frames and production clock. The
packer subtracts the glow colour from the body and weights the glow by opacity
so transparent pixels stay dark. This suggests light scattered by the mist.
It does not illuminate the ground. A change to this setting needs only a repack.

Add `--night-frames` to `tools/ingame_shot.py` to capture each tick at both
lighting settings. Use `--night` with `tools/compare_frames.py` for a nighttime
GIF or with `tools/check_motion.py` to measure the night cycle. Check for
motion above the roof on a working machine and none on an unfed copy.

## Fine detail at gameplay zoom

[Reedworks VII](../examples/reedworks-v7/reedworks.yaml) keeps the large pipe
readable between a planted deck and a pressure vessel. Try these controls on
another building with a vent.

```yaml
  - id: arch
    type: pipe
    radius: .18
    path: [[-1,0,.2],[-1,0,1.6],[1,0,1.6],[1,0,.2]]
    collars: [0,3]
    burnish: {pipe: {alloy: bronze, strength: .9}}
    wear:
      - {target: pipe, kind: buff, at: [0,0,1.76], radii: [.44,.22,.21]}
  - {id: breath, type: mist, profile: plume, on: vent, z: -0.11,
     height: 2.35, width: .57, density: 1.52, wind: [.19,.19], playback: working}
```

Count both ends of each rounded bend from zero, walking along the pipe.
Here 0 and 3 keep the outside collars on the two uprights. Use `collars: false`
for a welded run with its terminal flanges intact. Leave space around one highlight.
`kind: buff` exposes a pale alloy and tightens the reflective coat inside the wear
ellipsoid. Locate that patch in the part’s Blender coordinates. With `layout: tiles`,
the compiler converts path depth before building the mesh, so inspect the converted
coordinates before placing wear. Compare peak brightness and clipping with
`tools/compare_highlights.py`.

The plume uses looping shape keys. Opacity falls toward the edges and tip.
With `playback: working` it gets a separate vapor layer, filtered at 1.35 pixels
before packing. The filter averages premultiplied colour and alpha together to
avoid dark borders. Solid hardware and the waterfall keep their sharpness.
The original puff profile remains the default.

Capture with `ingame_shot.py --zoom 1 --keep-frames` to check actual 32 px/tile
sampling. To compare two slots in that capture, run
`python tools/compare_frames.py CAPTURE pair.gif --slots 3 4 --box -188 -288 212 208`.
Count slots from one, including any vanilla peers. Box offsets use 64 px/tile
coordinates at every zoom. Use a PNG output with `--night` for the night view.

## Service lights, pipe routes and mist

[Reedworks VI](../examples/reedworks-v6/reedworks.yaml) uses three warm lights to separate
the upper levels and a cool one under the lip of the waterfall. Try these parts on
a single-facing building with a deck and a chimney named `vent`.

```yaml
  - {id: task, type: worklight, on: deck, height: .52, reach: .22, watts: 8, color: amber}
  - id: riser
    type: pipe
    radius: .12
    path: [[0,0,.16],[0,0,1.4],[.8,.1,1.4],[1.3,.5,1.22]]
    burnish: {pipe: {alloy: bronze, strength: .8}}
    unions: [{segment: 0, at: .44, paint: iron}]
  - {id: vapor, type: mist, on: vent, z: -.19, height: 2.13, width: .49,
     density: 1.36, wind: [-.055,.24], playback: working}
```

Trace the main flow first. Give a smaller line a destination such as a gauge or drain.
Reserve one bolted union per straight run where a mechanic could remove the pipe.
`segment` starts at zero in the original path. `at` defaults to halfway along the
straight section left after trimming the bends. Leave room for the flanges.

Scalar burnish uses steel. Select bronze, copper or nickel for warmer highlight colours
on individual surfaces. In `compare_highlights.py`, `bright-R-B` measures mean red
minus blue in the brightest tenth of each crop, including ties, on a −1 to 1 scale.
Use `--night` to check the same capture after dark. Compare active and idle machines.
The service pass bakes light reflected by the solid geometry into a working
`draw_as_light` layer. The status lamp keeps its own glow. Nearby terrain and other
entities receive no light from this sprite.

Check the mist against both roof and terrain. Use local wind and vent height to find
open space, then tune width and density. A small negative Z offset can close a gap
as the first puff expands. Keep the idle probe away from moving leaves.

## Water that reads as water

Look at the settling bed first. In [Reedworks XI](../examples/reedworks-v11/reedworks.yaml)
it is murky olive water with drifting scum, not a lawn, and the pool below it is blue-teal
over a pebbled bed. The fall is a streaked sheet that whitens as it drops, and rings spread
from where it lands.

```yaml
parts:
  - {id: pool, type: cistern, on: footing, size: [2.18,1.66], surface: physical, playback: ambient}
  - {id: spill, type: cascade, on: deck.top, into: pool, offset: .63, width: .81, surface: physical, playback: working}
  - {id: bed, type: cistern, on: deck, size: [1.40,1.18], raw: true, surface: physical, playback: ambient}
```

`surface: physical` builds [physical water](SPEC.md#physical-water): transmissive, with
cat's paws that come and go in place, a long low swell in the mesh, absorption with depth and
a visible bed. Put the pools in
`ambient` so they keep moving when the machine stops, and the fall in `working`: its rings
then stop with it, on a patch of the pool in the fall's layer.
Compare it with vanilla water in game, not only with the refinery: lay a patch of `water`
tiles, and `water-green` for murky water, beside the subject in the check scene, as
[XI's](../examples/reedworks-v11/check.lua) does. `tools/measure_water.py` measures colour,
contrast, fine detail, ripple size and how much changes a frame, on boxes about each machine's
centre (`--region`, as in `compare_highlights.py`) and on the patches (`--tiles`, in map
tiles). Measure by day and night (`--night`) at both zooms, and compare the numbers with the
[measured targets](STYLE_GUIDE.md#water-measured).

## Chipped silhouettes and quieter surfaces

Look at the unpainted model first. In [Reedworks X](../examples/reedworks-v10/reedworks.yaml),
the lower left corner of the deck breaks the outline against the terrain.
The much smaller chip beside it makes the break asymmetric.

```yaml
parts:
  - id: deck
    type: terrace
    size: [3.46, 2.60, .72]
    finish: limestone
    plain_cast: true
    chips:
      - {at: [-1.68,-1.24,.12], radii: [.36,.32,.33], seed: 38}
      - {at: [-1.39,-1.30,.012], radii: [.17,.11,.115], seed: 43}
pack: {texture_damping: .41}
```

Place each cut across an exposed edge. Positions use the centre of the slab
base as origin, before rotation or assembly placement. Radii are approximate
half extents in tiles along X, Y and Z. Each seed generates a faceted cutter.
Blender subtracts it before beveling. Both straight and tapered slabs keep
their original attachment planes, so check the supports and any nearby props.
Use `spall` around a cut for exposed aggregate.

`plain_cast: true` omits the separate formwork seams, tie holes and leach
marks. Use it where those pieces would hang across missing material.
Keep broad colour changes and local wear. If small marks still compete with
the main forms, try `pack.texture_damping` between 0 and 1 on the rendered
layers. Zero preserves the original pixels. Higher values attenuate low-contrast
variation before the contrast pass, retaining alpha and strong highlights.
With form masks (`pack.masks`, the default for new renders) the contrast pass no longer
amplifies the marks, and about 0.05 less damping gives the same hard steps
([BENCHMARKS.md](BENCHMARKS.md#form-passes-2026-12-19)).
Compare the unfiltered and filtered sprites at 32 and 64 pixels per tile.
Check the waterfall, fine rails and mist in motion as well as the still score.
On Reedworks X, .83 softened the pressure vessel too much and pushed the still
below the fine detail band. Repack the same renders with `kit.py pack` to tune
this setting without changing the camera, mesh or lighting.

## Aging metal and concrete

In [Reedworks IX](../examples/reedworks-v9/reedworks.yaml), start at the metal band
below the vessel shoulder. The dark line follows the seam, the rust trails run
downward, and small pits interrupt the reflection. Keep a broad patch of metal
clean enough to show the curvature at 32 pixels per tile.

| Wear kind | Place it where | Effect |
|---|---|---|
| `grime` | Seals, joints and sheltered ledges collect dirt | Multiplies the underlying colour and dulls the coat |
| `rust_bleed` | Water drains from a steel fitting | Stretches iron oxide streaks along local Z |
| `pitting` | Metal stays damp | Cuts small recesses with rusty edges into the shading |
| `spall` | Concrete corners take impacts | Exposes rough aggregate under a pale broken edge |
| `fracture` | A slab has a localized stress point | Creates a network of fine, irregular cracks |

```yaml
parts:
  - id: footing
    type: terrace
    size: [2,1.6,.6]
    finish: limestone
    wear:
      - {target: casting, kind: fracture, at: [.6,-0.75,.48], radii: [.46,.23,.31]}
      - {target: casting, kind: spall, at: [.91,-0.72,.56], radii: [.22,.24,.21]}
  - id: vessel
    type: pressure_vessel
    on: footing
    radius: .66
    height: 1.61
    burnish: {shell: {alloy: nickel, strength: .95}}
    wear:
      - {target: shell, kind: grime, at: [0,-0.49,1.01], radii: [.98,.58,.145]}
      - {target: shell, kind: rust_bleed, at: [.19,-0.50,1.23], radii: [.128,.27,.37]}
      - {target: shell, kind: pitting, at: [-0.14,-0.48,1.29], radii: [.26,.21,.21]}
```

The last three kinds use the same irregular mask for colour and inverted bump
mapping. They preserve the existing normal texture and leave the silhouette
and collision box unchanged. Use geometry for missing chunks on the outline.
The masks move with the part. Leave the glass, readouts and water unobscured.

For a native-resolution comparison, repeat `--box` with a PNG output from
`tools/compare_frames.py`. Each box adds a row. Each slot adds a column.
Use the same facing, lighting and production state on both machines.

## Placing wear and vegetation from a reference

[Reedworks IV](../examples/reedworks-v4/reedworks.yaml) uses the same camera, water path and
port positions as III. To adapt another image, identify where water collects, where it flows,
which metal touches a hand or tool, and which seams could support roots. Leave broad quiet
surfaces between those sites. Check the result at 32 px/tile as well as full size.

```yaml
parts:
  - id: wall
    type: terrace
    size: [1.8, 1.2, 1.3]
    finish: limestone
    wear:
      - {target: casting, kind: runoff, at: [.51, -0.6, 1.22], radii: [.19, .13, .83]}
      - {target: casting, kind: moss, at: [.51, -0.6, 1.3], radii: [.36, .18, .11]}
  - {id: seam, type: moss, on: wall, at: [.46, -0.52], size: [.64, .18], seed: 5}
  - {id: tuft, type: fern, on: wall, at: [.46, -0.48], leaf: strap, radius: .34, seed: 3, playback: ambient}
```

Each wear entry modifies colour, roughness and metallic response inside an irregular ellipsoid.
`at` and `radii` are XYZ metres in the builder's unrotated local frame. On a terrace, Z starts
at the bottom and the south face lies at minus half the depth. Path builders use resolved
model coordinates before an assembly turns. For a moving object the field stays with the
part root, so use these zones on rigid surfaces. Set optional `strength` above 0 and up to 1
(default 0.86). Later entries overlay earlier entries. Inspect a material render, since clay
previews omit the shader. Keep light emitters and tint masks separate.

Choose `target` from the object name after `part-id/` in Blender. Leave off numeric suffixes
such as `.001` to cover repeated objects with the same field. Useful combinations include

| Surface | Target | Suggested treatment |
|---|---|---|
| Terrace or cistern | `casting` or `coping` | `runoff` below a leak, `scale` on the waterline, `moss` along a sheltered joint |
| Pressure vessel | `shell`, `band`, `clamp` | `oxide` below a fastener, `polish` on an exposed ridge |
| Kiosk or pipe | `fold` or `pipe` | `oxide` near an overlap, `patina` on exposed copper |
| Handwheel | `wheel` | `polish` where the operator grips it |

The moss finish stains the host. The moss part adds geometry. Mount a fern on the
cistern itself to reach the coping instead of burying it under the rim. Use divided fronds
against plain concrete and strap leaves where the background is busy. Keep a clear strip of
water for motion checks. See the [V4 review](../examples/reedworks-v4/README.md).

## Turning a structure within the grid

[Reedworks III](../examples/reedworks-v3/reedworks.yaml) keeps the reference's diagonal rooflines by turning two groups through different angles under the normal camera. Choose angles by checking clearance at the footprint corners. For example, this single-facing building fragment turns a tank and the platform below it together.

```yaml
assemblies:
  filters: {pivot: [0.4, 0], angle: 18}
parts:
  - {id: walk, type: catwalk, assembly: filters, at: [.4, 0], size: [1.8, 1.8]}
  - {id: drum, type: pressure_vessel, on: walk, radius: .52, height: 1.4}
  - {id: feed, type: pipe, path: [drum.top, [.4, 0, 2], [-1, 0, 2], [-1, 0, 0]]}
```

- A pivot uses the ground coordinate system, including the depth conversion in `layout: tiles`. Angles are degrees around Z. Mounts inherit the group. Keep ports outside groups so their mouths meet the game grid.
- Numeric path points belong to the pipe's group. Named anchors like `drum.top` travel with their host even across groups. A cascade and its basin must share a group. Route and check the drop before turning. Inspect the final scene for collisions with other groups.
- Try `surface: glints` on a cistern and cascade for quieter colour, travelling reflections and impact droplets. Leave unobstructed water for inspection. Put a `climber` at a damp seam, a `garden` above a projecting lip and a vent against terrain where vapour can read.
- Check the actual cover over a sight pipe. A narrow sleeve can vanish inside the mouth. The glass colour is a permanent pipe marking. It does not sample fluid contents.

### Reproduce the three-generation comparison

Use the existing mod folder so the authored recipe and locale remain in place. This comparison
places a working refinery and chemical plant beside the three editions and a second, unfed III.

```sh
python tools/kit.py all examples/reedworks-v3/reedworks.yaml --mod mods/fa-reedworks-v3
python tools/lint.py mods/fa-reedworks-v3
python tools/score.py examples/reedworks-v3/reedworks.yaml --mod mods/fa-reedworks-v3
python tools/ingame_shot.py mods/fa-reedworks-v3 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v3 --setup examples/reedworks-v3/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v3/build/comparison
python tools/check_motion.py examples/reedworks-v3/reedworks.yaml examples/reedworks-v3/build/comparison --map examples/reedworks-v3/build/motion.png
```

Red shows changes larger than eight RGB levels over the cycle. Cyan rectangles mark the
sampled areas. Check the idle copy for water or ivy crossing a production-only sample.
A recipe that a setup callback sets stays: `--recipe` only fills a machine that has none. Set
`info.auto_feed = false` to keep the harness from refilling a starved machine. Use
`motion_statuses: [working, fluid_ingredient_shortage]` in the spec to require both controls.
See the [art review](../examples/reedworks-v3/README.md) for the visual comparison.

## Reusing the Reedworks II parts

Inspect the [v2 spec](../examples/reedworks-v2/reedworks.yaml) and [in-game comparison](../examples/reedworks-v2/ingame/v1-v2.gif). Both machines can run together and share the same fluid. The two 5×5 designs use the same front connections. V2 keeps a decorative solar array and still needs grid power.

For another image, identify a support, a receiving surface and the process linking them. Model them in that order. This smaller example uses metre coordinates. Paste these parts into a single-facing building spec with `layout: metres`, `loop: 24` and `animation_speed: 0.2`.

```yaml
parts:
  - {id: wall, type: terrace, at: [0, 0.72], size: [2, 1.44, 1.14]}
  - {id: pond, type: cistern, at: [0, -0.92], size: [2.4, 1.8], playback: ambient}
  - {id: fall, type: cascade, on: wall, into: pond, width: 0.72, playback: working}
  - {id: ivy, type: garden, on: wall, at: [0.68, -0.67], width: 0.34, playback: ambient}
```

- Use `playback: ambient` for motion that should persist without input and `playback: working` for effects that fade when production stops. These apply to animated parts on single-facing buildings. Without a playback key, normal kit animation freezes on the last frame when idle. Both extra layers use the spec loop length and speed. The working sheet draws over the ambient sheet. Static geometry occludes both. Avoid crossing the layers where one must pass behind the other.
- The cascade follows the south edge of an axis-aligned block. `into` computes the fall and checks splash and wake clearance. Keep other solids out of its path. Pool waves and falls are periodic mesh deformations with animated shaders. They do not simulate fluid inventory, so the decorative water level remains constant. `surface: physical` swaps the painted water for [physical water](SPEC.md#physical-water): transmissive, with cat's paws over a long Gerstner swell, a visible bed and a streaked fall (tested by `tests/blender_water.py`).
- Use `raw: true` for a settling pool, `wet: false` for dry terraces, `drop: 0` for upright fronds, `ribs` for a reinforced vertical cylinder and `solar` for a tilted panel. See [part parameters](SPEC.md).
- Mark unobstructed regions under `motion_checks` in the target spec using `box: [left, top, right, bottom]` in 64 px/tile offsets from the entity centre, positive right and down. Re-measure after reframing. The motion test reports the fraction of pixels with a range above eight levels in any RGB channel over all frames. At least 1% counts as moving. This catches frozen or leaking effects, not aesthetic problems.

### Rebuild and verify v2

The following commands use the existing mod directory, including the authored process Lua. The comparison deliberately leaves the rightmost copy without water. The scorer sees the ambient sprite. Inspect working effects in the game capture.

```sh
python tools/kit.py all examples/reedworks-v2/reedworks.yaml --mod mods/fa-reedworks-v2
python tools/lint.py mods/fa-reedworks-v2
python tools/score.py examples/reedworks-v2/reedworks.yaml --mod mods/fa-reedworks-v2
python tools/ingame_shot.py mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks --compare oil-refinery --recipe basic-oil-processing --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v2 --setup examples/reedworks-v2/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v2/build/states
python tools/check_motion.py examples/reedworks-v2/reedworks.yaml examples/reedworks-v2/build/states
blender -b --factory-startup --python-exit-code 1 -P tests/blender_wetlands.py
```

## Original Reedworks

The picture has five ambiguous pipes. The 5×5 design has two south-facing connections, an inlet at x = −1 and an outlet at x = +1. The fixed recipe converts 100 water to 100 purified water every two seconds at 300 kW. Only water is consumed as an ingredient. The output is a new fluid for storage or downstream recipes. This example adds no consumer. The solar panels were dropped to keep the fan and vent clear. The steam indicates operation. The fan, steam, water tracers and foliage share a 32-frame working loop at 0.25 speed and freeze while idle.

[Process Lua](../mods/fa-reedworks/data-updates.lua) and [localization](../mods/fa-reedworks/locale/en/process.cfg) are authored files. Rebuild into the existing mod directory to preserve them. For another building, implement its own recipe, fluid boxes and rotation rules. A kit-generated shell alone does not implement that behavior.

For a new concept, a useful prompt is “Read this image as a design reference. Explain what the machine does, flag impossible geometry, map regions to kit parts, and build and verify an animated Factorio entity. Keep the following constraints …”

## Case study: Reedworks I–XI

Eleven versions of one 5×5 water purifier, each built on the one before. Each version's guide is a section above.

![Reedworks I through X from left to right, captured in Factorio](../examples/reedworks-v10/ingame/v1-v2-v3-v4-v5-v6-v7-v8-v9-v10.gif)

[Reedworks I](../examples/reedworks/reedworks.yaml) and [Reedworks II](../examples/reedworks-v2/reedworks.yaml)
both filter 50 water per second on a 5×5 footprint. In the first design the foam moves but the pool
is still. In the second, the water surface deforms, leaves sway and the waterfall and vent mist stop
when the water supply runs out. [Watch both states beside the refinery](../examples/reedworks-v2/ingame/anim.gif).

[Reedworks III](../examples/reedworks-v3/reedworks.yaml) turns the concrete terraces and steel
platform independently while the pipe mouths stay on the grid. Look for the paired solar racks,
the ribbed pressure vessel and small reflections in the settling bed.
[Compare the three versions with the refinery and chemical plant](../examples/reedworks-v3/ingame/day.png)
or [review the working and idle checks](../examples/reedworks-v3/ingame/motion.txt).

[Reedworks IV](../examples/reedworks-v4/README.md) keeps III’s geometry for the machinery.
Compare [III and IV at full size](../examples/reedworks-v4/ingame/v3-v4.gif) to see rust below
the vessel straps, mineral deposits on the pool rims and ferns rooted along the water.
The [material and planting guide](#placing-wear-and-vegetation-from-a-reference)
shows how to place the same effects on another building.

[Reedworks V](../examples/reedworks-v5/README.md) widens the deck by 26% at the front and
sets the piers farther back. [Compare IV and V](../examples/reedworks-v5/ingame/v4-v5.gif)
to see how the overhang frames the waterfall and how the pressure vessel catches the light.
The [overhang and metal guide](#broad-overhangs-and-reflective-metal)
includes a reusable spec fragment and a way to measure highlights in game.

[Reedworks VI](../examples/reedworks-v6/README.md) routes a small copper line under a stepped
bronze header and lifts the mist clear of the planted roof. Compare [V and VI in motion](../examples/reedworks-v6/ingame/v5-v6.gif)
and [at night with an idle VI](../examples/reedworks-v6/ingame/night-detail.png).
The [lighting guide](#service-lights-pipe-routes-and-mist) covers the reusable parts.

[Reedworks VII](../examples/reedworks-v7/README.md) gives the mist a continuous rising curl
and clears space around a polished header. Compare [VI and VII at gameplay zoom](../examples/reedworks-v7/ingame/gameplay.gif)
or [at full resolution](../examples/reedworks-v7/ingame/v6-v7.gif). The
[modeling notes](#fine-detail-at-gameplay-zoom) cover the reusable controls.

[Reedworks VIII](../examples/reedworks-v8/README.md) breaks the straight header highlight
into uneven reflections. Watch [VII and VIII by day](../examples/reedworks-v8/ingame/v7-v8.gif)
and [at night](../examples/reedworks-v8/ingame/v7-v8-night.gif) to see how light catches the
mist. The [recipe for the two effects](#hammered-metal-and-lit-mist)
also covers synchronized captures.

[Reedworks IX](../examples/reedworks-v9/README.md) adds dirt along the pressure vessel bands,
rust below fasteners and broken concrete around the spillway. Compare the
[surface details](../examples/reedworks-v9/ingame/details.png) or [watch VIII and IX](../examples/reedworks-v9/ingame/v8-v9.gif).
The [wear guide](#aging-metal-and-concrete) shows how to apply the same
effects to another building.

[Reedworks X](../examples/reedworks-v10/README.md) cuts pieces out of the concrete
and reduces the texture on broad surfaces. Look under the solar panels and along
the roof in the [detail comparison](../examples/reedworks-v10/ingame/details.png).
Compare [IX and X at gameplay zoom](../examples/reedworks-v10/ingame/gameplay.gif)
or reuse the [casting and texture settings](#chipped-silhouettes-and-quieter-surfaces).

[Reedworks XI](../examples/reedworks-v11/README.md) keeps X's model and replaces its painted
water with physical water: a blue-teal pool over a pebbled bed, a murky settling bed and a
streaked fall. Compare [X and XI at full size](../examples/reedworks-v11/ingame/v10-v11.gif)
beside vanilla water, or reuse the [water parts](#water-that-reads-as-water).

The [image workflow](#read-the-image-before-modeling) shows how to interpret a reference, place an outlet over a
basin and [check motion in game](../examples/reedworks-v2/ingame/motion.txt). The [first](../examples/reedworks/score/scorecard.md)
and [second](../examples/reedworks-v2/score/scorecard.md) designs both scored 16/17 on still images.
The [third design](../examples/reedworks-v3/README.md) reached 17/17. The animation comparison
shows what those scores miss.
