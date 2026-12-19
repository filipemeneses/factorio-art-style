# Friday Facts notes: how Wube makes the art

Notes from Wube's [Friday Facts](https://factorio.com/blog/) (FFF) posts that talk about the art
style, how entities are designed, or what happens to the pixels. They are paraphrased: read the
linked post for the images, which carry most of the information. Last reviewed 2026-12-19.

Add to this file whenever a post is read. Keep notes in your own words, with a link per post.

## What it means for this kit

| Wube practice | Posts | In this kit |
|---|---|---|
| Nearly every render gets a hand-painted contrast pass: Multiply and Screen copies of the render, revealed through painted masks. Some sprites are painted over in Photoshop on a tablet. | 146, 181, 432 | Packer contrast passes (`--cavity`, `--edges`, `--highlights`); optional `paintover.py` |
| High resolution is a redesign, not a bigger render. Details and shaders read differently at the new size, so they get reworked. | 144, 163, 193, 218 | Judge sprites at final size; the kit measures detail by pixel scale |
| A design starts from a few mood words and the machine's function, made readable at a glance. | 339, 351, 387, 420 | `concept:` block and `notes:` in the spec |
| A grey 3D blockout is painted over in 2D to find details and textures, then the final model is built. | 387, 420 | Kit blockout render, then paint-over |
| Each rotation is recomposed for readability, not just rotated. | 295 | Per-direction part overrides |
| Higher means brighter and the background is darker. Brightness, height, saturation and motion draw the eye, so use them only where it matters. | 351 | Light roofs on tall parts only; keep animation subtle |
| Realism is not the goal: copper ore should read like copper plate. | 179 | Ore and coal materials; `ore.palette` in a resource spec |
| Ore pieces come from a randomised master scene; icons are arranged from the pieces, with four belt variations. | 179, 297 | `tools/resource_kit.py` (docs/RESOURCES.md) |
| Icons are drawn at the largest size; smaller mipmaps are downscaled, then touched up. | 290, 291, 348 | Resource icons: 64/32/16/8 px levels with a per-level unsharp mask |
| Readability beats physics: fake shadows and painted edge highlights are fine. | 386 | Contact AO skirt, edge highlights |
| Greyscale colour masks, the area under them desaturated, tint alpha 0.5. | 172, 218 | `mask` layer, `mask_panel` part |
| Shadows are separate, solid sprites; overlaps merge in the engine. | 227, 281 | `shadow` layer |
| Block compression turns frame-to-frame noise into shimmer. | 281 | Seeded, static noise in materials |
| Terrain stays low-saturation so entities stand out; night is a colder, desaturated colour grade. | 320 | Check sprites on dark ground and at night |
| Creatures: the walk loop matches the in-game speed so feet don't slide, legs bend at hip and knee instead of stretching, one shell sheet serves every tier through tint masks, and anatomy stays close to what could have evolved on Earth. | 268, 279, 424, 425 | `tools/creature_kit.py` (docs/CREATURES.md) |
| Water is a cheap, stylised shader: the old water sprite sampled as noise, summed at a few scales and clamped into light and dark patches that drift slowly. It is not meant to be photoreal. | 323 | `surface: physical` water ([STYLE_GUIDE](STYLE_GUIDE.md#water-measured)) aims for vanilla's hue, low contrast and patches that come and go in place; a working fall still keeps a quarter of its pool changing |

## Pipeline and pixels

* **[FFF-146 The GFX workflow](https://factorio.com/blog/post/fff-146)** (2016). Each entity is
  modelled in Blender and rendered as layers. A render scene pulls the layers through compositor
  nodes so one button re-renders everything. In Photoshop the render is placed as a linked image and
  duplicated twice; the copies are set to Multiply and Screen with empty black masks. The artist
  paints white into the masks to add contrast, sharpen edges and define the shape. Nearly every sprite
  passes through Photoshop. After Effects then batches the outputs (pre-composed parts, additive glow,
  mattes, time ranges), and a Python script builds the sheets, Lua and preview GIFs.
* **[FFF-181 Calm before the storm](https://direct.factorio.com/blog/post/fff-181)** (2017). The
  high-res chemical plant and refinery pipes were rendered at double resolution, pasted in where
  needed, then hand-painted in Photoshop with a tablet.
* **[FFF-193 Party planning & plans](https://direct.factorio.com/blog/post/fff-193)** (2017). Inserter
  hands were rendered at 4x per axis, then repainted a few pixels at a time, because detail reads
  differently once scaled. Hands are drawn flat so they look right in every reach direction.
* **[FFF-218 Import bpy, Export player](https://www.factorio.com/blog/post/fff-218)** (2017). The
  character and tank are rendered with scripted render layers and one compositor output per pass, with
  special handling for AO and shadow passes, on several machines. Colour masks: the mask and the area
  under it are desaturated, tint alpha 0.5. A higher-resolution re-render is almost never just more
  pixels: shaders and details need manual changes.
* **[FFF-163 New rails & New problems](https://www.factorio.com/blog/post/fff-163)** (2016). Rails
  moved to the same 45° projection as other entities. A script cuts rendered objects against the
  sprite grid. Where entities touch the ground they get a dark fringe ("integration"). Rail ties were
  redrawn to suggest perspective. HR is not "render it at double size".
* **[FFF-144 The gfx report](https://www.factorio.com/blog/post/fff-144)** (2016). New entities are
  made in normal and HR versions; old ones need a redesign for HR, not a re-render.
* **[FFF-179 New resource graphics & concrete](https://factorio.com/blog/post/fff-179)** (2017). Ores
  come from a master Blender scene; a script randomises mesh, displacement, rotation, scale and
  material. Recolouring in Photoshop was too simple. Each ore should read as its product, not as
  realistic rock. Resource tiles became puzzle-shaped so patches look organic; most of the time went
  into tuning how much ore each density stage shows and making neighbouring tiles join cleanly.
* **[FFF-297 New resource icons](https://www.factorio.com/blog/post/fff-297)** (2019). Icons cut from
  the 0.15 resource renders were no better than the old ones, so ore icons were redone in the HR
  pass. Randomised pieces are hard to preview and control in Blender, so they are generated there and
  arranged into icons in Photoshop, where every pixel can be placed. Belts looked repetitive with one
  picture, so ores get several variations drawn at random (four shown); raw ore should look
  unrefined, not uniform.
* **[FFF-290 High-res icons](https://www.factorio.com/blog/post/fff-290)** (2019) and
  **[FFF-291](https://factorio.com/blog/post/fff-291)**. Icons go from 32 to 64 px for GUI scaling.
  Mipmaps (a version per zoom level) against one image scaled by the engine: mipmaps handled zoom
  better, and only the icons that need it get hand-made levels. Each icon is simplified to its core
  meaning so it reads small.
* **[FFF-348 The final GUI update](https://factorio.com/blog/post/fff-348)** (2020). The artist draws
  the highest resolution first from a Blender scene, checks it in game, then downscales each smaller
  level in Photoshop and paints fixes; a script assembles the mipmaps and fills a missing level from
  the next larger one.
* **[FFF-336 Offshore pump redesign](https://factorio.com/blog/post/fff-336)** (2020). Height and
  AO passes are part of the art pipeline. The pump moved onto land, with water integration in a
  separate underwater layer; legs were added for visual balance.
* **[FFF-378 Trains on another level](https://factorio.com/blog/post/fff-378)** (2023). Greybox
  graphics tested gameplay first, then concept art, then Blender with several iterations. The ramp is
  heavy and industrial: a concrete base under a red-painted metal structure full of holes, so entities
  behind it stay visible. The supports are a pile of optical tricks to fill their collision box. New
  Python tools batch the renders.
* **[FFF-442 Flip, Flow, and Fresh Paint](https://factorio.com/blog/post/fff-442)** (2026). The
  diagonal flamethrower turret's hardest part was placing the models so the pipes fit its footprint.

## Design process (the brainstorm)

* **[FFF-387 Swimming in lava](https://www.factorio.com/blog/post/fff-387)** (2023, Foundry and Big
  mining drill). The Foundry's brief was three words: heavy, industrial, powerful. Its moving parts
  needed space planning, so the concept artist (Earendel) blocked out the main shapes in 3D in more
  detail than usual, then drew over the grey render to work out details and textures. The 3D artist
  (Jerzy) built the final model. The drill's keyword was aggressive ground penetration: four
  excavating wheels, taller and more directional, rails attached to the ground.
* **[FFF-420 Fusion Reactor](https://direct.factorio.com/blog/post/fff-420)** (2024). Line art, then
  gameplay prototypes, then a Lua demo with overlays for playtests, then Blender blockouts with
  instanced geometry, then concept art v1 (6x4) and v2 (5x3), then code, then detailed concept art,
  then final graphics. Shapes echo older icons (a torus, a central tower). Four rotations that read at
  a glance; connection points were the biggest constraint.
* **[FFF-339 Beacon HR + Redesign process](https://factorio.com/blog/post/fff-339)** (2020). Sketch,
  3D viewport test, revised sketch, animation test, variations for arrays, beam pass. Criteria: tall
  but see-through so it doesn't hide neighbours; function clear at a glance; a simple centre so rows of
  beacons stay readable; subtle animation. When the tower didn't fit the 3x3 footprint it was sunk
  into a hole. Variations per entity were rejected as too costly in work and VRAM.
* **[FFF-351 Beacon re-redesign](https://factorio.com/blog/post/fff-351)** (2020). Players found the
  red beacon too loud: aggressive red, a bright yellow eye, height, constant motion. The new one is
  slim, less saturated, with a subtle glow that shows more when zoomed in. Rule of thumb: higher is
  brighter, background is darker. An underground version was rejected because it didn't read as a
  beacon from above.
* **[FFF-443 More Planet Deliveries](https://factorio.com/blog/post/fff-443)** (2026). Assembling
  machines: earlier concepts by Albert, concept art for every tier by Earendel, final graphics by
  Jerzy, then hours of team discussion. Many elements moved to fit in 3D. Stay close to the original
  while making the tiers read as a progression. The oil refinery was brought up to Space Age detail,
  with pipe windows tinted by the recipe.
* **[FFF-295 New design for the chemical plant](https://www.factorio.com/blog/post/fff-295)** (2019).
  A big window shows the tinted liquid; a chimney smokes only while working, tinted by the recipe.
  Each rotation is recomposed by hand (window at the front, chimney at the back) for readability,
  perspective and how it meets other entities.
* **[FFF-195 Poles re-design](https://factorio.com/blog/post/fff-195)** (2017). Several versions per
  pole, tested in game, best parts merged. Poles sit inside factories, so they must be see-through but
  readable. A design based on a real pole was rejected: wrong number of connections, base too thin for
  its footprint. Rotation was the hardest part to make read.
* **[FFF-228 High resolution turrets](https://www.factorio.com/blog/post/fff-228)** (2018). The gun
  and laser turret models date from 2015; the HR work made them render correctly. The laser turret got
  a lighter stand so the two turrets look distinct.
* **[FFF-311 New remnants 3](https://factorio.com/blog/post/fff-311)** (2019). A remnant must look
  destroyed but still identify its entity, and be walkable. Recolourable entities (locomotive,
  turrets, car, tank) keep their colour mask in the remnant.
* **[FFF-425 Behind the legs](https://factorio.com/blog/post/fff-425)** (2024). Legs bend at knee and
  hip instead of stretching; leg sprites change with orientation to keep the lighting consistent.
* **[FFF-268 The modern Biter](https://factorio.com/blog/post/fff-268)** (2018). One artist modelled,
  textured, rigged, animated and rendered the new biter. Longer legs and bigger eyes made it more
  insect-like, with a cockroach's gait; the walk loop was tuned to the in-game speed so the feet
  don't slide.
* **[FFF-279 Train GUI & Modern Spitter](https://factorio.com/blog/post/fff-279)** (2019). The
  spitter keeps the biter's modular shell, which is what the tier tints recolour, and leans toward a
  woodlouse or small centipede.
* **[FFF-424 Gleba Pentapod Enemies](https://factorio.com/blog/post/fff-424)** (2024). Pentapods are
  loosely based on sea stars, and their long legs reuse the spidertron's leg system. A "not too alien"
  rule keeps creatures close to things that could have evolved on Earth. Wrigglers use classic
  sprite sheets like biters, animated by hand rather than procedurally.
* **[FFF-417 Space Age development](https://www.factorio.com/blog/post/fff-417)** (2024). Gameplay
  first, with temporary graphics; a vertical slice to iterate early. The graphics team grew from 2 to
  8; most machines were final and animated during 2023.
* **[FFF-447 Factorio that you can touch](https://factorio.com/blog/post/fff-447)** (2026).
  3D-printed models showed that many entities only work from the game's angle: free-floating parts,
  heights pushed past the grid, no designed back side. Much in-game detail lives in texture, not
  geometry.
* **[FFF-355 High resolution updates](https://factorio.com/blog/post/fff-355)** (2020). Status of
  the HR conversion; icon colours chosen so effects don't look like other items.

## Planet art direction

* **[FFF-386 Vulcanus](https://factorio.com/blog/post/fff-386)** (2023). Reference photos first, then
  pushed step by step toward something deliberately alien: deviations from reality should be on
  purpose. Textures made in Substance Designer and Blender, many rounds of paint-overs, then a
  colour-correction pass per biome. Dark cliffs on dark ground got a large fake shadow and a top edge
  highlight: unrealistic light accepted for readability.
* **[FFF-413 Gleba](https://factorio.com/blog/post/fff-413)** (2024). A planet is tilesets, trees,
  decoratives, decals, a cliff skin, autoplace, colour grading LUTs and shaders. Inspiration from
  lichen, fungi and algae; palettes chosen per region.
* **[FFF-398 Fulgora](https://www.factorio.com/blog/post/fff-398)** (2024). Cold, windswept, stormy,
  with weathered ruins of a dead civilisation.
* **[FFF-432 Aquilo](https://www.factorio.com/blog/post/fff-432)** (2024). Frozen machines were
  painted in 2D rather than modelled in 3D; the post notes that most original graphics had hand-painted
  post-production. Line art, then concept, then final graphics.
* **[FFF-442 Flip, Flow, and Fresh Paint](https://factorio.com/blog/post/fff-442)** (2026). First
  passes reused recoloured Nauvis rocks and paint-overs of existing rocks; they were replaced when they
  looked too soft next to the planet's other art.

## What the engine does to sprites

* **[FFF-172 Blending and Rendering](https://factorio.com/blog/post/fff-172)** (2017). Premultiplied
  alpha. Every pixel is multiplied by the sprite's tint; tint alpha 0 is additive, values between mix
  additive and normal (fire uses about 0.35).
* **[FFF-227 Rendering, Trees](https://factorio.com/blog/post/fff-227)** (2018). Atlases per sprite
  kind; shadows split from sprites and merged before drawing, so overlaps don't double up. Without
  stacked shadows things looked washed out, so depth was painted into the sprites.
* **[FFF-281 For a Few Frames More](https://www.factorio.com/blog/post/fff-281)** (2019). Block
  compression (YCoCg-DXT, BC3 plus BC4); small changes between frames become visible noise; storing at
  higher resolution was rejected because it blurs. Shadows always BC4; GUI uncompressed.
* **[FFF-320 Color correction](https://factorio.com/blog/post/fff-320)** (2019). The game was too
  dark, so a global LUT brightened it and added a little saturation; most sheets were recoloured by
  script. Terrain kept low-saturation so entities and icons read. Night became a LUT that cools and
  desaturates instead of a black overlay.
* **[FFF-214 Concrete rendering](https://factorio.com/blog/post/fff-214)** (2017). Terrain is a
  world-aligned material texture plus detail sprites; transitions use shared greyscale masks.
* **[FFF-323 Animated water](https://factorio.com/blog/post/fff-323)** (2019). Water had to keep
  its old look, avoid photorealism and cost almost nothing on the GPU. The shader started from a
  cloud effect: fractal noise built from a few samples of a noise texture (the old water sprite)
  instead of computed noise, with the values clamped into lighter and darker areas. Tiles are
  drawn one after another; world position comes from the UVs and the motion from global time,
  not from a frame loop. Shore, reflection, transparency and foam data go to a
  separate render target (one channel each, added together where tiles and entities overlap).
  The first pitch was turned down mostly for how it moved; the accepted version drifts slowly
  and quietly. A waterfall at the map edge was tried and dropped for a wobbling "jelly" edge.
  Animated tiles broke the cached terrain, so chunks now cache draw orders instead of pixels,
  and chunks without water keep the old path. Today's prototype (`tile-effect` "water" in
  `base/prototypes/tile/tiles.lua`) reads `water-noise.png` with `animation_speed` 0.07,
  `animation_scale` 0.006 and thresholds for dark, reflection and specular patches; the water
  tile's `effect_color` is 21,147,167 (green water: 49,80,14). Measured in game, see
  [STYLE_GUIDE](STYLE_GUIDE.md#water-measured).

## Not read in full yet

[FFF-18](https://www.factorio.com/blog/post/fff-18) (oil concepts),
[FFF-120](https://www.factorio.com/blog/post/fff-120) (early spidertron),
[FFF-362](https://www.factorio.com/blog/post/fff-362) (spidertron),
[FFF-401](https://factorio.com/blog/post/fff-401) (new terrain).
