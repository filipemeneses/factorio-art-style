# Create

Edit the YAML spec. Let the kit generate the Blender model, sheets and sprite Lua.
For an existing entity, start at the affected step and repeat downstream checks on the final build.

1. Establish kind, footprint, function and three mood keywords. Pick 1–3 vanilla peers of similar
   size and role with `python tools/gamedata.py --list KIND`. Check that the function reads at a
   glance and in rows, connections are clear and neighbours remain visible. Reserve brightness,
   height and movement for important features.
2. Use the matching example under `examples/` (`stamp-mill/stamp_mill.yaml`,
   `autocannon-turret/autocannon_turret.yaml` or `ore-hauler/ore_hauler.yaml`). Look up the
   parts and keys you use in [SPEC](../../../../docs/SPEC.md). Consult the
   [style measurements](../../../../docs/STYLE_GUIDE.md) or [design notes](../../../../docs/FFF_NOTES.md)
   for specific visual decisions.
3. Fill the footprint with large masses, leaving little bare base. Add visible movement
   (gears on south faces, fans on top), then pipes, ladders, louvres, lamps, greebles and a
   player tint mask. Set the theme once in `palette:`.

## Spec checks

- Reference only earlier parts. Quote roles in flow maps, e.g. `paint: "@frame"`.
- Buildings face south. Turret barrels and vehicle fronts face north. Keep lamps on visible
  south or west faces or roofs. Check that lamps are off in the main layer and lit in glow.
- Spins close when `turns × symmetry` is whole. Move less than half a symmetry period per frame,
  ideally under a quarter. For strobing gears lower `turns` or raise `loop`.
- Keep the 45° orthographic camera, 64 px/tile scale and west sun fixed across frames.
  Adjust the model or palette to change the look.

## Build and verify

Use the YAML path for `SPEC`, the mod folder for `MOD` and the example folder for `EXAMPLE`.

1. Run `python tools/kit.py look SPEC --blockout`. Open the PNG. Fix all validation errors
   (footprint, floating parts, loop closure, strobing) and relevant warnings. Check the
   silhouette and occlusion.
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
