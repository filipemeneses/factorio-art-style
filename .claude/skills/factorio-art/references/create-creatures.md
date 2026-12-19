# Create: creatures and nests

Use the [creature workflow](../../../../docs/CREATURES.md) for a unit, its corpse and nest.
The [Arc Mite spec](../../../../examples/arc-mite/arc_mite.yaml) and
[front view](../../../../examples/arc-mite/preview/anatomy.png) show a narrow stance.

0. With a concept image, run `python tools/kit.py ref IMAGE --out EXAMPLE --creature` and
   read `build/reference-card.png`: the cut-out, hex colours and detail crops. Then start the
   spec with `python tools/creature_kit.py new EXAMPLE/NAME.yaml --legs N --ref EXAMPLE
   --features "a; b; c"`: walking pairs, `--size` against a small biter, `--width`, `--height`
   and `--clearance` as shares of the body length. The starter builds as written and takes
   `palette:` and `reference:` from the card. `creature_kit.py look` then
   picks the run direction whose outline is closest to the concept and prints overlap, height
   and colour against it, with the pair in `build/look-vs-reference.png`. A concept is rarely
   drawn from the game's camera: judge proportions and features there, not the angle.
1. Count walking pairs separately from palps and fangs. Check the reference angle and a side
   view before judging the game view, where the abdomen can hide the far legs. Compare shell
   width to foot span, belly clearance and where the feet land relative to the face. The mite
   already had eight legs. Raising the belly and bringing its forefeet inward changed the silhouette.
2. Fit `body.mesh.width`, `height` and `body.clearance` before posing. For generated parts,
   clean the shell or mound with `tools/creature_mesh.py`. Keep legs and filaments rigged.
   Set `legs.spread` and `reach` for foot placement, `knee_spread` for bend direction and
   `ankle_inset` for converging toes. Shorten the stride if feet miss the ground at full reach.
   Check planted feet, fixed segment lengths, pole contact and arcs landing on moving tips.
3. Run `python tools/creature_kit.py all SPEC --mod MOD` without `--quick` for 16 directions,
   in the background, and wait for its notice instead of polling the log. Its last line,
   `done: ...`, lists the pictures it wrote, the full log (`build/NAME-all.log`, every
   render and pack line) and the next commands.
   For the Arc Mite, test the rendered spec with
   `blender -b --factory-startup --python-exit-code 1 -P tests/blender_creature.py -- examples/arc-mite/build/arc-mite.spec.json`.
   Check `preview/*.gif` and compare `build/look.png` at zoom 1 and 3 against the
   biter and wriggler. Inspect the largest tier, icon edges, nest beside the spawner and long
   eastward shadows when facing west. Increase `render.canvas` if filaments or shadows clip.
4. Run `python tools/lint.py MOD`, then `python tools/ingame_creatures.py SPEC --mod MOD` in
   the background. Inspect day, night and `ingame/report.md`, each picture once per run. For
   power parasites, aim for walkable ground beside the mast. Verify current attachments on a
   second live network after a cut. Isolate latched targets for turret checks because walking
   mites also leave corpses. Use creature peers and the in-game report for appearance. The
   building and vehicle score bands do not cover units.

## Organic nests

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
