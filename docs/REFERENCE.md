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
