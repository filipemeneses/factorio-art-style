# Benchmark history

The calibrated audit on Factorio 2.1.25 gives the [chemical works](../examples/chemical-works/score/scorecard.md)
16/17 (highlights low), the [turret](../examples/autocannon-turret/score/scorecard.md)
17/17 and the [hauler](../examples/ore-hauler/score/scorecard.md) 16/17 (bright pixel share high).
All pass seven rules. These are the same packed assets measured with a larger reference group.
A score such as 16/17 counts the scorecard's metrics in band, that is within the range measured
on vanilla sprites.

The hauler's [bright pixels](../examples/ore-hauler/score/where.png) are slightly too many, and
its 2×3 design uses the game's 2×2 car collision footprint. The turret and hauler in-game shots
predate the form pass. The last Gemini blind test predates the pixel-feel, colour and form passes
and the chemical works; it identified the fan-made sprites every time.

The chemical works replaced the first building benchmark, a 5×5 stamp mill, which ended at 15/17
(straight lines and outline high); its files are in the git history.

Earlier results for the 5×5 stamp mill. Until the pixel-feel pass the card had 9 metrics; that
pass made it 13, the colour pass 15 (strong and cool colour) and the form pass 17 (straight lines,
straight outline). Scores are on the card of their time; the version before the colour pass
scores 11 / 15, and the versions before the form pass score 14 / 17 (mill, turret) and 13 / 17
(hauler).

| Version | Metrics in band | In-game vs oil refinery (mean / p99) | Critique | Blind test |
|---|---|---|---|---|
| steel deck, blue roof | 4 / 9 (too dark, too cool) | −0.09 / −0.08 | | |
| concrete deck, cream roof | **9 / 9** | −0.02 / +0.01 | 6 / 10: too clean, boxy | 0 / 6 picked as vanilla |
| same, with the bare-steel library and highlight pass 0.4 | **9 / 9** | −0.02 / +0.07 | 4 / 10: too clean, blocky, tan roof | 0 / 5 |
| same, pixel-feel pass (weathering with hue, contrast masks, no 1 px sharpen) | **12 / 13** (colour grain) | −0.02 / +0.04 | | |
| same, scored with chroma instead of HSV saturation; rust tones 0.7 | **11 / 13** (chroma 8.16, just under 8.19; colour grain) | −0.02 / +0.04 | | |
| colour pass: bluer paint, oranger rust, brass gears and fan blades, copper riser | **14 / 15** (colour grain 3.65, band from 3.81) | −0.01 / +0.05 | | |
| form pass: chamfered, leaning hall, lying roof tank, pipe over the corner, rounded deck inside the footprint | **14 / 17** (colour grain; straight lines 41.7 and outline 64.5, from 52.9 and 80.8) | not shot | | |

The turret and the vehicle. Rows marked * were scored against one peer, drawn head only (the gun
turret, the car), so their bands were narrower; the rest use gun turret + laser turret and
car + tank.

| Entity, version | Metrics in band | In game vs peer (mean / p99) | Critique | Blind test |
|---|---|---|---|---|
| turret, green box head * | 3 / 9 | −0.06 / +0.00 | 7 / 10 | |
| turret, brass roof * | 4 / 9 | −0.04 / +0.00 | 6 / 10: blocky, too clean | 0 / 6 |
| turret, rust drum head, bare-steel guns, no hazard trim | **9 / 9** | −0.05 / −0.03 | 7 / 10: too clean, wants cables and feeds | 0 / 5 |
| hauler, blue paint * | 1 / 9 | −0.03 / −0.15 | | |
| hauler, warm grey paint, cream roof * | 5 / 9 | +0.02 / −0.12 | | |
| hauler, steel body, bare-steel roof, no hazard trim | **8 / 9** (detail: the ore load) | +0.00 / +0.00 | 5 / 10: roof reads as concrete, ore as loose cubes | 0 / 5 |
| turret, pixel-feel pass | **12 / 13** (colour grain) | −0.04 / −0.03 | | |
| hauler, pixel-feel pass, steel frame, rounded ore, `highlights: 1.2` | **10 / 13** (fine / coarse, colour grain, hard edges) | +0.00 / −0.03 | | |
| turret, chroma scoring, rust tones 0.7 | **12 / 13** (colour grain) | −0.04 / −0.03 | | |
| hauler, chroma scoring, rusty-iron frame again, rust tones 0.7 | **10 / 13** (fine / coarse, colour grain, hard edges) | +0.01 / −0.02 | | |
| turret, colour pass: steel head, brass rims, brass ammo belt, olive ammo drum, `pack: {edges: 0.3}` | **14 / 15** (colour grain 3.80, band from 4.02) | −0.04 / −0.03 | | |
| hauler, colour pass: brass rams and red tail lamps on the tailgate | **13 / 15** (fine / coarse: the ore load; colour grain 2.69, band from 2.84) | +0.01 / −0.02 | | |
| turret, form pass: legged pedestal with a toothed slewing ring, `pack: {edges: 0.15}` | **14 / 17** (straight lines now in band; fine / coarse 0.84, colour grain 4.00, outline 27.8) | not shot | | |
| hauler, form pass: rounded chassis, fenders, cab (narrowing to the roof) and bed; staggered tyre tread | **14 / 17** (colour grain now in band; fine / coarse; straight lines 37.4 and outline 56.4, from 53.1 and 64.9) | not shot | | |

