# Raw resources: ore, plate and molten metal

`tools/resource_kit.py` makes a vanilla-style resource set from one YAML spec: the ore on the map,
its item with belt pictures, mining particles, the plate it smelts into, and the molten metal
(a fluid). The worked example is [gold](../examples/gold/gold.yaml), packaged as
[mods/fa-gold](../mods/fa-gold).

```
python tools/resource_kit.py all  examples/gold/gold.yaml --mod mods/fa-gold
python tools/resource_kit.py render examples/gold/gold.yaml --only icons,plate --quick
python tools/ingame_resources.py mods/fa-gold --column gold-ore:gold-plate:molten-gold --out examples/gold/ingame
```

`all` renders in Blender (under a minute on an RTX 3060), packs, writes `preview/NAME-preview.png`
and `build/look/NAME-look.png` (the new sprites beside vanilla iron and copper, kept out of git),
and with `--mod` writes the mod. `pack` prints the sheet's coverage per stage beside vanilla's.

## What vanilla ships (measured from Factorio 2.1)

| Asset | Format |
|---|---|
| Resource | One 1024 x 1024 sheet: 8 variations across, 8 stages down, richest first. Frames are 128 px at scale 0.5, so each tile draws a 2 x 2 tile frame over its neighbours. Shadows and dust are baked in. No pixel touches a frame's edge. |
| Coverage | Opaque share per stage falls 0.23, 0.20, 0.16, 0.13, 0.11, 0.09, 0.05, 0.03 (iron and copper agree). Semi-transparent dust and shadow stay at 0.26-0.30 in every stage. |
| Item icons | 64 px plus 32, 16 and 8 px mipmaps side by side (120 x 64, `mipmap_count = 4`). Ores have four `pictures` for belts. Content fills the square (bbox 1-62 px). Plates are a square slab at the game's 45 degree camera, turned about 45 degrees. |
| Particles | Four 32 px chips (about 13 px wide) at scale 0.5, with black shadows at half alpha cast east. |
| Fluid | An icon plus `base_color` and `flow_color`. Molten iron and copper set `draw_as_glow = true`. Their icon is a vessel in the metal's identity colour (blue for iron, orange for copper) pouring glowing metal onto a puddle. |

Wube's method ([FFF notes](FFF_NOTES.md)): one master scene whose script randomises each piece's
mesh, displacement, rotation, scale and material (FFF-179); ore reads as its product, not as real
rock; icons are arranged from generated pieces with control over every pixel, in four variations
(FFF-297); the largest icon is drawn first and the mipmaps downscaled and touched up (FFF-348).

## The spec

See [gold.yaml](../examples/gold/gold.yaml) for every key with comments. In short:

- `ore.palette`: `deep`, `mid`, `bright` metal tones (a noise ramp per piece), `cavity` (ambient
  occlusion in cracks), `matrix` (raw rock patches, `matrix_amount` of the surface) and `dust_dark`.
