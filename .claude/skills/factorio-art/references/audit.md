# Audit

Choose the matching input. Add `--out DIR` to keep runs separate.

| Input | Command |
|---|---|
| Built kit entity | `python tools/score.py SPEC --mod MOD` |
| Transparent frame | `python tools/score.py --image FILE.png --kind building --tiles 3x3` |
| Packed mod | `python tools/score.py --mod MOD --entity NAME` |
| Game entity | `python tools/score.py --entity NAME` |
| Sprite definitions of any mod | `python tools/lint.py MOD` (folder, zip or built-in name) |

Both `score.py` and `lint.py` print compact summaries to stdout by default while writing full
reports to disk; pass `--full` to print the full markdown report.

For PNGs use the actual kind and tile size, 64 px/tile, no glow, tint or baked shadow.
Add `--shadow FILE.png` for a separate same-canvas shadow. Bundled numeric peers work offline.
Placement requires a prototype. For trusted mods repeat `--mod` for dependencies. Factorio
runs their data-stage Lua.

For vehicles, use `--heading N|NE|E|SE|S|SW|W|NW` to select a sheet view or describe a PNG.
Compare matching headings. Diagonal views adjust the outline floor. The interior floor
also adjusts when a one-pixel brightness change inside the body exceeds 80% of full scale.
Check `interior_calibration` in the JSON. Non-north views skip footprint checks.

## Inspect and report

1. Inspect `NAME-scored.png` at full size before interpreting numbers. Check frame zero for
   missing layers, offsets and draw order. For unsupported layouts use a composited PNG.
   Motion, placement and runtime effects still need in-game verification.
2. Open `scorecard.md` and `where.png` under the spec's `score/` or `score/NAME/` by default.
   Address lighting, shadow and footprint failures first. Red marks straight lines, green
   straight outlines, magenta hard edges, yellow highlights, purple fine detail, orange warm
   accents and cyan cool colour.
3. Compare the same peers and `band_profile`. Defaults use 26 stationary entities or six vehicles.
   Keep the default vehicle group for calibrated bands. Explicit `--peer NAME` lists use
   standard ranges. Even vanilla peers miss bands. Check [calibration](../../../../docs/CALIBRATION.md)
   for false alarms or [scoring limits](../../../../docs/WORKFLOW.md#score-and-iterate) as needed.
4. Report visible gaps, outliers, failed and untested checks separately. For batch runs extract
   `off`, `rules_failed` and `rules_untested` from `scorecard.json`. Use [metric fixes](metric-fixes.md)
   for relevant recommendations. If asked to change the art, continue with [Create](create.md).

## Check motion and reference fidelity

Reedworks I and II both scored 16/17. In I the falling tracers hid a completely static pool.
In II the same sampled area changed across 98.9% of its pixels. A still score cannot rank
artistic quality or prove motion. Compare the same crop, scale, lighting and process state.
Check the silhouette, material hierarchy and flow path against the original concept as well.

For animated buildings use `ingame_shot.py --keep-frames` over a full cycle. Include an idle
copy and a supplied copy. Verify statuses and setup errors in layout.json. Sample separate
interior regions for the water, the impact zone, vegetation and the plume, avoiding moving
occluders. Run `python tools/check_motion.py SPEC CAPTURE` with [motion_checks](../../../../docs/REFERENCE.md).
Inspect the loop seam, cadence and noise visually. Pixel changes alone can be shimmer.
The still scorer excludes production-only overlays. Label the state being evaluated.

Use `--map motion.png` on the motion check to see changes in red and probes in cyan.
If every probe misses by the same amount, check capture alignment first. An odd total
row width used to shift all samples by half a tile when the game snapped entities to
the grid. Regenerate those captures with the grid-aligned harness before tuning probes.
On Reedworks III the idle copy's roof ivy overlapped the plume probe, and the sloping
waterline crossed the fall probe. Look at the idle map first. Move contaminated probes to
the exposed part of the same feature and keep identical offsets in both states. Keep the
threshold fixed. If there is no exposed area, inspect the isolated layer instead.

Compare with peers of similar construction even if all bands pass. On dense equipment
check whether the rails and seams compete with the silhouette at 32 px/tile. Try reducing
`pack.clarity` and `pack.edges` on the same renders, then recheck the actual game sprites.

## Lint the definitions

`tools/lint.py` checks how a mod defines its sprites, not how they look: missing files, sheets
over 8192 px, frame grids that miss the image, scale and shift off the pixel grid, shadow and
glow flags, masks, icon sizes, loop seams and oversize sprites. Run it on a mod before scoring
it. Read `lint/NAME/lint.md` and fix errors first. Warnings are likely bugs and notes are
choices to check. Stdout prints a compact summary plus errors/warnings; pass `--full` for
all notes too. Vanilla `base` and `space-age` report no errors and no warnings. Rules, sources
and calibration are in [LINT](../../../../docs/LINT.md).

Optional `--critique` sends the sprite and brief to Gemini. `--blind-ingame DIR` also shares
a vanilla peer crop from the in-game comparison.
