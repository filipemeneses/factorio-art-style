# Create

Edit the YAML spec. Let the kit generate the Blender model, sheets and sprite Lua.
Other targets use separate guides:
- Creatures and organic nests: [create-creatures.md](create-creatures.md)
- Ores, plates and molten metal: `tools/resource_kit.py` ([RESOURCES](../../../../docs/RESOURCES.md), example `examples/gold/gold.yaml`, check with `tools/ingame_resources.py`)
- Hand-made Blender add-on model: [create-handmade.md](create-handmade.md)
- Concept image matching, aging, overhangs, lighting or mist: [create-concept-notes.md](create-concept-notes.md) and [From a single concept](../../../../docs/REFERENCE.md)

## Modeling

For an existing entity, start at the affected step and repeat downstream checks on the final build.

0. With a concept image, run `python tools/kit.py ref IMAGE --out EXAMPLE` first and read
   `EXAMPLE/build/reference-card.png`, not the source: the cut-out subject, its colours with
   the nearest library material, four detail crops, a suggested `palette:` and the height that
   gives the concept's proportions. Copy the `reference:` line it prints into the spec and list
   3-5 features to keep. Look at the full image only for a detail the card lacks.
1. Establish kind, footprint, function and three mood keywords. Pick 1–3 vanilla peers of similar
   size and role with `python tools/gamedata.py --list KIND`. Check that the function reads at a
   glance and in rows, connections are clear and neighbours remain visible. Reserve brightness,
   height and movement for important features.
2. For a building, start with `python tools/kit.py new SPEC --copy assembling-machine/PEER`
   (or `furnace`, `mining-drill`, `storage-tank`, `lab`, `beacon`, `solar-panel`, `accumulator`,
   `container`): it writes the footprint, the peer's stats, a `port` and a vessel over
   each of the peer's pipe connections, and a body to replace, and it passes the build checks.
   Keep the ports and vessels; reshape the rest. For a turret use `--copy ammo-turret/gun-turret`
   or `electric-turret/laser-turret` (a `base: true` pedestal inside the footprint, a round head
   with its guns north); for a vehicle `--copy car/car` or `car/tank` (wheels around the peer's
   collision box, rounded chassis, cab and rear body). Both render in 64 directions, keep the
   peer's stats and pass the build checks. Run
   `python tools/kit.py parts` for every part type and its defaults on one page (`parts TYPE`
   for one in full), and read [SPEC](../../../../docs/SPEC.md) only for placement rules or
   what a part does. `chemical-works/chemical_works.yaml` is an accepted building. Consult the
   [style measurements](../../../../docs/STYLE_GUIDE.md) or [design notes](../../../../docs/FFF_NOTES.md)
   for specific visual decisions.
3. Fill the footprint with large masses, leaving little bare base. Add visible movement
   (gears on south faces, fans on top), then pipes, ladders, louvres, lamps, greebles and a
   player tint mask. Set the theme once in `palette:`. A role takes a library name or a quoted
   hex (`paint: "#6f6d48"`, `"brass#c49a50"` for a tinted metal): use the hex `kit.py ref`
   suggests, since it is brightened to render at the concept's colour.
4. For concept-based builds, record distinctive ratios and the inlet-to-outlet path before
   picking primitives, compare against a working peer at 64 and 32 px/tile, keep a baseline,
   and see [concept notes](create-concept-notes.md) for wear, overhangs, mist and lighting.

## Spec checks

- Reference only earlier parts. Quote roles in flow maps, e.g. `paint: "@frame"`.
- Buildings face south. Turret barrels and vehicle fronts face north. Keep lamps on visible
  south or west faces or roofs. Check that lamps are off in the main layer and lit in glow.
- Spins close when `turns × symmetry` is whole. Move less than half a symmetry period per frame,
  ideally under a quarter. For strobing gears lower `turns` or raise `loop`.
