# Creatures: units, corpses and nests

`tools/creature_kit.py` makes a vanilla-style creature from one YAML spec: a jointed arthropod
modelled, rigged and animated in Blender, its run, feed and death clips in 16 directions, a nest,
and a mod whose tiers share one sheet at different scales and tints, like vanilla's biters. A
behaviour script from `tools/creature_behaviors/` becomes the mod's `control.lua`. The worked
example is the [arc mite](../examples/arc-mite/arc_mite.yaml), a pest that drains power from
electric poles, packaged as [mods/fa-arc-mite](../mods/fa-arc-mite).

```
python tools/creature_kit.py new    examples/my-bug/my_bug.yaml --legs 3 --ref examples/my-bug
python tools/creature_kit.py all    examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite
python tools/creature_kit.py render examples/arc-mite/arc_mite.yaml --only icons,run --quick
python tools/creature_kit.py look   examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite
python tools/ingame_creatures.py    examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite
```

`new` writes a starter spec that renders, packs and builds a mod as written, so a creature starts
at form and likeness. It asks for the walking leg pairs (`--legs`, default 4), the small tier
against a small biter (`--size`, default 1: the arc mite's 1.35-tile body) and the body's
width, dome height and belly clearance as shares of its length (`--width 0.6 --height 0.3
--clearance 0.22`). The starter is the lofted body on a narrow stance, with legs sized for every
run pose and the brace on the pole. It has no filaments, a brood nest about a biter spawner's size,
three tiers and the power-parasite behaviour. With `--ref FOLDER` from `kit.py ref IMAGE --out
FOLDER --creature` it takes `palette:` from the card's colours and writes `reference:`. The
features come from `--features "a; b"`. It never overwrites a file.

`render` runs Blender (`BLENDER_EXE`): about 4 minutes with `--quick` (4 directions, 24 samples),
about half an hour in full on an RTX 3060. `pack` packs every clip with `tools/spritesheet.py`
and writes the icons. `mod` writes `info.json`, `config.lua`, `data.lua`, `settings.lua`,
`control.lua` and the locale. `look` writes `build/look.png`: the run cycle at zoom 1 and 3 beside
the small biter and small wriggler, each tier, the feeding pose and the corpse by day and night,
and the nest beside a biter spawner. It also writes slow-motion GIFs of the packed clips
to `preview/`. A mod built from `--quick` renders has 4 directions; render
again without it before you ship.

## What vanilla ships (measured from Factorio 2.1)

| Asset | Format |
|---|---|
| Unit | `run_animation` with 16 directions of 16 frames (biter) or 21 (wriggler): main, one or two tint masks and a shadow. The biter sheet is drawn for the biggest tier; the small biter shows it at scale 0.25 (128 sheet pixels per tile, about 1.6 x 1.9 tiles on screen). The wriggler's is 0.36. |
| Speed | `distance_per_frame` is the stride over the loop: a small biter moves 0.2 tiles per tick at 0.125 per frame, so its legs keep up with the ground. |
| Brightness | Small biter: value p5 0.10, mean 0.37, p95 0.77. Small wriggler: 0.19, 0.42, 0.72. |
| Corpse | The death clip as a 16-direction `corpse`, flags `corpse-decay`, `final_render_layer = "lower-object-above-shadow"`. |
| Spawner | 4 variations of a 7-frame idle loop, 520 x 376 frames at scale 0.5, a 4.4-tile collision box. |

Wube's method ([FFF notes](FFF_NOTES.md), posts 268, 279, 424, 425): the walk loop is tuned to the
in-game speed so the feet don't slide; legs bend at hip and knee instead of stretching; a modular
shell under tint masks lets one sheet serve every tier; and creatures stay close to things that
could have evolved on Earth.

## How the kit builds one

- **Model** (`blender/fakit/creature.py`). The body is a domed superellipse loft; the plates over
  it are shingled shells hinged at their front edge, each with a skirt that juts out at its rear
  corner like an isopod's. The head carries eyes in rimmed sockets (on its sides, or small on the
  face, or as beads beside the fangs' roots), optional beaded antennae, a pair of palps (beaded,
  optionally hairy with a hooked claw, or armoured like short legs ending in a point) and between
  them a siphon or a pair of crab-like fangs (chelicerae) that hang under the face, their hooked
  tips crossing, and swing forward to stab while feeding. Each leg has a mite's six rigid
  armoured segments (coxa, trochanter, femur, genu, tibia, tarsus): each has a neck that sits in the
  previous segment's flared cuff, and short spines; the genu is the knee cap, a dark membrane rings
  the other joints, and the tarsus is two beads ending in two big hooked talons and a small one
  between them, or one bead tapering to a long dark point with a spur under it. Long pale
  bristles can cover every segment. A pose the legs cannot reach (too far, or folded tighter than
  femur and shin allow) keeps every segment's length: the foot misses its mark instead. The legs
  are posed every frame by two-bone inverse kinematics (femur, then genu and tibia in line), so
  they never stretch. The plates are the tintable shell (`fa_mask`). Its copper is hammered and
  pitted, with tarnish, verdigris crusted in patches and recesses, and bare copper rubbed bright on
  the raised edges. Filaments rise from ringed sockets in rows across the plates, sweep back and
  end in a bulb; they glow faintly. Arcs jump between the filament tips: fresh jagged meshes on
  every frame, pure light, so they land only in the glow layer.
