# Reedworks V, destroyed

![Reedworks V working (left) and the remnants it leaves (right), 64 px/tile, footprints outlined](preview/fa-reedworks-destroyed-destroyed.png)

A destroyed building leaves a corpse on the ground for 15 minutes. Every kit mod copies a
vanilla machine, so until now each Reedworks edition left the oil refinery's remnants behind.
This edition is [Reedworks V](../reedworks-v5/README.md) with remnants of its own. Its
[spec](reedworks.yaml) is four lines: it `extends` the V spec and adds `remnants:`. Earlier
editions are unchanged and load beside it.

## How the wreck is made

[`blender/wreck.py`](../../blender/wreck.py) breaks the model before the remnants render. The
render process never saves, so the .blend keeps the intact building.

- Each part is gathered with the dressings mounted on it (moss, lamps, louvres ride on their
  wall). All water goes: pools, the cascade, foam, mist.
- Parts break by class. The terraces leave broken stumps and a share of thick slabs (kit
  masonry is solid, and most of it crumbles away). Housings and tanks split and crumple; the
  tanks are crushed. Pipes snap along their length. Handwheels, ladders and gears fall whole.
- Pieces fall away from a blast point, lie on their broad side and land in the lowest of
  several nearby spots inside a rounded outline over the footprint. Bullet settles the heap.
  Pieces that slide well past the footprint are dropped, so the corpse stays off its
  neighbours.
- Broken faces become rough fracture surfaces. Soot covers everything, heavier on the pale
  limestone; metal rusts but keeps its worn edges; leaves char or burn away; lamps go dark.
- A soft dark halo with faint streaks lies around the heap, and wet stains mark where the
  pools stood.

Vanilla remnants were the reference: the oil refinery's (also 5×5), and 31 more production
buildings for the numbers. The packer bakes the shadow in as black at 0.38 opacity (vanilla
corpses have a median of 0.24 to 0.55 east of the heap) and checks the sprite against them:

| Remnants | value p05 | mean | p95 | chroma | partly transparent | heap across | sprite |
|---|---|---|---|---|---|---|---|
| vanilla (p10-p90 of 32) | 0.02-0.08 | 0.25-0.34 | 0.57-0.72 | 4.8-13.3 | 0.35-0.61 | 0.9-1.0 of footprint | |
| oil refinery | | | | | | 5.0 × 4.7 tiles | 494×458 |
| first wreck | | 0.315 | 0.73 | 5.9 | 0.68 | 7.6 tiles wide | |
| this edition | 0.026 | 0.315 | 0.592 | 7.8 | 0.389 | 5.0 × 5.6 tiles | 530×428 |

The halo matches the refinery's: 53,600 partly transparent dark pixels against 53,300, both
with a median opacity of 0.31. The heap's colour leans warm like vanilla's (red minus blue
+0.073 over the opaque pixels; vanilla +0.08 to +0.14).

The first wreck was a wide spill of pale concrete under a starburst blast mark. Settling
carried pieces well past the footprint, thresholded soot read as camouflage blotches, and
the mark reached three tiles out. The heap now lands inside a slightly inset outline with more
damping, the soot is a soft gradient, and the halo fades about a tenth of the footprint past
the heap. Seed 3 gives 70 pieces on 5 stumps and 125 chips, 2.3 m high.

Still different from vanilla: the refinery's wreck is warm rust and machinery throughout,
while this one is mostly sooty limestone slabs with copper and the green tank shell, because
that is what Reedworks is built from. The heap reaches about half a tile past the footprint
to the north, where a pipe lies.

## Mod

The generated mod adds a `corpse` prototype like vanilla's (`final_render_layer =
"remnants"`, 15 minutes, one still sprite with the shadow baked in) and points `e.corpse` at
it. The hand-written [process definition](../../mods/fa-reedworks-destroyed/data-updates.lua)
is the same as the frozen edition's, and `info.json` loads this mod after the other editions.

## Verification

- A data dump loads V, the frozen edition and this one together, with and without Space Age.
  This edition's corpse is `fa-reedworks-destroyed-remnants`; V and the frozen edition still
  leave `oil-refinery-remnants`. `tools/lint.py` reports no errors or warnings.
- `tests/test_remnants.py` covers the settings, the spec variant, the packer and the mod.
  `tests/blender_wreck.py` covers the wreck: classes, no water left, pieces inside the
  outline and on the ground, no physics left behind, sources excluded. Two fresh runs of one
  seed give identical heaps. The add-on smoke test renders a hand-made building's remnants.
- The [in-game check](ingame/report.md) kills every building early in the warmup, waits for
  the explosions to clear and shoots the corpses beside the refinery's and plain V's. Its
  report flags a building that leaves no corpse or a borrowed one, so plain V is listed there
  by design. All three died and left corpses; this edition left its own.

  The first run matched the refinery's wreck in size, brightness and fine detail but showed
  three faults: the heap read cold grey on the dirt (chroma 10.3 against 15.4), its halo
  reached about twice as far as vanilla's (shadow darkness 0.50 against 0.71), and two stray
  specks stretched the packed sprite over most of the canvas (834×590). Warmer soot and dust,
  a halo a tenth of the footprint wide and the packer's speck clean-up fixed those. A second
  run still found the shadow too dark (0.50), so the baked shadow went from half opacity to
  0.38.

  The shots in [`ingame/`](ingame/) are from the third run, on 2026-12-17:

  | | brightness mean / p95 / p99 | chroma | fine detail | shadow darkness | shadow reach |
  |---|---|---|---|---|---|
  | oil refinery | 0.29 / 0.61 / 0.72 | 15.3 | 0.094 | 0.70 | +3.36 tiles |
  | this edition | 0.32 / 0.60 / 0.80 | 11.7 | 0.093 | 0.60 | +1.52 tiles |

  Size, brightness and fine detail match. At night both wrecks go dark with no glow. Still
  off: the heap is less colourful than the refinery's (chroma 11.7 against 15.3), and the
  pale limestone slab tops are the brightest pixels (p99 0.80 against 0.72). Up close their
  soot reads as green-grey blotches where the refinery's wreck is warm rust. To rerun it (the
  game needs this Windows session on the display):

```
python tools/kit.py all examples/reedworks-destroyed/reedworks.yaml --mod mods/fa-reedworks-destroyed
python tools/ingame_shot.py mods/fa-reedworks-destroyed --destroyed --extra-mod mods/fa-reedworks-v5 --compare oil-refinery --entity fa-reedworks-v5 --entity fa-reedworks-destroyed --frames 4 --every 10 --out examples/reedworks-destroyed/ingame
```

## Reuse

Add `remnants: true` (or settings, see [SPEC](../../docs/SPEC.md#remnants-destroyed)) to any
building spec, or write a variant that `extends` it. Iterate on the corpse alone with
`python tools/kit.py render SPEC --configs remnants` and `pack SPEC --configs remnants`
(about 90 seconds for a 5×5). In the Blender add-on, tick **Remnants** in the Entity panel. Set
`fa_wreck` on an object (`masonry`, `shell`, `vessel`, `line`, `piece`, `attached`, `remove`)
or a material (`water`, `foliage`, `masonry`, `metal`, `skip`) where the default break is wrong.
