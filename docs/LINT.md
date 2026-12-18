## Lint the sprite definitions

[`tools/lint.py`](../tools/lint.py) checks how a mod defines its sprites: the files, sizes,
frame grids, flags and icons the engine reads. It works on any Factorio 2.x mod, not only kit
output. It needs Factorio installed but opens no window.

```powershell
.venv\Scripts\python tools/lint.py mods/fa-chemical-works
.venv\Scripts\python tools/lint.py path\to\some-mod_1.2.3.zip --extra-mod path\to\its-dependency
.venv\Scripts\python tools/lint.py base --entity assembling-machine-2 --entity gun-turret
.venv\Scripts\python tools/lint.py space-age --no-pixels
```

The tool runs the game's data stage through `tools/gamedata.py` (`factorio --dump-data`, cached
in `.cache/gamedata/`), once with the mod and once without it. It sees the final prototypes
after every `data-updates` and `data-final-fixes`, and it knows which entities the mod adds. It
also checks vanilla entities whose graphics use the mod's files, as in a reskin. `--entity NAME`
checks only the named entities. A built-in mod works as the target too. For `base` there is no
run without it, so the tool picks the entities that use `__base__` files. Use trusted mods: the
game runs their data-stage Lua.

For each entity it walks every sprite, animation and icon definition: `graphics_set`, working
visualisations, turret states, vehicle animations, pictures, water reflections and the icons of
the entity and its item. It writes `lint/NAME/lint.md` and `lint.json` (or `--out DIR`). The
Markdown is a table of severity, rule, entity, key path, file, problem and fix. A problem found
at several keys is one line. The JSON lists every key, plus how far each entity's visible sprite
reaches past its selection box (`extents`, in tiles). The exit code is 1 on any error, 2 with
`--strict` and any warning, and 3 if the data stage fails. `--no-pixels` skips the checks that
decode images: `base` then takes seconds instead of about two minutes.

Severities: an **error** means the game refuses the sprite or draws it plainly wrong. A
**warning** is a likely bug. A **note** (info) is a choice to check, or something vanilla also
does. The art rules (pixel grid, flags judged by content, masks, size) apply only to player-built
entities on the grid and to vehicles, and only to body layers. Reflections, circuit connectors,
connection tilesets, integration patches, remnants, UV maps and light textures are left out.

Frame layouts follow the prototype docs and were checked against vanilla sheets. Rotated
animations with `line_length` 0 put one direction per row (gun turret raising). Rotated stripes
tile frames × directions in bands (car, character). With `filenames`, each file holds
`lines_per_file` lines of `slice` (else `line_length`) pictures, and the game opens only the
files those reach. A `frame_sequence` reads only the frames it names, so the sheet may hold
fewer than `frame_count` (cryogenic plant), but `frame_count` stays the stride between
directions (worms read 9 of 10 frames each). `duplicate_first_direction` is not in the docs:
vanilla's railgun turret uses it on sheets that hold one direction's frames, so every
direction reads those.

