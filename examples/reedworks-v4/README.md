# Reedworks IV

![Reedworks III on the left and IV on the right](ingame/v3-v4.gif)

III and IV share a 5×5 footprint, camera, lighting, pipe locations, recipe and animation timing. The [four versions](ingame/v1-v2-v3-v4.gif) can run together. Each takes 100 water from the left and produces 100 purified water on the right every two seconds at full power. The paired panels and sight glasses are visual details. The machine needs 300 kW from the grid. The mod includes no consumer for its product.

## Material study

The source concept has long damp streaks beneath roof gardens, corrosion near steel joints and distinct plants clustered at changes in level. IV keeps open areas of light concrete between those features. The close comparison above uses the same framing and terrain scale.

- **Concrete.** Runoff descends from wet seams. Low moss follows the slab joints. Mineral scale breaks up the clean pool edges.
- **Metal.** Rust collects below the vessel straps, along folds in the shed and near the header bends. The grip surfaces of the valve wheels catch the light. Patina is confined to small patches of exposed metal.
- **Planting.** Eight rooted clusters combine divided and broad leaves with low cushions and hanging ivy. The large leaves on the lower left rim remain visible against dark water. The narrower leaves fill sheltered seams.

The [72-part spec](reedworks.yaml) locates 37 wear zones. Each uses a named surface, a local centre and three radii. The [reusable guide](../../docs/REFERENCE.md#placing-wear-and-vegetation-from-a-reference) includes a smaller example.

## In-game assessment

![Refinery, chemical plant, working IV and unfed IV at 32 pixels per tile](ingame/peers.png)

I rate IV **9/10 for this brief**. At play size, the broad leaves against dark water and the moss following the slab edges bring back the damp, overgrown character of the source. At full size the clearest metal changes are the two-tone pump roof and the weathered lift pipe on the left. The original still has a wider overhang and a more irregular canopy. The refinery has stronger highlights, and the chemical plant's yellow housing is easier to pick out in a crowd. IV's pale plume sometimes blends into the roof.

| Same [daylight capture](ingame/report.md) | Mean brightness | Chroma | Fine detail |
|---|---:|---:|---:|
| Oil refinery | 0.34 | 13.9 | 0.101 |
| Chemical plant | 0.33 | 16.7 | 0.089 |
| Reedworks III | 0.36 | 12.2 | 0.129 |
| Reedworks IV | 0.34 | 13.6 | 0.131 |

Both III and IV pass 7/7 rules and 17/17 still-image bands. IV has more colour variation with little increase in measured fine detail. The rating is a visual judgment. The still audit excludes the working waterfall and mist.

In Factorio 2.1.25 all ten motion checks passed. Ivy, fern and pool ripples persist when the input runs dry. The exposed fall and mist samples each showed zero changed pixels on the unfed copy. Sprite lint reported zero errors or warnings. The game generates smaller icon levels and the mod inherits pipe covers and circuit graphics. The comparison uses capped ports and does not test a wired circuit network.

## Reproduce the comparison

Keep the authored [process definition](../../mods/fa-reedworks-v4/data-updates.lua) and locale when rebuilding. Run from the repository root with the three earlier mods present.

```sh
python tools/kit.py all examples/reedworks-v4/reedworks.yaml --mod mods/fa-reedworks-v4
python tools/lint.py mods/fa-reedworks-v4
python tools/score.py examples/reedworks-v4/reedworks.yaml --mod mods/fa-reedworks-v4
python tools/ingame_shot.py mods/fa-reedworks-v4 --extra-mod mods/fa-reedworks --extra-mod mods/fa-reedworks-v2 --extra-mod mods/fa-reedworks-v3 --compare oil-refinery --recipe basic-oil-processing --entity chemical-plant --entity fa-reedworks --entity fa-reedworks-v2 --entity fa-reedworks-v3 --entity fa-reedworks-v4 --entity fa-reedworks-v4 --setup examples/reedworks-v4/check.lua --frames 24 --every 5 --keep-frames --out examples/reedworks-v4/build/comparison
python tools/check_motion.py examples/reedworks-v4/reedworks.yaml examples/reedworks-v4/build/comparison --map examples/reedworks-v4/build/motion.png
```

The [setup](check.lua) checks the fluid recipe, rejects crude oil and keeps the final copy unfed. See [day](ingame/day.png), [night](ingame/night.png), [animation](ingame/anim.gif), [motion measurements](ingame/motion.txt) and the [still audit](score/scorecard.md). Cyan boxes on the motion map sample the changing pixels shown in red.

![Working and unfed IV](ingame/motion.png)