On the 13-metric card the versions before the pixel-feel pass score 10 / 13 (turret) and 9 / 13
(hauler).

What moved the numbers, in order of effect:

1. **Light bare steel** (`bare_steel`) for barrels, roofs and bumpers. Vanilla's brightest pixels
   on small entities are worn, unpainted metal facing the sun. Wider bevels only added edge lines.
2. **The packer's highlight pass** (`--highlights`), standing in for the paint-over's Screen
   strokes: every vanilla turret and vehicle reaches p99 = 1.0, and renders alone stop near 0.9.
3. **No hazard stripes on small entities.** One striped band on the turret pedestal was the
   largest source of saturation and fine detail.
4. **Round forms** (banded, domed `cylinder`) instead of a box head.

The pixel-feel pass (2026-12-16) moved the remaining "looks different up close" metrics:

| | stamp mill before → after | turret | hauler |
|---|---|---|---|
| fine / coarse detail | 1.14 → 0.84 | 1.03 → 0.74 | 1.49 → 0.99 |
| mid detail (2–4 px) | 0.056 → 0.066 | 0.060 → 0.079 | 0.080 → 0.079 |
| colour grain | 3.10 → 3.11 | 2.44 → 2.50 | 2.17 → 1.94 |
| hard 1 px edges | 12.7 → 10.3 % | 12.5 → 12.3 % | 22.2 → 15.6 % |

5. **No 1 px sharpening; contrast at the scale of parts.** With no post at all, the raw render
   already has vanilla's fine/coarse ratio but too little mid detail. The old 1 px unsharp mask
   added energy only at 1 px: outlines and noise. The contrast masks (`--cavity`, `--edges`) use a
   band-pass (1 px blur minus 3 px blur) as their mask, so they deepen gaps and lift rims at
   2–4 px without touching single pixels. A plain high-pass mask still sharpened at 1 px.
6. **Rounded ore lumps** instead of boxes: every box edge drew a 1 px highlight line.
7. **Weathering with hue** (chips to rust-brown and bare metal, rust tones, stains, dust, coloured
   grain). It brings surfaces close to vanilla's baseline colour grain (median 2.7 against the gun
   turret's 3.3), but the averages barely move: half of vanilla's colour grain comes from small
   parts in contrasting materials (brass ammo, a rusty gear ring, rust against grey steel). That is
   composition work for the parts library. The hauler lost some by trading its rusty-iron bed for
   steel, to fix a saturation reading that turned out to be wrong (item 9).
8. **Lanczos downsampling stays.** A bilinear (triangle) downsample softened the hauler toward the
   car but made the turret softer than the gun turret.

The chroma pass (2026-12-16) looked for changes that help every entity, not one benchmark:

9. **Chroma replaces HSV saturation** in `score.py`, the in-game report and the packer's style
   check. HSV saturation counts near-black pixels as colourful, and half of ours came from pixels
   darker than 0.15. Measured as perceptual chroma, all three benchmarks sit at or below vanilla,
   which agrees with colour grain; HSV had called the hauler too saturated, and the steel frame
   chosen to fix that made it greyer than the car and tank. The stamp mill now shows one more miss
   (chroma 8.16 against a band from 8.19): the sprite did not change, the measurement did. In game,
   the stamp mill is 3.3 chroma below the oil refinery and the turret 5.1 below the gun turret;
   the hauler matches the car.
10. **The hauler's rusty-iron frame is back**: chroma 3.55 → 4.07 (car 4.1, tank 4.7), colour
    grain 1.94 → 2.25.
11. **Rust tones 0.35 → 0.7** (more brown-to-orange variation in rust): colour grain +0.1 on all
    three, nothing else moved.

Tried on all three benchmarks and dropped, because none helped all of them:

| Change | Result |
|---|---|
| more sky light (0.8) or a fill light from the camera | brighter p95/p99 and more hard edges on all three |
| keep the contrast passes from crushing blacks to 0 | brought the stamp mill's pure-black share into vanilla's range but pushed the turret and hauler below theirs (vanilla turrets and cars have more pure black than buildings) |
| a per-object tint or per-object rust amount | colour grain unchanged |
| brass or rusty bolts and rivets (a separate role) | they cover 0.4 % of the stamp mill's pixels: no change |
| less dust and fewer stains | chroma +0.1, colour grain unchanged |
| no denoiser (512 samples), or another downsample filter | no change: the render keeps what the scene has |