| Rule | Severity | Checks | Source |
|---|---|---|---|
| `missing-file`, `unknown-mod`, `unreadable-file` | error | Every image a sprite or icon names opens. | |
| `frame-size` | error | Frame width and height within 0–4096 px. | Prototype docs, `SpriteSource` |
| `image-too-wide` | error | Image width at most 8192 px. | Prototype docs, `line_length`: the engine limits input files to 8192 px wide |
| `image-too-tall` | warning | Image height at most 8192 px. | The docs state the limit for width only. No vanilla sheet is taller than 8192 px (rails are exactly that). |
| `animation-length` | error | `frame_sequence` at most 255 frames. | Prototype docs, `AnimationFrameSequence` |
| `flag-conflict` | note | More than one of `draw_as_shadow`, `draw_as_glow` and `draw_as_light`. | Prototype docs: shadow wins over glow, glow over light |
| `outside-image` | error | Every frame that `frame_count`, `frame_sequence`, `line_length`, `direction_count`, `variation_count`, `stripes`, `filenames`, `slice` and `lines_per_file` address lies inside its image. | The game refuses to load such a sprite. |
| `filenames` | error, note | With `filenames`: `lines_per_file` is set and there are files for every frame (error). Files past the last one read are never opened (note). | Prototype docs, `Animation::filenames`. Vanilla's big volcanic rock lists a 17th file for 16 variations, and the file doesn't exist. |
| `grid-mismatch` | warning, note | The image is a whole number of frames. A warning when the leftover pixels split evenly over the columns or rows read: the frames are really wider or taller and the animation drifts. Otherwise a margin (note). | |
| `unused-frames` | note | The sheet holds more frames than the definitions read. A short `frame_count` that cuts a loop also shows as `loop-seam`. | Vanilla has two (rocket silo steam, belt reader). |
| `scale-grid` | warning | `scale` gives 32, 64 or 128 sprite px per tile, so pixels land on the screen's grid. | |
| `low-res` | note | Scale 1, 32 px per tile. | Vanilla grid entities: scale 0.5 on 1524 body layers, 0.25 on 36, 1 on 17 |
| `shift-grid` | note | The frame's top-left corner lands on the 64 px/tile grid. The fix gives the corrected `util.by_pixel`. | Vanilla: 1504 of 1524 HR body layers (98.7 %). Wube offsets odd sizes by half pixels. |
| `shadow-flag` | warning, note | An all-black layer drawn as a normal sprite. A warning when its mean alpha is above 0.5 or the file is named like a shadow; soft black (an overlay) is a note. | All 427 vanilla shadow layers are all black, mean alpha median 0.94 (5th percentile 0.56). Darkening overlays: 0.14–0.38. |
| `light-flag` | error, warning | A mostly opaque black layer with bright pixels, drawn with the normal blend: a black box. An error when the file is named like a light or glow. | Vanilla additive layers are opaque rectangles, 81 % black. |
| `no-alpha`, `empty-layer` | warning, note | A body layer without alpha (a warning when the frame border is a flat background), or with no visible pixel. | Vanilla's oil refinery has an opaque patch (note). |
| `layer-cycle`, `layer-speed` | warning, note | Layers of one animation cover the same cycle (`frame_count` × `variation_count` × `repeat_count`); `animation_speed` is set once. | Prototype docs, `Animation::layers`: only the first layer's speed is used |
| `mipmap-animation` | note | `mipmap_count` on an animation. | Prototype docs: only loaded for icons |
| `loop-seam` | warning | The step from the last frame to the first is at most 3× the median step between frames (`--seam-ratio`). One-shot and state animations (opening, raising, warm-up, connections, indicators), flickers between two pictures, direction sheets and shadows are skipped. | |
| `no-mask` | warning | No `apply_runtime_tint` layer where at least half the vanilla entities of the same type have one. | |
| `oversize` | warning | The visible sprite reaches past the selection box (left, right or below) by more than 1.6 tiles or half the box's shorter side. Vehicles are compared with the circle round their box, and `east` and `west` pictures with the turned box. Rails, turret heads, pipe pictures (drawn at each pipe connection), effect textures, shadows, glows and shadows baked into the picture are left out. | Vanilla `base`: at most 1.52 (train stop, over its track), then 1.06 (steam engine) |
| `sprite-offset` | error | The visible sprite overlaps the selection box. | |
| `gui-crop` | note | The sprite rises above the box by more than `drawing_box_vertical_extension` + 1 tile, so the entity GUI and tooltip crop it. | Prototype docs. Vanilla sets the extension on only 41 entities. |
| `icon-missing` | error | A placeable entity has `icon` or `icons`. | Prototype docs |
| `icon-size` | error, warning | The file is `icon_size` tall and `icon_size` wide, plus half as much for each mipmap level (error). `icon_size` is what the GUI expects: 64 for most prototypes (warning). | Prototype docs, `IconData` |
| `icon-mipmaps` | note | No custom mipmap levels. | The game generates them. Vanilla icons carry 4 levels (120×64). |
| `inherited-graphics` | note | Another mod's graphics (`__core__` aside), probably kept from a copied prototype: check connector offsets and reflection size. | |
| `unused-file` | note | Images next to the referenced sprites that nothing references. | |

**Results.** Factorio 2.1.25 `base`, 548 entities in about 100 s: 0 errors, 0 warnings and 61
notes. The notes are 19 `shift-grid`, 16 `unused-frames`, 10 `icon-mipmaps` (dummy rail and
valve entities), `low-res` (loaders, market), `grid-mismatch` margins (lab, pump, heat
interface), `layer-speed` (car, tank, electric furnace), `gui-crop` (oil refinery, train stop,
cargo landing pad), the solar panel's soft overlay and the oil refinery's opaque patch. `space-age`, 487
entities in about 75 s: 0 errors, 0 warnings and 60 notes, among them `filenames` past the last
read file (demolisher corpses, big volcanic rocks). The repo's mods report no errors or warnings.
Their notes are missing custom icon mipmaps, base circuit connectors and water reflections kept
from a copied prototype, and unused files (the ore hauler's two glow PNGs, the turret's pedestal
icon). [`tests/test_lint.py`](../tests/test_lint.py) builds a synthetic mod with one broken
entity per rule, plus the vanilla layouts above, and runs offline.
