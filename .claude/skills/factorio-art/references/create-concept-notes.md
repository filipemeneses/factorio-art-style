# Concept-to-building lessons (from Reedworks)

Read when matching a single concept image or refining surface aging, overhangs, pipe routing,
service lights or mist. Pair with [From a single concept](../../../../docs/REFERENCE.md), one
linked section at a time (`python tools/section.py LINK`). Keep the baseline and say what still
falls short when scores pass.

- For pools, basins and falls, use [physical water](../../../../docs/REFERENCE.md#water-that-reads-as-water).
  Lay vanilla `water` tiles beside the machine in the check scene and compare with
  `tools/measure_water.py`: hue, contrast, fine detail and frame-to-frame change.
- For damaged concrete, check the [chip placement guide](../../../../docs/REFERENCE.md#chipped-silhouettes-and-quieter-surfaces).
  Cut across a visible edge, omit seams that would bridge the gap and verify the
  silhouette in clay. Simplify repeated details before tuning texture damping.
  Compare against the same vanilla peers at both zooms and check thin moving parts.
- Record the source's distinctive relationships before choosing primitives. Preserve overhangs,
  negative space, mass ratios and plant growth patterns while correcting the camera and ports.
  Sketch the material path from inlet to outlet. Make at least one change of state visible.
- In the concept, peer and render comparison at 64 and 32 px/tile, look for missing depth,
  repeated motifs, implausible joins and dominant straight edges.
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
