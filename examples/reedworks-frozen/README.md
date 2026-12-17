# Reedworks V, frozen

![Reedworks V idle (left) and frozen (right), first frame at 64 px/tile](preview/fa-reedworks-frozen-frozen.png)

With Space Age, a building that needs heating freezes on Aquilo once it runs out of heat. The game
stops it, resets its animation and draws `graphics_set.frozen_patch` over it. This edition is
[Reedworks V](../reedworks-v5/README.md) with such a patch. Its [spec](reedworks.yaml) is four
lines: it `extends` the V spec and adds `frozen:`. Earlier editions are unchanged and load
beside it.

## What freezes

The rig renders the patch from the first frame in two sub-passes ([`blender/frost.py`](../../blender/frost.py)):

- the model frozen, lit like the main sprite, and
- a coverage mask that becomes the patch's alpha, so the paint shows through wherever nothing froze.

Vanilla's frozen refinery was the reference: snow in crisp caps on upward faces, sparse
hoarfrost specks on the sides, small icicles under rims and metal still showing. Here, snow
lies where a face points up and is open to the sky; overhead cover keeps it off. Icicles hang
where a downward face meets a side wall, never longer than the room below. Leaves dull toward
frost-bitten olive.

The water stops with the machine. Both pools turn to cracked ice. The cascade no longer
falls: its sheet, foam and spray leave the frozen render, and a ragged fringe of ice spikes
hangs from the lip instead, the last water frozen where it left the edge. Mist leaves too.

Snow and ice match vanilla's brightness. On the patch's solid pixels, median / 90th / 99th
percentile brightness is 0.66 / 0.77 / 0.87, against vanilla's 0.67 / 0.80 / 0.85. The first
version clipped to white (0.99 median) and read much heavier than vanilla on Aquilo.

## Mod

The generated mod adds `heating_energy` (200kW, like the 5×5 refinery) only when the freezing
feature is on; without Space Age the game rejects the key. A generated
`data-final-fixes.lua` copies the frozen pipe covers that Space Age gives the refinery. The
hand-written [process definition](../../mods/fa-reedworks-frozen/data-updates.lua) defines the
shared clean-water recipe only if no other edition has, and `info.json` loads this mod after
them.

## Verification

- A data dump loads all seven Reedworks mods together, with and without Space Age. With it, the
  frozen edition has 200kW heating, its patch, `reset_animation_when_frozen` and frozen pipe
  covers on both ports.
- `tests/test_frozen.py` covers variants, the packer and the mod. `tests/blender_frost.py`
  covers the rig: icicles, material roles, the stopped cascade (sheet and foam hidden, spikes
  from its lip short of the pool) and a clean restore.
- The [in-game check](check.lua) on Aquilo, beside the vanilla refinery and plain V. The
  refinery and this edition freeze; plain V, which has no heating, keeps working. At night
  the frozen edition goes dark like the frozen refinery, with no lamp and no lit water.

  | Frozen, day shot | Brightness mean / p95 / p99 | Chroma | Fine detail vs refinery | Pixels moving |
  |---|---|---|---|---|
  | oil-refinery | 0.42 / 0.83 / 0.88 | 6.3 | 1.00× | 0.6% |
  | this edition, first run | 0.54 / 1.00 / 1.00 | 6.0 | 1.96× | 6.9% |
  | this edition, now | 0.37 / 0.84 / 0.91 | 7.3 | 1.28× | 0.0% |

  The first run found two faults. The snow clipped to white, and the always-on layer kept
  swaying under the patch because it used `constant_speed`. The snow is now calibrated to
  vanilla's, and a frozen building's ambient layer follows the machine's clock, which stops
  at the frame the patch was drawn from. In the second run the cascade shows as ice spikes
  under the lip with no falling sheet.

  Vanilla's snow is crisper: white flecks against dark rust. Ours sits on light concrete, so
  its caps show less contrast. Run the check with:

```
python tools/kit.py all examples/reedworks-frozen/reedworks.yaml --mod mods/fa-reedworks-frozen
python tools/ingame_shot.py mods/fa-reedworks-frozen --planet aquilo --extra-mod mods/fa-reedworks-v5 --compare oil-refinery --recipe basic-oil-processing --entity fa-reedworks-v5 --entity fa-reedworks-frozen --setup examples/reedworks-frozen/check.lua --tile snow-flat --warmup 900 --frames 8 --every 10 --out examples/reedworks-frozen/ingame
```

`layout.json` records `frozen` for each building.

## Reuse

Add `frozen: true` (or settings, see [SPEC](../../docs/SPEC.md#frozen-patch)) to any building
spec, or write a variant that `extends` it. When Reedworks VI is finished, pointing `extends`
at its spec gives a frozen VI. In the Blender add-on, tick **Frozen Patch** in the Entity panel
and set a material's `fa_frost` property to `ice`, `foliage` or `skip` where the default
(`surface`) is wrong. An object's `fa_frost` (`fall`, `splash` or `keep`) says what moving
water does when it stops, where its shape gives the wrong answer.