- Keep the 45° orthographic camera, 64 px/tile scale and west sun fixed across frames.
  Adjust the model or palette to change the look. Buildings already start from exposure and
  packer settings measured against vanilla ([SPEC](../../../../docs/SPEC.md#kinds-and-what-gets-rendered));
  override `render:` or `pack:` only for a gap the peer comparison shows.
- For a frozen (Aquilo) look, add `frozen:` to a building spec, or make a variant that
  `extends` it ([Frozen patch](../../../../docs/SPEC.md#frozen-patch)). Inspect
  `preview/NAME-frozen.png` at 64 and 32 px/tile beside vanilla's frozen refinery, then run
  `ingame_shot.py --planet aquilo`.
- Every kit building copies a vanilla machine's remnants unless you add `remnants:`
  ([Remnants](../../../../docs/SPEC.md#remnants-destroyed)). Iterate with
  `kit.py render/pack SPEC --configs remnants`, compare `preview/NAME-remnants.png` beside a
  vanilla corpse of the same footprint, then run `ingame_shot.py --destroyed`.

## Build and verify

Use the YAML path for `SPEC`, the mod folder for `MOD` and the example folder for `EXAMPLE`.

1. Run `python tools/kit.py look SPEC --blockout`. Open the PNG it prints last: with
   `directions: 4` that is one sheet of all four facings. Fix all validation errors
   (footprint, floating parts, loop closure, strobing) and relevant warnings, style warnings
   included (ports, bare footprint, square boxes: looks already rejected). Each facing also
   prints a `form` line: % straight lines, % straight outline and bare ground against
   vanilla's range, measured as the score measures the packed sprite (a grey model gets +5.4
   on straight lines). A turret or vehicle prints one facing north, as scored, against its
   kind's peers (grey: +1.3 turret, +12.6 vehicle), then its spread over 8 directions; its
   outline reads 4-8 under the final score. Fix a `TOO HIGH` here with the fix printed under
   it, before any materials work. Check the silhouette and occlusion in every facing. `--facings east,west`
   narrows a rerun; four facings can pass 2 minutes, so run those as in step 3. With
   `reference: {image: ...}` it also prints a `reference` line (silhouette overlap, how much
   taller or lower the concept is at the same width) and the features to keep, and writes
   `build/NAME-vs-reference.png`: concept, render and both outlines. Read the numbers first;
   open the picture when they move or a feature is in doubt.
2. Run `python tools/kit.py look SPEC`. Inspect the palette and light/dark balance. The
   `reference` line adds the colour distance (dE under 8 is close) and any colour the render
   is missing or adds.
3. Run `python tools/kit.py all SPEC --mod MOD` in the background and wait for its completion
   notice: don't sleep and tail the log, each poll is a full step. Its last line, `done: ...`,
   lists the previews to open, the full log and the next command. The console shows only what
   needs action; open `build/NAME-all.log` only to chase an error. A four-facing 5x5 takes about 6 minutes on
   a free GPU; a running game roughly doubles it, and rendering facings in parallel gains little.
   For optional paint-over, run `python tools/paintover.py EXAMPLE/build/renders` and repack
   the `-painted` folder per [WORKFLOW](../../../../docs/WORKFLOW.md). For image-to-3D imports
   generate individual parts only:
   `python tools/mesh_from_image.py PART.png --out EXAMPLE/meshes/PART.glb` (`--crop X0,Y0,X1,Y1`
   takes the part from a concept) runs Hunyuan3D-2 on a local ComfyUI, cleans the mesh, turns the
   picture's front south and prints the `type: mesh` line to paste.
4. Run `python tools/kit.py verify SPEC --mod MOD`. It runs lint, the score and the in-game
   check beside the peer (the prototype the mod copies; `--peer` changes it, and `setup.lua`
   next to the spec is used), then prints what to fix and the pictures to open:
   `ingame/pair-north.png` (beside the peer at 1:1, day over night), `ingame/facings.png` and
   `score/where.png`, and `verify/reference.png` beside the concept when the spec has one.
   It starts the game, so run it in the background too. Open each picture once per build: a
   second read adds it to the context again.
   Details are in `verify/verify.md`. Buildings must be `working`. Check
   motion and night lighting where applicable. A locked or sleeping screen skips the game check
   and says so; lint and score still run.
5. Follow [Audit](audit.md) for what the numbers mean. After fixes, rebuild and rerun verify
   with the same peer. Finish when the sprite reads well beside them and
   remaining flags are explained. Deliver the spec, mod, `preview/`, `ingame/` and `score/`.
