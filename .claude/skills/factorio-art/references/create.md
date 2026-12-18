# Create

Edit the YAML spec. Let the kit generate the Blender model, sheets and sprite Lua.
For concept images, first follow [From a single concept](../../../../docs/REFERENCE.md)
to map visual regions to parts, correct the projection and plan functional motion.

For an ore, its plate or a molten metal, use `tools/resource_kit.py` with a resource spec
instead ([Raw resources](../../../../docs/RESOURCES.md), example `examples/gold/gold.yaml`).
Compare `build/look/` beside vanilla iron and copper at 1:1 and 3x, then run
`tools/ingame_resources.py` for the in-game check.

### Creatures and nests

Use the [creature workflow](../../../../docs/CREATURES.md) for a unit, its corpse and nest.
The [Arc Mite spec](../../../../examples/arc-mite/arc_mite.yaml) and
[front view](../../../../examples/arc-mite/preview/anatomy.png) show a narrow stance.

1. Count walking pairs separately from palps and fangs. Check the reference angle and a side
   view before judging the game view, where the abdomen can hide the far legs. Compare shell
   width to foot span, belly clearance and where the feet land relative to the face. The mite
   already had eight legs. Raising the belly and bringing its forefeet inward changed the silhouette.
2. Fit `body.mesh.width`, `height` and `body.clearance` before posing. For generated parts,
   clean the shell or mound with `tools/creature_mesh.py`. Keep legs and filaments rigged.
   Set `legs.spread` and `reach` for foot placement, `knee_spread` for bend direction and
   `ankle_inset` for converging toes. Shorten the stride if feet miss the ground at full reach.
   Check planted feet, fixed segment lengths, pole contact and arcs landing on moving tips.
3. Run `python tools/creature_kit.py all SPEC --mod MOD` without `--quick` for 16 directions.
   For the Arc Mite, test the rendered spec with
   `blender -b --factory-startup --python-exit-code 1 -P tests/blender_creature.py -- examples/arc-mite/build/arc-mite.spec.json`.
   Check `preview/*.gif` and compare `build/look.png` at zoom 1 and 3 against the
   biter and wriggler. Inspect the largest tier, icon edges, nest beside the spawner and long
   eastward shadows when facing west. Increase `render.canvas` if filaments or shadows clip.
4. Run `python tools/lint.py MOD` and `python tools/ingame_creatures.py SPEC --mod MOD`.
   Inspect day, night and `ingame/report.md`. For power parasites, aim for walkable ground
   beside the mast. Verify current attachments on a second live network after a cut. Isolate
   latched targets for turret checks because walking mites also leave corpses. Use creature
   peers and the in-game report for appearance. The building and vehicle score bands do not
   cover units.

#### Organic nests

Use `nest.form: brood` for a living dome like the [Arc Mite nest](../../../../examples/arc-mite/preview/nest.gif).

- Shape one continuous mantle first. Recess sacs into folds of skin and vary their size,
  tilt and spacing. Identical slits read as eyes. Split a few sacs along branching cracks
  and leave others intact.
- Anchor the base with uneven clusters of thick roots, tapering offshoots and small nodules
  that fill gaps at ground level. Keep roots planted as the mantle breathes. Stagger the
  swelling of individual sacs so the whole mound doesn't expand in unison.
- Let the anatomy carry the creature's theme. On the Arc Mite, current travels along raised
  veins and flashes between pairs of copper spines. Parent the arcs to the moving mantle,
  check both ends against the tips on every active frame and leave quiet frames between bursts.
- Check all four orientations for clipped roots and shadows. Increase `nest.canvas` for render
  margins. Changing `nest.radius` also changes collision and selection boxes. Compare ground
  contact, silhouette and glow beside a spawner in [daylight](../../../../examples/arc-mite/ingame/nest.png)
  and [darkness](../../../../examples/arc-mite/ingame/nest-night.png). Confirm hatching in the game report.

### Lessons from Reedworks