- `ore` shape: `roundness` (0 faceted like iron, 1 nugget), `lumps`, `blocky` (share of pieces
  0.4 less round), `grain` (fine bump), `flatten`, `piece_size` (width in tiles), `stage_pieces` (8 counts, richest first), `pebbles`, `dust`,
  `icon_spread` (below 1 pulls the icon's pieces into one cluster).
- `ore` finish: `metallic`, `roughness`, `shadow` (ground shadow opacity), `icon_highlights` and
  `icon_contrast` (the packer's Screen and Multiply passes), `icon_bounce` (colour the hidden
  ground bounces into icon undersides), `map_color`, `mining_tint`,
  `autoplace` (`base_density`, `spots_per_km2`, `starting_area`).
- `plate`: `color`, `metallic`, `roughness`, `anisotropic`, `crown` (raised centre: four facets
  catch the sun differently), `brushing` (radial streaks), `thickness`, `glow` (warm self-glow
  on the top face), `side_shade` (darker sides, as vanilla paints them), `studio` (gradient sky;
  `low` sets how much of it is dark).
- `molten`: `base_color`, `flow_color`, `temperature`, `crucible` (the pail's identity colour),
  `rim` and `rim_width`, `bucket` (length, mouth and base radius), `crust` and `crust_edge` (the
  cooled puddle edge), `hot` (glow colours), `glow`, `bounce` (warm light from the puddle onto the
  pail), `pour_deg`, `turn_deg`, `mouth`, `puddle`, `puddle_size`, `lobes`, `land`, `fill`
  (depth of the molten surface), `spill` (where on the rim the metal runs over) and
  `stream_width`. Positions are in screen tiles.

The mod gets a smelting recipe, and with Space Age the foundry recipes `ORE-melting` (50 ore and
1 calcite to 500 fluid) and `casting-NAME` (20 fluid to 2 plates), like iron and copper on
Vulcanus. The ore is added to Nauvis' map generation.

## Lessons

- Icons have no ground, but the ground must still be there: invisible to the camera, it blocks sky
  light from below. Without it every underside is lit and the icon's darks sit near luminance 90
  where vanilla's reach 30.
- Metal needs something to reflect. Under the flat sky a plate is one flat colour; a gradient sky
  (bright toward the sun, dark below the horizon, `studio_world`) gives it a lit and a shaded side.
- A shadow catcher under the sky catches occlusion too: a wide faint halo vanilla does not have.
  The sheet renders the pieces and the sun's shadow in separate passes; the packer composites the
  shadow at `shadow` opacity (vanilla's umbra is about 0.6).
- Keep every piece inside its frame (half its width sideways, its height upward), and fade the
  frame's outer 4 px anyway: a piece cut at the edge shows as a seam where tiles overlap.
- PIL's `"F"` mode reads its buffer as float32. The contrast pass returns float64, which came out
  as NaN and black icons; `resize_pm` casts first.
- Neighbours decide the colour: copper (hue about 20), sulfur (pale, matte, hue 55) and stone (tan,
  matte). Gold keeps a deeper, saturated yellow around hue 40 with sharp specular light.
- Judge piece size in game, not on the sheet. The first gold sheet matched vanilla's coverage
  with many small pieces and read as fine gravel beside copper's chunks. Fewer, larger pieces
  (0.38-0.70 tiles) at the same coverage read as nuggets.
- Large pieces stop fitting in the frame, so the two richest stages stalled at 0.16 coverage.
  They now pack tighter (`min_gap` 0.42 and 0.52 instead of 0.62) and pile up like vanilla's.
- Dark rock patches on a bright metal read as holes at icon size. Copper has none; gold has
  `matrix_amount: 0`.
- A sparse convex hull with no extra subdivision turns lumps into tips: the displacement only
  moves the corners. Nuggets (`roundness` 0.7 and up) start from at least 24 points and one cut.
  Every mesh is scaled to unit radius across the ground, so `piece_size` is the real width.
- Dark yellow reads as olive. Gold's shade has to lean orange-brown, and on a metal that comes from
  what it reflects, not from a darker palette: `icon_bounce` turns the hidden ground under the
  icons into a warm bounce card.
- Vanilla's molten icons use one design: a tapered pail with a thick dark rim lies on its side,
  its glowing mouth toward the viewer and left, and a broad ribbon curls over the lower lip onto
  a wide puddle whose edges cool to the identity colour. The gold icon follows it with its own
  model. Measured at 12x, vanilla's rim leans top-right with a width to height ratio near 0.6; a
  mouth facing left, slightly up and toward the viewer gives that (`pour_deg` 51, `turn_deg`
  16). The molten surface sits inside the pail so an orange crescent of inner wall shows, and
  the metal runs over the lower-left of the rim, with a gap between the stream and the pail.
- Screen height counts height above the ground as well as depth: a point at height z and screen
  y sits at ground y = y * DEPTH - z. Ignoring z put the landing behind the lip and squashed the
  stream into a blob.
- Vanilla plates' sides are darker than the light alone makes them (median luminance 0.27-0.29
  against 0.53-0.57 on top). `side_shade` paints them down; the glow lights only the top.
- A cooling gradient on a flattened puddle must measure distance across the ground only. In 3D
  the top of the puddle sits at radius 1, so the centre came out cooled and the edge hot.
- A headless server run (`--start-server-load-scenario` with `auto_pause: false`) runs the
  in-game scenario without a display; `take_screenshot` does nothing there, so it checks the Lua
  and `layout.json`, not the pictures.

## Gold: status

Verified: coverage per stage within 0.016 of vanilla, no pixel on a frame edge, the mod loads with
and without Space Age, and `tools/lint.py` finds no issues.

The first in-game run (2026-12-17) put gold beside iron and copper. Brightness matched copper
(lit luminance median 0.48 against 0.49), chroma was a little higher (52 against 45) and coverage
a little lower (36% against 40-45%). Gold read as fine gravel, belt icons as sparse spiky pieces,
and dark rock patches as holes. Fewer, larger and lumpier pieces, tighter piles in the richest
stages and no rock patches fixed the patch: the second run read as nuggets, with coverage 38.9%
against copper's 39.2%. The belt and ground items still looked spiky. That needed fuller nugget
hulls, fewer blocky pieces and the warm icon bounce. The third run showed solid, warm lumps on belts
and the ground, as dense as copper's, and raw ore darker than the plate, like copper's. The patch
covered 37.5% against copper's 39.4%.

The molten icon now follows vanilla's pail design closely. The plate is thicker than vanilla's
(`thickness` 0.11), its top glows warm (median luminance 0.68 against 0.53-0.57), and its sides
match vanilla's shadow (0.08/0.26/0.66 against copper's 0.08/0.27/0.62). Both icons are checked
beside vanilla's, not yet in game.

Still short of vanilla: the dust haze is coarser and thinner (0.19-0.24 against 0.26-0.30), and
the pail's paint is plainer than Wube's painted-over bucket.