So the render, denoise, downsample and post steps keep the scene's colour. The remaining gap is
in the scene itself: vanilla pairs a warm majority with a second hue family and strong accents
([STYLE_GUIDE.md](STYLE_GUIDE.md#colour-composition-measured)), and our sprites were almost one
warm hue (the turret had no strongly coloured pixels; the gun turret has 7–8 %).

The colour pass (2026-12-16) composed for that, measured by two new metrics (% strong colour,
% cool colour):

| | stamp mill before → after | turret | hauler |
|---|---|---|---|
| chroma | 8.16 → 9.33 | 6.49 → 7.46 | 4.07 → 4.56 |
| colour grain | 3.18 → 3.65 | 2.60 → 3.80 | 2.25 → 2.69 |
| % strong colour | 5.1 → 6.9 | 0.0 → 6.3 | 0.2 → 1.8 |
| % cool colour | 0.8 → 3.0 | 0.0 → 3.3 | 0.1 → 0.3 |
| in game, chroma vs peer | −3.3 → −2.2 | −5.1 → −4.3 | +0.0 → +0.7 |

12. **Polished brass and copper keep their colour.** The edge highlight blended every convex edge
    toward one neutral metal colour. Small parts are nearly all edge, so brass cartridges and
    fittings rendered grey. The highlight now takes the bare metal's colour as far as the
    material is metallic; painted edges still wear to grey steel.
13. **Library paints that render like vanilla's.** Blue paint went nearly grey on lit faces (dust,
    warm light): it is now `#2e5a82` and renders close to assembling machine 2's blue (L* 31,
    C* 14 against 35 and 16). Rusty iron is a little lighter and oranger, so its rust patches
    reach vanilla's orange. Across the three benchmarks these two changes raised colour grain by
    0.4–0.8 before any spec change.
14. **Accents where the camera looks.** The gun turret's strong colour is its brass ammo belt (new
    part `ammo_belt`), the car's its springs. Brass hoses hidden behind the hauler's bed added
    nothing; brass rams and red lamps on the tailgate did. A green cupola inside rims didn't
    register; an olive ammo drum did.
15. **Concentrated colour.** A rusty head plus brass trim pushed the turret's chroma over the gun
    turret's; a plain dark-steel head under brass rims put it in band, with the colour in the
    accents as on vanilla.

Colour grain is still a little short on all three. More chipping, rust tones 1.0 and 16 roof
greebles each moved the stamp mill by 0.05 or less. Vanilla's is spread over more mixed-material
parts than ours.

The form pass (2026-12-16) measured what reads as a "CAD look": the share of edges on long
horizontal or vertical runs, and of the outline on straight runs
([STYLE_GUIDE.md](STYLE_GUIDE.md#form-measured)). Clay and painted renders of the stamp mill gave
the same 45 %, and removing any one part (press, belt, panels, railing, tank, chimney) moved it by
a point at most: the whole vocabulary was boxes aligned to the grid. What changed:

16. **Rounded and chamfered bodies.** `housing`, `box`, `plinth` and `hopper` take `corner`;
    housings round their corners by default (`corner_style: chamfer` for assembling-machine
    corners), and `batter` leans walls in. Parts mounted on a leaning wall follow it.
17. **Pipes bend** (default radius 2.5 × the pipe's), with collars at the bends. Vents are rounded;
    greebles turn to random angles and include small drums; tanks can lie on saddles.
18. **Turrets stand on legs** under a toothed slewing ring. Fine teeth read as pixel noise, so the
    ring has 12–20 chunky ones. The legged base has less plain area than the old slab, which
    raises the turret's density metrics (fine / coarse, hard edges) for the same detail.
19. **Tyres with staggered tread.** Full-width tread blocks drew a stack of horizontal lines;
    this alone took the hauler's straight-line share from 50 to 41 %.

The stamp mill ended at 42 % against at most 27 % for vanilla buildings: its press gantry,
belt and roof plane kept long lines. The chemical works that replaced it is at 28 %. Closing the gap is composition: denser, overlapping
machinery at more angles, as in vanilla's assembling machines and refinery.

Light has matched vanilla for all three since the bare-steel pass. Before the
pixel-feel pass, Gemini picked the base-game sprite every time, and its critiques agreed on what
was left: surfaces too clean (no oil, soot, grime streaks), no loose cables, hoses or feeds, loads
that read as loose cubes rather than a pile, and big flat light roofs that read as concrete. The
pixel-feel pass answers the grime and the cubes, and the colour pass adds feeds (`ammo_belt`)
and mixed-material accents; loose cables and denser parts are still to do. Critique scores also move by ±2 between runs of the same sprite, so
compare trends, not single scores.