- For damaged concrete, check the [chip placement guide](../../../../docs/REFERENCE.md#chipped-silhouettes-and-quieter-surfaces).
  Cut across a visible edge, omit seams that would bridge the gap and verify the
  silhouette in clay. Simplify repeated details before tuning texture damping.
  Compare against the same vanilla peers at both zooms and check thin moving parts.

- Record the source's distinctive relationships before choosing primitives. Preserve overhangs,
  negative space, mass ratios and plant growth patterns while correcting the camera and ports.
  Sketch the material path from inlet to outlet. Make at least one change of state visible.
- Compare the concept, a working vanilla peer and the new render at 64 and 32 px/tile.
  Look for missing depth, repeated motifs, implausible joins and dominant straight edges.
  Use the chemical plant for liquid and foam, the storage tank for level cues and the refinery
  for hierarchy. Wube's design notes are linked in [FFF notes](../../../../docs/FFF_NOTES.md).
- Place stains below leaks, growth in damp cracks and wear on access paths. Vary plant
  families, scale, droop and phase. Give mist a soft boundary and test it against terrain.
- Use [Reedworks II](../../../../examples/reedworks-v2/reedworks.yaml) for single-facing
  buildings with multiple animation states. Keep ambient water and wind running when idle.
  Gate falls, foam, exhaust and status lights on production. Test both states in game.
  Watch for pipe materials leaking into glow. For four facings, recompose each visible front.
- For a diagonal concept, keep the camera fixed. Try [angled assemblies](../../../../docs/REFERENCE.md#turning-a-structure-within-the-grid)
  for a deck and its attachments. Keep grid ports separate. Check bends and occlusion after
  turning, especially when sight glasses sit under game pipe covers. Use named path anchors
  across groups. Inspect the uncovered and capped states before accepting a colour cue.
- When the reference shows aged surfaces, use [local wear](../../../../docs/REFERENCE.md#placing-wear-and-vegetation-from-a-reference)
  at specific joints, grips, wet rims and drain paths. Protect broad clean planes so the forms
  survive downsampling. Place roots at the actual rim height. Mix low moss, hanging ivy and
  arching fronds. Check for plants hiding controls or filling the water silhouette.
- For a projecting slab, try [rear setbacks and recessed piers](../../../../docs/REFERENCE.md#broad-overhangs-and-reflective-metal).
  Inspect the visible front fascia, dark underside and attachments on the tapered sides.
  For reflective equipment, burnish selected surfaces before applying localized wear.
  Compare matching highlight regions and watch for clipping. A brighter roof can distort
  whole-building brightness measurements.
- For [service lights, pipe routes and mist](../../../../docs/REFERENCE.md#service-lights-pipe-routes-and-mist),
  compare working and unfed machines side by side at night. Check the reflected light
  on the roof and platform separately from the status glow. The additive preview can
  overstate spill on dark surfaces. Tune watts against the actual night capture and
  rerender just `--only service` for power-only edits. Inspect the plume at the
  vent mouth and over terrain at 32 px/tile. Use an isolated motion probe above the roof.
  Keep small pipe branches traceable to equipment and leave one quiet area around the main bend.
- At [gameplay zoom](../../../../docs/REFERENCE.md#fine-detail-at-gameplay-zoom), check whether
  paired collars merge across bends. Remove redundant branches before adding contrast.
  Place a small buffed patch on a sun-facing curve in converted Blender coordinates.
  Use a working plume for diffuse mist. Check both the rendered loop and the packed
  vapor layer, since the soft filter runs during packing. Compare native zoom 1 crops.
- For [hammered metal and lit mist](../../../../docs/REFERENCE.md#hammered-metal-and-lit-mist),
  inspect the actual pipe glints after packing. A full-strength, small tarnish zone
  between buffed spots can break a continuous reflection. Use synchronized
  `--night-frames` to check lit mist at identical phases with a dry control.
  Compare both daylight and nighttime captures at native gameplay zoom.
- For [aged materials](../../../../docs/REFERENCE.md#aging-metal-and-concrete), place grime in
  recesses and along bands. Trace rust downward from a specific fitting. Place pits and
  chipped concrete where moisture or impacts would collect. Preserve a clean highlight
  on each major curve and keep the fluid windows readable. Compare matched crops
  with repeated `--box` options in `tools/compare_frames.py` and inspect gameplay zoom.
- Preserve the baseline when iterating. Document what still falls short even when scores pass.

### Modeling
For an existing entity, start at the affected step and repeat downstream checks on the final build.
If the user models in Blender or brings a .blend, follow [Hand-made model](#hand-made-model) instead.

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

## Spec checks

- Reference only earlier parts. Quote roles in flow maps, e.g. `paint: "@frame"`.
- Buildings face south. Turret barrels and vehicle fronts face north. Keep lamps on visible
  south or west faces or roofs. Check that lamps are off in the main layer and lit in glow.
- Spins close when `turns × symmetry` is whole. Move less than half a symmetry period per frame,
  ideally under a quarter. For strobing gears lower `turns` or raise `loop`.
- Keep the 45° orthographic camera, 64 px/tile scale and west sun fixed across frames.
  Adjust the model or palette to change the look.
- For a frozen (Aquilo) look, add `frozen:` to a building spec, or make a variant that
  `extends` it ([Frozen patch](../../../../docs/SPEC.md#frozen-patch)). Inspect
  `preview/NAME-frozen.png` at 64 and 32 px/tile beside vanilla's frozen refinery: snow on
  crowns, specks on sides, metal still showing. Then run `ingame_shot.py --planet aquilo`.
- Every kit building copies a vanilla machine and so leaves that machine's remnants when
  destroyed. Add `remnants:` ([Remnants](../../../../docs/SPEC.md#remnants-destroyed)) and
  iterate with `kit.py render/pack SPEC --configs remnants` (about 90 s). Read the packer's
  check against vanilla remnants and compare `preview/NAME-remnants.png` at full size with a
  vanilla corpse of the same footprint: a compact heap no wider than the footprint, dark
  sooty pieces, a soft halo rather than a starburst. Then run `ingame_shot.py --destroyed`.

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

## Hand-made model

Don't rebuild a hand-made model as a spec. Have the user install the Blender add-on
(`python blender/addon/build.py`, then install `blender/addon/dist/factorio_art-*.zip`) and follow
[Your own model](../../../../docs/WORKFLOW.md#your-own-model-the-blender-add-on).

- The add-on's Model panel lists problems with fixes: loose objects, parts not under `FA_Pivot`,
  a turret without `Base`, lights in the model, node-driven emission and footprint overflow.
  Resolve them before rendering.
- Its output folder holds `NAME.json` (`handmade: true`). Use that file as `SPEC` for
  `tools/kit.py` and `tools/score.py`. `kit.py build` doesn't apply; `look`, `render` and `all`
  re-render the `build/NAME.blend` the add-on saved, so a change to the model needs a new
  render from the add-on first.
- The spec checks above still describe what the model needs. Fixes go into the .blend, then
  render again from the add-on.
- Build and verify steps 4 and 5 (in-game check and Audit) apply unchanged.
