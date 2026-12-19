# Measured drawings: proportions from real engineering

`kit.py ref` reads a single concept image, and `tools/mesh_from_image.py` makes one part at a time
from a picture and guesses the hidden sides. This tool reads measured views instead: a plan and
one or two elevations, each with its scale. Use it to study real technological buildings and
machines (mills, furnaces, power and water plants, vehicles, believable space hardware). It gives
you their proportions and the vocabulary of their parts, from which you design an **original**
Factorio entity. It does not copy the machine.

    python tools/kit.py blueprint init    examples/NAME/NAME.yaml      # a study file to fill in
    python tools/kit.py blueprint make    examples/NAME/NAME.yaml      # hull, proportions, comparison
    python tools/kit.py blueprint lathe   examples/NAME/NAME.yaml --from 2.5   # a turned part from the profile
    python tools/kit.py look              examples/NAME/SPEC.yaml --blockout   # with `blueprint:`
    python tools/kit.py blueprint compare examples/NAME/NAME.yaml --spec examples/NAME/SPEC.yaml
    python tools/kit.py blueprint sizes                                # vanilla footprints and heights

The code is [`tools/blueprint.py`](../tools/blueprint.py) and the tests are
[`tests/test_blueprint.py`](../tests/test_blueprint.py). The worked example is
[`examples/kiln-study/`](../examples/kiln-study/kiln.yaml), described in [the first study](#first-study-three-families-and-a-demo).

## The study file

One YAML file per object. Paths are relative to it. Keep the drawings in `drawings/` next to it:
git ignores `examples/*/drawings/`.

```yaml
name: kiln
kind: building               # building | turret | vehicle: which vanilla sizes the compression reads
revolve: true                # a body of revolution about a vertical axis (below)
views:
  front: {image: drawings/sheet-10.jpg, crop: [456, 1512, 1512, 2160], scale: "267.5 px = 5 ft"}
  side:  {image: drawings/sheet-10.jpg, crop: [2088, 1512, 3384, 2424], scale: "267.5 px = 5 ft", ground: 2134}
  top:   {image: drawings/sheet-10.jpg, crop: [2220, 283, 3264, 1284], scale: "267.5 px = 5 ft", convex: true}
```

| Key | Meaning |
|---|---|
| `front` | The front elevation. Pick the face the game camera should see: it ends up facing south. |
| `side` | A side elevation. `from: right` (default; the third-angle right side, front on the left) or `left`. For a body of revolution a section's outer outline will do. |
| `revolve` | Study-level, `true` for a body of revolution about a vertical axis (a kiln, tank, silo, cooling tower, clarifier). Each height is cut to a disc of the elevations' half-width there. |
| `top` | The plan. `front_edge: bottom` (default), `top`, `left` or `right`: where the front is. |
| `crop` | `[x0, y0, x1, y1]` in the image's own pixels. One view, with a margin of paper around it. |
| `scale` | A scale bar: `"PX px = LENGTH"`, with PX measured in the image's pixels (not in a resized copy). |
| `px_per_m` | Alternatively, pixels per metre. |
| `width`, `depth` (`length`), `height` | Alternatively, one known overall dimension of the object in this view. |
| `mode` | `auto` (default), `lines` (ink on paper, or white on blue), `photo` (cut out as `kit.py ref` cuts a concept, `tools/concept.py`) or `alpha`. |
| `ground` | A row of an elevation or section (image pixels). Everything drawn below it (foundations, flues) is dropped. |
| `convex` | Use the silhouette's convex hull. This is for a cut plan of a round structure, where doors break the wall ring. |
| `close`, `open` | Pixels: the gap the fill can jump, and the stubs the opening removes. Defaults come from the line width. |
| `hairlines` | `auto` (default), `keep` or `drop`: see below. |
| `keep`, `threshold`, `invert`, `rotate`, `flip` | Drop pieces under `keep` (0.05) of the largest. Set the ink threshold (0–1) or force inverted ink. Turn the crop counter-clockwise, or mirror it. |

Lengths take `m`, `cm`, `mm`, `ft` (or `'`), `in` (or `"`) and `yd`: `"12 ft 6 in"`, `12'-6"`.
A ratio such as `1:100` is refused, because it needs the scan's resolution: measure the scale bar.

## What `make` does and writes

1. **Silhouettes.** Line art is filled the way you fill an outline by eye. The ink is thickened
   by `close` pixels and everything the border can reach is flooded. The flood then grows back by
   the same amount. Gaps up to twice `close` hold, and lines with paper on both sides go
   (dimension, extension and leader lines). A plain morphological closing would not work, because
   it cannot bridge the gap between two line ends.
   Drafting draws object lines heavy and dimension lines thin, and an extension line closes a loop
   against the object's edge that would fill as part of it. So when a drawing has two line weights,
   the hairlines are dropped first. They are kept when dropping them loses more than 30 % of the
   area, because then part of the outline itself is drawn thin. The settings and the loss are printed.
2. **Calibration and alignment.** Each view gets its pixels per metre. Shared axes are compared:
   front width with plan width, front height with side height, side depth with plan depth. Every
   pair is printed with how far apart it is, with a **WARNING** past 3 %. That usually means a
   wrong scale, a crop that cut the object, or a view of a different face. Each view is stretched to
   the mean.
3. **Hull.** The views carve a visual hull from voxels (`--res`, 128 on the longest side). It is
   meshed by marching cubes over a light blur, relaxed by Taubin steps that keep its volume
   (`--smooth`, 6; 0 shows the raw voxels), decimated (`--faces`, 10 000: about 180 KB, small
   enough to commit when a spec uses it), and written watertight to `meshes/NAME-hull.glb` in metres
   and in the kit's axes: up +z, the front elevation facing south, y-up in the file as
   `mesh_from_image.py` writes it.
4. **Proportions**, `build/NAME-proportions.json` and `.png`:
   - The overall width, depth and height, and their ratios.
   - The major masses as stacked boxes per height band. A band ends where the plan changes. A
     piece whose plan is round is a standing cylinder. A run of bands whose section is round is a
     cylinder lying along x or y: a tank on saddles comes out as one mass, not as slices.
   - A compression to Factorio size, with the kit part lines at that size.
5. **The hull against the drawings**, `build/NAME-hull-vs-blueprint.png`. The drawing is shown
   with its silhouette in cyan and the hull's in yellow, as `kit.py look` overlays a concept. The
   overlap is given per view. A hull that does not overlap well means the views disagree (a
   wrong crop, or a mismatched view), not that the hull is wrong.

### Compression

Real plants are 40 m or more, and a Factorio building is a few tiles. Bigger things should stay
bigger, but a refinery is not twenty cars long. The longest side in game units is therefore
`a × sqrt(longest real side in metres)`, rounded, with the same factor on every axis so the
ratios hold:

| Kind | a | Anchors | Clamp |
|---|---|---|---|
| building | 0.8 | 40 m plant → 5 tiles (the oil refinery's footprint), 12 m pump house → 3 | 2–9 tiles |
| vehicle | 1.25 | 4.5 m car → 2.7 (vanilla car's body), 7.9 m tank hull → 3.5 (vanilla tank, gun and all, is 3.6) | 1–7 |
| turret | 1.0 | 4 m mount → 2 tiles | 1–4 |

`--tiles N` overrides the rule. The result is checked against the vanilla entities with the
nearest footprint (or body length), which [`docs/vanilla-sizes.json`](vanilla-sizes.json) measures
from the game: `blueprint sizes --measure` refreshes it. Each one's height is how far its sprite
reaches above the front edge of its footprint, less the footprint's depth, at 45.25 px a metre.
The printout says whether the compressed height falls inside the peers' range. Vanilla heights
are generous: a clarifier or a low shed comes out lower than any vanilla building of its
footprint. Raising it (walls, the bridge and drive) is a design decision, so the tool reports it
and leaves the ratios alone.

### Depth on the tile grid

Kit parts never stretch: a mesh's `fit: box` is a uniform fit, and a cylinder keeps its radius.
So every printed line keeps the drawing's true proportions. A building in the default
`layout: tiles` has its `at` north values spread √2 by the compiler, so that a building laid
out on the grid fills its tile square in the 45° view ([SPEC](SPEC.md#coordinates)). The
printed lines convert their north values back (`tile_n`, the inverse of the compiler's
`depth_y`), so each part lands where the drawing has it. The drawing's front sits on the
footprint's front edge, as vanilla's buildings sit ([STYLE_GUIDE](STYLE_GUIDE.md#where-a-building-sits-inside-its-tile-square)).
Such a model fills about 71 % of its tile square on screen.

When you spread parts to fill the square, the build is deeper in 3D than the drawing. `compare`
measures the build as built and reports that as extra depth. Turrets and vehicles are centred,
in metres. A vehicle's hull line is turned to face north, as kit vehicles do.

### What a visual hull cannot see

A hull is the most the silhouettes allow:
- A dome on a drum, seen in plan and two elevations, comes back as a cross vault, square near its
  crown. Set `revolve: true` for a body of revolution: the kiln's blockout went from 80 % straight
  lines on the grey look (a faceted crown, terraced) to 21 %.
- Hollows that no view sees through (a bowl, a courtyard, the space under a bridge seen only
  from the side) are filled.
- A cut plan shows walls at cutting height, not the roof. Use `convex: true` for round
  structures, or draw the roof outline yourself.

Read the hull as massing, then build the entity from kit parts.

## Comparing a build

Add `blueprint: NAME.yaml` (a path relative to the spec) to a spec. Every `kit.py look` then
exports the built model's triangles (`blender/blueprint_export.py`: the collections the main
render draws, ground cover under 3 cm dropped) and draws them over the drawings in
`build/NAME-vs-blueprint.png` (NAME the spec's `name`). It prints one line:

    blueprint: silhouette overlap front 92%, side 95%, top 97% (mean 95%); height +12% against the drawings at the same scale

The scale that best fits all three overall sizes is taken out first. What is left per axis is the
model's change of proportion, which may be deliberate (a taller chimney reads better in game).
`blueprint compare STUDY --spec SPEC` does the same from a built spec, and `--mesh FILE` does it
for any mesh in kit axes.

Parts the drawings do not show would pull that scale and the overlap off. Name them, and say so in
the spec: `blueprint: {file: NAME.yaml, skip: [stack, firebox_se]}` leaves those part ids out of
the comparison (the kit names each object `PART_ID/NAME`). Skip only what you added on purpose,
never a part that disagrees with the drawing.

## Turned parts from the profile

A body of revolution (a kiln's crown, a tank head, a cooling tower, a hopper) can be taken straight
from the drawings. `blueprint lathe STUDY --from Z0 --to Z1` reads the elevations' half-width at
each height (the two averaged, at the study's mean scale, as `revolve` reads it), turns it about z
and writes a closed mesh, its floor at z = 0, to `meshes/NAME-lathe.glb` (`--out` for another
path). The profile is resampled along its length (`--rings`, 48), so a step such as a vent cap's
shoulder keeps its edge; `--segments` (64) sets the steps around. `--stretch K` scales the heights
and keeps the radii, for a shallow crown that the game's view flattens (say so in the spec). It prints the `type: mesh` line
at the study's compression; scale `size` to the part it sits on. Heights are metres at the
drawing's scale: print them first if the step you want is not on the proportions card.

## Sources

Sources that are public domain or openly published. Checked 2026-12-19. Check the rights of each
document you use, not only the collection's.

| Source | What it gives | Rights | Check before use |
|---|---|---|---|
| **HABS/HAER/HALS measured drawings**, Library of Congress ([collection](https://www.loc.gov/collections/historic-american-buildings-landscapes-and-engineering-records/)) | Plans, elevations and sections with graphic scales: mills, furnaces, kilns, power and water plants, bridges | NPS: documentation at the Library "is in the public domain", and non-federal sponsors waive copyright ([NPS copyright guidance](https://www.nps.gov/subjects/heritagedocumentation/copyright-guidance.htm)). LOC's rights advisory: no known restrictions on images made by the U.S. Government; images copied from other sources may be restricted ([LOC HABS/HAER rights](https://www.loc.gov/rr/print/res/114_habs.html)). | Donated drawings (student prize entries, private sponsors) can differ: read the item's rights line. Sheets ask for a credit line (HAER/NPS, the delineator, the date): keep it in the study file. |
| **US Army technical manuals** (TMs) | Vehicle dimensions, tabulated data, exploded views and cutaways | U.S. Government works have no copyright ([17 U.S.C. 105](https://www.law.cornell.edu/uscode/text/17/105)). Only **Distribution Statement A**, "approved for public release; distribution is unlimited", is public ([DTIC marking guide](https://discover.dtic.mil/wp-content/uploads/2023/02/GuideToMarkingDocuments_2023.pdf); [ASSIST](https://assist.dla.mil/Online/help/dist_stmt.cfm)). | Read the cover's statement for the exact edition. B–F are not public. The Army's site does not host TMs ([armypubs](https://armypubs.army.mil/ProductMaps/PubForm/TM.aspx)). Copies on mirror sites such as tpub.com are unofficial. |
| **NRC NUREG reports** and licensee documents in ADAMS | Containment, steam generators, the BWR torus, reactor building elevations | The NRC site is a U.S. Government work, "not subject to copyright". Copyrighted material in it, photos included, needs the owner's permission ([NRC disclaimer](https://www.nrc.gov/site-help/disclaimer)). | Check the front matter of contractor reports (NUREG/CR). Vendor manuals and licensee reports (FSARs) in ADAMS may carry their own rights. |
| **US patents** (USPTO) | Mechanisms, linkages, cutaways | Patent text and drawings are "typically not subject to copyright restrictions" ([USPTO terms of use](https://www.uspto.gov/terms-use-uspto-websites)). The exception is a copyright or mask-work notice allowed by 37 CFR 1.71(d)–(e), which then opens the specification ([MPEP 608.01](https://www.uspto.gov/web/offices/pac/mpep/s608.html)). | Scan the first paragraph for that authorization. |
| **NASA Technical Reports Server** ([ntrs.nasa.gov](https://ntrs.nasa.gov)) | Believable space hardware: landers, habitats, radiators, rovers | NASA material is generally not subject to copyright in the U.S. Third-party material is marked, and the insignia is not public domain ([NASA media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)). STI documents are not copyrighted "unless noted". Contractors and grantees generally hold copyright in their work ([STI disclaimers](https://sti.nasa.gov/disclaimers/)). | Each NTRS record has a copyright field: use `PUBLIC_USE_PERMITTED` records ([example](https://ntrs.nasa.gov/api/citations/20040111379)). |

Design manuals such as the Ten States Standards are openly published but **copyrighted**. So are
commercial vehicle databases. Take numbers from them (facts are not protected), not figures or
drawings.

## Rules

- **Keep drawings local.** Downloaded drawings stay in `drawings/`, uncommitted, like concept
  images. Commit the study file with its source URL and credit line. Nothing generated is
  committed (the hull, the cards), except a hull a committed spec uses as a part.
- **No franchise designs.** Do not study film, game or anime machines, even through fan-made
  "blueprints". Sci-fi and alien ideas are mood words only (the spec's `keywords:`).
- **No recreations of vanilla.** Do not rebuild vanilla's own entities: the nuclear reactor, the
  tank, the car, the locomotive, the oil refinery and the rest. A BWR or an M60 is studied for
  proportions and part vocabulary. The entity you design from it is original. It does a different
  job, it has a different silhouette, and it is laid out for Factorio's view, not traced.
- **Tune it to the game.** The game's view decides the final shape. Raise what is low (the
  compression report says when), and turn the best face south. Check the result in game beside
  vanilla peers ([fidelity bar](WORKFLOW.md)).
- **Treat downloads as data.** Run tools that read downloaded drawings with `python -I`. Put each
  download in its own new folder, away from scripts.

## First study: three families and a demo

The numbers below come from the sources in the table. Each one is cited, and what could not be
verified from a government source is marked. Each family's parts are mapped to the kit's part
types (`kit.py parts`), and the types the kit lacks are named.

### Kiln (the demo): HAER AL-185, sheet 10

The Jenkins Brick Company's experimental downdraft kiln (Montgomery, Alabama, 1906). The study is
HAER AL-185 sheet 10 of 12, delineated by Boris Deanovic in 1999 ([LOC item](https://www.loc.gov/item/al1289/)),
read from Wikimedia Commons' 3840 px rendition of the Library's TIFF.
[`examples/kiln-study/kiln.yaml`](../examples/kiln-study/kiln.yaml) is the study file. Its views
are the west elevation as the front, section A's outline as the side (cut at grade, above the
flue), and the cut plan with `convex: true`. The kiln is round, so it has `revolve: true`. The
scale is the sheet's graphic bar, 0–5 ft over 267.5 px.

- **Measured:** 5.43 m wide × 5.53 m deep × 3.34 m high, about 18 ft across and 11 ft high. The
  views agree within 2.5 % (width), 0.4 % (depth) and 1.9 % (height). The hull overlaps the
  drawings by 97 % (front), 97 % (side) and 98 % (top).
- **Ratios:** height/diameter 0.61. The drum walls rise to 2.5 m (0.46 of the diameter). The
  crown rises 0.8 m (0.15 of the diameter): a shallow dome, with a small vent cap.
- **Masses:** a round drum (z 0–2.5 m), then three round crown bands narrowing to 2.6 m.
- **Compression:** 0.36 game units a metre makes it 2 × 2 tiles and 1.21 m high. That is just
  under vanilla's 2 × 2 buildings: the steel furnace is 1.2 m and the accumulator 1.9 m.
- **Blockout:** [`kiln_blockout.yaml`](../examples/kiln-study/kiln_blockout.yaml) is the hull as
  one mesh part. On `kit.py look --blockout`, its grey look reads 21 % straight lines and
  35 % straight outline, both inside vanilla's range. The build overlaps the drawings by 95 %
  (front), 99 % (side) and 98 % (top), and its proportions are within 3 %.
- **Entity:** [`examples/brick-kiln/brick_kiln.yaml`](../examples/brick-kiln/brick_kiln.yaml), the
  Brick kiln: a 2 × 2 coal-fired furnace (the stone furnace's stats; furnaces do not rotate). The
  drum keeps the drawing's proportions at 0.353 game units a metre (radius 0.95 m, 0.87 m of
  wall), and its front sits on the footprint's front edge. Its parts:
  - **Drum:** a `cylinder` with `bands` (the iron hoops) and `rims` (the ring at the springing).
    `cylinder`'s own `top: dome` stops at 0.4 of the radius, so it read as a flat-topped tank.
    The crown is turned from the drawing instead
    (`blueprint lathe ../kiln-study/kiln.yaml --from 2.47 --stretch 1.4`): the wall's top course,
    the ledge it springs from and the vent cap, as a `mesh` part. At the drawing's 0.31 m of rise
    it read as a lid in game, so it is raised 1.4 times: the one change of proportion. An iron
    ring at the springing (`rims`) read as a lid's edge and was taken off.
  - **Buckstays:** eight `beam`s. The bricked-up wicket is a `box` with a lying `cylinder` for its
    arch.
  - **Fire:** the fire holes are `furnace_mouth`s on brick firebox housings (`box`) at the
    diagonals. On the sheet the fireboxes sit inside the thick wall. Here they stand out of it, to
    fill the footprint's corners and put the fire at the front. Flames rise and flicker in the
    holes: `furnace_mouth` now adds an animated glow layer that loops seamlessly
    (`blender/fakit/fire.py`). The holes are 0.30 x 0.24 m, so the flame reads at the game's
    zoom; the slots drawn first, at 0.24 x 0.14, showed it as a few pixels. The spec's `light:`
    key (`tools/kit_mod.py`) makes the steady embers flicker and lights the ground at each mouth
    at night, as the stone furnace's fire does.
  - **Stack:** a downdraft kiln draws through its floor to a stack, which the sheet leaves out
    below grade. It stands in the back corner (`chimney` on a brick base), where the smoke rises.
  - **Brick:** the `brick` material (coursed, `docs/SPEC.md`). The crown lays its courses in rings
    and the drum's courses wrap it. Courses are 0.18 m, larger than life, as vanilla's stone furnace
    draws its stones. The crown, stack and fireboxes are a paler brick than the walls: that keeps
    vanilla's light top over darker walls, and gives the dome a sunlit side for the highlights.
    The fittings are dark cast iron, and two hoops replace four, which hid the courses.
  - **Comparison:** the stack and the firebox housings are left out
    (`blueprint: {file: ..., skip: [...]}`). Against the drawings the build overlaps by 94 %
    (front), 93 % (side) and 94 % (top). Its height is 8 % over, from the raised crown;
    width and depth are within 2 %.
  - **Score:** 7/7 rules and 17/17 metrics in band. The closest vanilla peers by the numbers are
    the storage tank, heat exchanger and beacon: a drum.
  - **In game:** it works beside the stone furnace (`kit.py verify`), and lint is clean. By day it
    reads as a round brick kiln with a brick dome and stack, its bricks near the scale of the stone
    furnace's stones. It is darker and less saturated than the stone furnace's yellow stone (mean
    0.39 against 0.48, chroma 15 against 31): the brick is held to vanilla buildings' usual range.
    Its flames play in the holes at 1:1, and by night the two fire holes light the ground in front.
  - **Still off:**
    - The ground dirt darkens the lower wall, so its courses read only near the top.
    - Form masks, the kit's default, flatten the dome's sunlit side, so it keeps image masks.
  - **Missing:** a `lathe` kit part, so that a spec could give a profile without a drawing.

### Reactor containment: BWR Mark I

The source is NRC's GE BWR technology manual, ch. 6.2, Table 6.2-1, for Browns Ferry
([ML14140A181](https://www.nrc.gov/docs/ML1414/ML14140A181.pdf)):
- **Drywell:** a steel "light bulb", 115 ft high. The lower sphere is 67 ft across, and the upper
  cylinder 39 ft.
- **Suppression chamber:** a torus of 111 ft and 31 ft. These are read as the major diameter and
  the section's diameter.
- **Vents:** 8 vent pipes about 81 in across, and 96 downcomers.

Monticello's USAR §5.2.2.3 adds the torus build ([ML16054A419](https://www.nrc.gov/docs/ML1605/ML16054A419.pdf)):
- **Torus:** 16 mitred cylindrical segments, with a ring girder, two columns and a saddle at each
  mitre.
- **Vents:** 8 vent lines and 48 pairs of downcomers.

A reactor building's refuelling floor stands about 142.5 ft above its foundation (Peach Bottom,
[ML19114A159](https://www.nrc.gov/docs/ML1911/ML19114A159.pdf), seen only in a search snippet:
unverified). No footprint was verified.

- **Ratios:**
  - Torus section / major diameter 0.28.
  - Torus major diameter / drywell sphere 1.66: the ring is wider than the bulb, and it sits
    around the bulb's foot.
  - Drywell height / sphere diameter 1.72.
  - Upper cylinder / sphere 0.58.
- **Parts:**
  - The drywell maps to `pressure_vessel` (dished heads) over a `cylinder`.
  - The vent lines and downcomers map to `pipe`, the ring girder and columns to `beam`, and the
    saddles to `box`.
  - The refuelling floor and the building map to `housing` and `plinth`.
- **Missing:**
  - **`torus`**, a ring of mitred segments. A closed `pipe` path of 16 points might approximate
    it (untested).
  - **`lathe`**, a profile turned about z: the bulb's sphere-to-cylinder neck, cooling-tower
    hyperboloids, domes of any rise.

### Tracked vehicle: M60A3 (and M113A2)

The M60A3 figures come from CRREL Report 99-3, Appendix G, a U.S. Army Corps of Engineers
report, read on an unofficial tpub mirror ([CR 99-3 App. G](https://coldregionsresearch.tpub.com/CR99_03/CR99_030077.htm)):
- **Hull:** 6.946 m long (9.436 m with the gun forward), 3.631 m wide and 3.27 m high.
- **Track:** 4.235 m on the ground, 0.711 m wide, track centres 2.921 m apart.
- **Ground clearance:** 0.45 m.

TM 5-5420-202-20-1, a bridge launcher on the M60 chassis, adds the running gear ([tpub](https://mobilebridges.tpub.com/TM-5-5420-202-20-1/TM-5-5420-202-20-100066.html)):
- six dual road wheel stations per side
- three dual support rollers per side
- an idler the same as a road wheel

The M113A2 is from TM 9-2350-261-10's tabulated data ([tpub](https://personnelcarrier.tpub.com/TM-9-2350-261-10/css/TM-9-2350-261-10_82.htm)):
191 in long, 105¾ in wide and 87½ in high to the MG pintle, with 17⅛ in of clearance.

- **Ratios (M60A3):**
  - Track contact / hull length 0.61.
  - Width / hull length 0.52, height / width 0.90.
  - The gun overhangs 36 % of the hull length.
  - Track width / overall width 0.20.
  - Road wheel pitch about 0.85 m, which is the contact length over five intervals (derived).
- **Ratios (M113A2):** width / length 0.55, height / length 0.46.
- **Not verified from a government source:** the upper glacis angle, the turret ring diameter
  and the road wheel diameter. Measure them from a TM's side and front views with this tool.
- **Parts:**
  - The hull maps to `box` (`batter` for sloped sides), the road wheels and return rollers to
    `wheel`, and the sprocket to `gears`.
  - The turret maps to `cylinder` or `frustum` with a `barrel`, the fenders and stowage boxes to
    `box`, and the hatches and periscopes to `greebles`.
- **Missing:**
  - **`wedge`**, a box with one sloped face, for a glacis or a sloped rear deck. `batter` slopes
    every side alike.
  - **`track`**, a belt run around sprocket, idler and road wheels. The rope/belt/cable solver
    in progress (`blender/fakit/geo.py`) may give it a base.
- **Kit conventions:** a kit vehicle faces north, so the hull line comes with `orient: [0, 0, 180]`.
  The result must not be a tank: vanilla has one.

### Water treatment: a circular clarifier

The design ranges come from the EPA's 2023 operator slides on primary clarification
([EPA](https://www.epa.gov/system/files/documents/2023-09/230824_primary-clarification-for-operators_slides.pdf)):
- side water depth 3–5 m (10–16 ft)
- floor from flat to a typical 1:12 slope
- feedwell 15–35 % of the tank's diameter and 3–5 ft deep
- diameters up to about 200 ft
- inboard or outboard launders
- a centre drive reached by a walkway bridge from the rim

The Ten States Standards (2014; copyrighted, numbers only; [Ohio EPA copy](https://dam.assets.ohio.gov/image/upload/epa.ohio.gov/Portals/35/pti/10wastewaterstandards-2014.pdf))
add:
- a minimum side water depth of 10 ft (12 ft after activated sludge)
- peripheral weirs at least 1 ft from the wall
- walls at least 6 in above ground, with at least 12 in of freeboard
- hopper walls at least 1.7:1

No minimum diameter was verified.

- **Ratios:** a 30 m clarifier with 4 m of water has depth/diameter 0.13. The feedwell is
  0.15–0.35 of the diameter.
- **Compression:** 30 m comes to 4 tiles and 0.5 m high, lower than any vanilla building. Raise
  the rim wall, bridge and drive house to vanilla's 1–2 m: this is the case the compression
  report flags.
- **Parts:**
  - The bridge maps to `catwalk` or `beam` with `railing`.
  - The centre drive maps to `motor` and `gears` on a `cylinder`.
  - The water surface maps to the wetlands parts (`cistern`, `basin`).
  - The slowly turning scraper arm maps to a `mesh` with `spin`.
- **Missing:**
  - **`annulus`**, an open-top ring wall, for the tank wall, the feedwell and the launder
    channel. `cylinder` is solid.
  - A ring launder with a weir edge, which is the `torus`/`lathe` need again.

### Part types the kit lacks

| Type | For |
|---|---|
| `lathe` (a profile `[[r, z], ...]` turned about z) | Reactor drywell, cooling towers, hoppers. From a drawing, `blueprint lathe` makes one now (the kiln's crown); a kit part would let a spec give the profile |
| `torus` (or a closed `pipe` ring) | BWR suppression chamber, clarifier launders, kiln hoops |
| `annulus` (open-top ring wall) | Clarifier and feedwell walls, open tanks |
| `wedge` (one sloped face) | Glacis plates, sloped decks, hoppers in section |
| `track` | Tracked running gear |
