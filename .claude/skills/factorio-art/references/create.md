# Create

Edit the YAML spec. Let the kit generate the Blender model, sheets and sprite Lua.
Other targets use separate guides:
- Creatures and organic nests: [create-creatures.md](create-creatures.md)
- Ores, plates and molten metal: `tools/resource_kit.py` ([RESOURCES](../../../../docs/RESOURCES.md), example `examples/gold/gold.yaml`, check with `tools/ingame_resources.py`)
- Hand-made Blender add-on model: [create-handmade.md](create-handmade.md)
- Concept image matching, aging, overhangs, lighting or mist: [create-concept-notes.md](create-concept-notes.md) and [From a single concept](../../../../docs/REFERENCE.md)

## Modeling

For an existing entity, start at the affected step and repeat downstream checks on the final build.

1. Establish kind, footprint, function and three mood keywords. Pick 1–3 vanilla peers of similar
   size and role with `python tools/gamedata.py --list KIND`. Check that the function reads at a
   glance and in rows, connections are clear and neighbours remain visible. Reserve brightness,
   height and movement for important features.
2. Use the matching example under `examples/` (`chemical-works/chemical_works.yaml`,
   `autocannon-turret/autocannon_turret.yaml` or `ore-hauler/ore_hauler.yaml`). Look up the
   parts and keys you use in [SPEC](../../../../docs/SPEC.md). Consult the
   [style measurements](../../../../docs/STYLE_GUIDE.md) or [design notes](../../../../docs/FFF_NOTES.md)
   for specific visual decisions.
3. Fill the footprint with large masses, leaving little bare base. Add visible movement
   (gears on south faces, fans on top), then pipes, ladders, louvres, lamps, greebles and a
   player tint mask. Set the theme once in `palette:`.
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
   included (ports, bare footprint, square boxes: looks already rejected). Check the
   silhouette and occlusion in every facing. `--facings east,west` narrows a rerun.
2. Run `python tools/kit.py look SPEC`. Inspect the palette and light/dark balance.
3. Run `python tools/kit.py all SPEC --mod MOD` in the background and verify completion.
   For optional paint-over, run `python tools/paintover.py EXAMPLE/build/renders` and repack
   the `-painted` folder per [WORKFLOW](../../../../docs/WORKFLOW.md). For image-to-3D imports
   generate individual parts only and use `type: mesh`.
4. Run `python tools/ingame_shot.py MOD --compare PEER --out EXAMPLE/ingame`. Inspect `day.png`
   and the report for placement, brightness, detail and shadow beside the peer. Buildings must
   be `working`. Check motion and night lighting where applicable.
5. Follow [Audit](audit.md) for the packed kit entity. After fixes, rebuild and repeat the
   affected checks with the same peers. Finish when the sprite reads well beside them and
   remaining flags are explained. Deliver the spec, mod, `preview/`, `ingame/` and `score/`.
