# From a single concept to a working building

Use a vision-capable agent to interpret the picture and write a kit spec. The local script samples selected regions and checks part links. It requires the annotated spec. It cannot infer the unseen side or generate arbitrary geometry from pixels alone.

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
Set `info.auto_feed = false` in a setup callback to keep the harness from resetting a
custom recipe or refilling a starved machine after placement. Use
`motion_statuses: [working, fluid_ingredient_shortage]` in the spec to require both controls.
See the [art review](../examples/reedworks-v3/README.md) for the visual comparison.

## Reusing the Reedworks II parts

Inspect the [v2 spec](../examples/reedworks-v2/reedworks.yaml) and [in-game comparison](../examples/reedworks-v2/ingame/v1-v2.gif). Both machines can run together and share the same fluid. The two 5×5 designs use the same front connections. V2 keeps a decorative solar array and still needs grid power.

For another image, identify a support, a receiving surface and the process linking them. Model them in that order. This smaller example uses metre coordinates, without `layout: tiles`. Paste these parts into a single-facing building spec with `loop: 24` and `animation_speed: 0.2`.

```yaml
parts:
  - {id: wall, type: terrace, at: [0, 0.72], size: [2, 1.44, 1.14]}
  - {id: pond, type: cistern, at: [0, -0.92], size: [2.4, 1.8], playback: ambient}
  - {id: fall, type: cascade, on: wall, into: pond, width: 0.72, playback: working}
  - {id: ivy, type: garden, on: wall, at: [0.68, -0.67], width: 0.34, playback: ambient}
```

- Use `playback: ambient` for motion that should persist without input and `playback: working` for effects that fade when production stops. These apply to animated parts on single-facing buildings. Without a playback key, normal kit animation freezes on the last frame when idle. Both extra layers use the spec loop length and speed. The working sheet draws over the ambient sheet. Static geometry occludes both. Avoid crossing the layers where one must pass behind the other.
- The cascade follows the south edge of an axis-aligned block. `into` computes the fall and checks splash and wake clearance. Keep other solids out of its path. Pool waves and falls are periodic mesh deformations with animated shaders. They do not simulate fluid inventory, so the decorative water level remains constant.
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