- **Run** alternates diagonal leg groups (a tetrapod gait with four pairs, an insect's tripod with
  three) with a small wave from front to back. A planted foot moves back exactly `stride / frames`
  per frame, and the mod sets `distance_per_frame` to the same number. `tests/blender_creature.py`
  checks both, and that no segment changes length.
- **Feed** braces the front legs against the pole. The filaments lift with each pulse
  and the arcs follow their moving tips. Lofted bodies also pump their plates. Each
  direction becomes a variation of a `simple-entity-with-force`; the script picks the one that faces
  the pole and places it so the wall meets the pole's side.
- **Death** spasms, drops, rolls and curls the legs; its last frame is the corpse.
- **Nest** renders at 64 px per tile in four orientations. The Arc Mite's mantle breathes
  above fixed roots. Brood sacs swell in sequence and cracks flash as current passes
  between copper spines. The script creates hatchlings as separate units.
- **Size**: the spec's lengths are model units; `render.size` scales the whole scene (creature and
  nest) to tiles, so proportions stay put while the creature grows. The arc mite uses 1.65.
  Its small tier has a 1.35-tile body, with the legs extending beyond it on both sides.
- **Generated parts.** A shell or a nest can come from local image-to-3D instead of the loft
  (see [Generated parts](#generated-parts)); legs, whiskers, eyes, antennae, the siphon, caps,
  cracks and arcs stay the kit's so they can move and glow.
- **Sheets** are packed at `render.px_per_tile` (96 for the mite). Tier `scale` multiplies the
  sprite scale and shift, like vanilla's `scale * 0.5`. At zoom 2 the big mite draws at
  1.2 screen pixels per sheet pixel. Use 128 px per tile for extra close-up detail.

## The spec

See [arc_mite.yaml](../examples/arc-mite/arc_mite.yaml); every key left out takes the default in
`creature.py`'s `DEFAULTS`.

- `render.size`: tiles per model unit (see above); `render.canvas` is in model units.
- `body`: `length`, `width`, `height` in model units at tier scale 1, `plates` (plate edges from front
  `1` to rear `-1`), `skirt` (how far each plate's side lobe overhangs the legs). Or `body.mesh`:
  `file` (a shell PLY, relative to the spec), `length` (head to tail) and optional `shift` along y.
  Set `body.mesh.width` and `body.mesh.height` to fit an oval abdomen independently of its
  length. Omitted dimensions retain the mesh proportions. `body.clearance` sets belly height.
- `head`: `length`, `width`, `antenna` (`0`: none) and `antenna_segments`, `palp` (the palps'
  length), `palp_style` (`beads` or `armoured`), `palp_radius`, `palp_at` (the roots: out from
  the midline, back from the mouth), `palp_claw` (a hooked claw on a beaded palp's tip, its size;
  `0`: none), `mouth` (`siphon` or `fangs`), `probe` (the siphon's reach when feeding, or the
  fangs' length) and `probe_radius`. `eyes` is `side`, `front` or `fangs` (beside the fangs'
  roots); on a generated shell `eye_at` places `side` and `front` eyes: along the head from the
  neck and up its side, or across the face (share of its half width) and up it.
- `legs`: `pairs`, `at` (hip positions along the body, neck or head `1` to tail `-1`), `spread`
  (degrees forward from straight out), `reach` (hip to foot, in plan), segment lengths `coxa`,
  `trochanter`, `femur`, `genu`, `tibia`, `tarsus`, `radius` (the femur's), `knee_up`, `hair` (the
  bristles' length in leg radii; `0`: none), `claw` (`talons` or `point`), `talon` (their size). The tarsus reaches out at about 40°,
  so keep `reach` short enough that the stride's ends stay within femur plus tibia: the run clip
  warns about any pose out of reach. For a narrow stance like the arc mite's, set
  `legs.knee_spread` in degrees per pair to keep knees facing outward as feet swing
  beneath the hips. This seats the hips on the underside of a mesh shell. Set
  `legs.ankle_inset` per pair to the horizontal distance from ankle to toe, positive
  for inward-pointing toes. Its magnitude must be at most the tarsus length.
- `filaments.plates`: which plates (from the front) carry a row of filaments; `per_plate` how many
  in each row, `offset` how far out from the midline its ends are (share of the half width),
  `length`, `radius`, `bulb` (the glowing tip, times the radius). `arcs.run`, `arcs.feed`: fewest
  and most arcs per frame.
- `palette`: `copper_dark`, `copper`, `copper_light`, `tarnish`, `verdigris`, `verdigris_light`,
  `belly`, `joint`, `eye`, `hair`, `talon`, `filament`, `glow`. `tarnish` (top level) is how far the
  tarnish patches go toward `palette.tarnish`; `verdigris` how much of the copper is crusted (0 to
  1), `wear` how bright the rubbed edges are (0 to 1), `roughen` how much gloss goes; `crevice` is
  the brightness left in the copper's deepest crevices and
  `crevice_reach` how far (model units) the shading looks for cover. `nest.palette`: `egg`, `egg_light`, `crack`, `resin`, `resin_light`, `bead`,
  `cap`.
- `gait`: `frames`, `stride` (tiles per loop), `lift`, `duty`, `wave`. `feed.frames`,
  `death.frames`, `nest.frames`, `nest.variations`, `nest.radius`, `nest.health`.
- `tiers`: `name`, `scale`, `health`, `speed` (tiles per tick), `drain` (`300kW`, `1.2MW`),
  `shell_tint` and `shell_alpha` (the mask layer), `glow_tint`, `min_evolution`.
- Set `nest.form: brood` for the living dome. Set `hide`, `hide_light`, `root`, `root_light`,
  `egg`, `egg_light` and `cap` in `nest.palette`. The roots extend beyond the collision
  box, so check clearance and shadow edges in all four orientations. Omit `form` for
  resin-bound eggs or an imported mound.
- `nest.mesh`: `file` (a mound PLY from `creature_mesh.py mound`, with its `.json` beside it) and
  `fit` (share of `nest.radius` its widest half spans).
- `behavior.type` picks `tools/creature_behaviors/<type>.lua`; the other keys go to its
  `config.lua`.

## Generated parts

When the lofted body cannot match a reference, generate the rigid parts locally and let the kit
rig, light and animate them. The arc mite's shell and original egg mound were made this way.
The current nest is procedural. The original mound remains a test fixture.

1. **Image to mesh.** Cut the reference out onto white (`examples/local-3d/whiteout.py`). Paint out
   anything that must not be in the mesh (the mound's reference had small bugs on it: an inpaint
   with Flux-2 klein, prompted for resin and beads). Generate with Hunyuan3D-2 in ComfyUI
   (`examples/local-3d/step3_hunyuan.py`, octree 320-384, two or three seeds). It gives shape only.
2. **Shell** (`tools/creature_mesh.py shell GEN.glb OUT.ply`). A morphological opening of the
   voxelized mesh drops everything thin (legs, hairs, antennae, mouthparts), the original detail
   near the core is kept, a flat floor is cut just under the plate skirts (no leg stubs, no sagging
   belly) and the surface is rebuilt watertight, then moved back onto the original along its
   normals so seams and pits stay crisp. Output: head toward +Y, floor at z = 0. `--head` says
   where the generator put the head: `+x` from a side view, `+z` (toward the image's viewer) from a
   front or 3/4 view. Where the reference has hairs or filaments, the margin keeps their stubs:
   `--despike 0.025` opens them away and leaves the plate rims. `--relief 3` deepens grooves the
   generator drew shallow (plate seams, the rim under a hood) and barely grows bumps. Thick
   generated legs survive the opening as stubs: raise `--radius`. The arc mite's shell, from a
   front view: `--head +z --radius 0.13 --despike 0.025 --relief 3`.
3. **Mound** (`tools/creature_mesh.py mound GEN.glb OUT.ply`). Floating debris goes; relief at three
   scales labels resin (hollows, the ground skirt) and beads (small bumps in hollows) as vertex
   colours, and finds the egg tips (the highest point within an egg's radius, seen from above).
   The kit gives each label a material, seats copper caps on the tips and runs cracks and arcs
   between them.
4. **Spec.** Point `body.mesh` and `nest.mesh` at the files, fit `length` and set legs to the
   reference (the arc mite has an adult mite's four pairs). The shell is measured where the
   lofted body had numbers: its half-width, skirt height and neck place the hips, its seams the
   filament rows, ray casts the eyes, antennae, palps and the siphon or fangs.

The mesh tools need `pip install -r requirements-mesh.txt`; rendering does not. Check the shell
and mound in clay before rendering: generated meshes vary a lot between seeds.

## The power parasite

`tools/creature_behaviors/power-parasite.lua` is the arc mite's behaviour:

- The mites have their own force, at cease-fire with every other force, so they never attack;
  biters leave them alone, and your turrets shoot them.
- A mite walks to the nearest pole within `seek_radius` whose network is live (it produced power in
  the last five seconds) and has room (`per_pole`). It latches on and becomes a feeding entity that
  turrets still target.
- Each latched mite adds a hidden electric consumer with the tier's `drain` on the pole's own force,
  so the drain shows in the network's statistics under the mite's name. Every half second the script
  reads how much of it was delivered; after three checks with almost nothing, the mites let go and
  look for another network.
- A pole's cluster glows with a light whose brightness grows with the number of mites and flickers
  with the current they draw; each drain hums.
- After `split_after` seconds of feeding, a mite splits in two or, with `egg_chance`, lays a nest
  near the pole (at most `nests_per_area`).
- Nests erupt near poles that draw them: big poles and substations, long lines, busy networks, no
  turrets nearby and no players within 32 tiles. A nest hatches `brood_min` to `brood_max` mites
  every `hatch_after` seconds while live current is in reach. Map settings switch spawning off and
  set the interval, the limit and the split time.

`tools/ingame_creatures.py` checks each of these in a throwaway profile and writes `report.md`
with the screenshots.
