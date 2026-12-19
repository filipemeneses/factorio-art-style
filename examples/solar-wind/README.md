# Solar Wind Power

A 2×2 hybrid solar / vertical-axis wind generator built from the supplied concept image. It is a
real, placeable Factorio 2.1 power producer: **90 kW peak** (50% more than the vanilla solar
panel's 60 kW), with a local wake-interference penalty when other Solar Wind Power buildings are
close.

![Solar Wind Power beside a vanilla solar panel in Factorio](ingame/day.png)

## At a glance

| | |
|---|---|
| Entity / prototype | `fa-solar-wind` (`electric-energy-interface` based) |
| Footprint | 2×2 tiles; selection box 2×2, collision box 1.4×1.4 |
| Peak output | **90 kW**, steady day and night |
| Solo output | 90 kW |
| Neighbour rule | each other Solar Wind Power footprint with edge-to-edge distance ≤ 2 tiles applies a 25% loss (multiplicative) |
| Floor | 25% of nominal = **22.5 kW** |
| In-game feedback | status tooltip (green clear-airflow / yellow wake-loss with live kW) and cabinet lamps |
| Recipe | 4 solar panel + 8 steel plate + 10 iron gear wheel + 12 copper cable + 6 electronic circuit → 1, enabled from the start |
| Sprite | 24-frame spinning rotor loop; 1.0× solar-panel fine detail in the in-game capture |

## Install / play

- The finished mod is [mods/fa-solar-wind](../../mods/fa-solar-wind/). Copy that folder into Factorio's `mods` directory, or
  copy [fa-solar-wind_0.1.0.zip](fa-solar-wind_0.1.0.zip) there unchanged.
- It targets Factorio 2.1 and depends only on `base`.
- Find **Solar Wind Power** in the crafting menu's energy group. The recipe is unlocked at start.
- Connect it to an electric network like any generator. Its output is capped at the current
  rating; it only supplies the demand the network actually draws.

## Power rules

Distance is measured between the two 2×2 footprints, not between their centres. For two buildings
at centres `(x1,y1)` and `(x2,y2)`:

```
gap_x = max(0, |x1 - x2| - 2)
gap_y = max(0, |y1 - y2| - 2)
penalised when sqrt(gap_x² + gap_y²) <= 2.0
```

So an adjacent neighbour (0 gap), a 1-tile gap and a 2-tile gap all count. A 3-tile gap is clear.
One-tile gaps on both sides of a diagonal (1.414) count; two-tile gaps on both sides (2.828) do not.
Only other `fa-solar-wind` buildings count. Vanilla solar panels, radars, power poles and other
entities are ignored. Each penalty is 25% off the nominal rating, compounded multiplicatively:

| Nearby Solar Wind Power buildings | Output |
|---:|---:|
| 0 | 90.0 kW |
| 1 | 67.5 kW |
| 2 | 50.625 kW |
| 3 | 37.969 kW |
| 4 | 28.477 kW |
| 5 or more | 22.5 kW (25% floor) |

The penalty is mutual and recalculated immediately when a building is placed, cloned, mined,
killed or removed by script. The tooltip shows `Clear airflow: 90.0 kW` in green or
`Wake loss: 67.5 kW (1 nearby)` in yellow, so a cluster's performance is visible without opening
any menus. The control cabinet keeps a lit green run lamp and a smaller amber indicator.

The tunable values live at the top of [control.lua](../../mods/fa-solar-wind/control.lua):
`NOMINAL_W = 90000`, `NEIGHBOUR_LIMIT = 2.0`, `LOSS_PER_NEIGHBOUR = 0.25`,
`OUTPUT_FLOOR = 0.25`. Changing them and reloading the save is enough; there is no per-entity
state to migrate.

### Why a runtime `electric-energy-interface`?

Factorio's solar-panel prototype has a fixed production value, so it cannot express a per-building
neighbour penalty. Solar Wind Power therefore copies the engine's scriptable
`electric-energy-interface` as a proper power source. On every placement or removal,
`control.lua` sets:

- `electric_interface_mode = primary_output`
- `power_production = watts` (the energy-source ceiling)
- `output_flow_limit = watts / 60` — Factorio 2.1 reads/writes this per-tick delivery cap as
  joules per tick, so 90 kW is 1500 and 67.5 kW is 1125. `power_production` alone only changes
  buffer refill; without also lowering `output_flow_limit`, a previously full buffer keeps
  delivering the old rate for a while. Both are set to the same current rating.

The final headless test measures real accumulator charging, not just the variables: one turbine
adds 90,000 J in one second; two adjacent turbines add 135,000 J (their combined 67.5 + 67.5 kW
cap), not 180,000 J; removing the neighbour returns the next second to 90,000 J.

## Art and model

The concept is mapped in ten annotated regions in [solar_wind.yaml](solar_wind.yaml). The main
read is preserved: three broad twisted sheet vanes wrapping a ribbed vertical mast, dark
photovoltaic strips on the upper outer faces, a flanged hub with radial twin-rail spokes, a
two-tier bearing cradle, four splayed twin-beam outriggers with bolted feet, silver slatted
radiator banks on both sides, a south-facing banded alternator with a copper winding and feed
elbow, a control cabinet with green/amber lamps and ceramic insulators, and rear buffer/capacitor
service hardware.

- The 24-frame loop rotates one symmetry period (1/3 turn = 120°), 5° per frame, with both blade
  and cell meshes sharing one true rotor axis. No loop seams or strobing.
- [make_rotor.py](make_rotor.py) procedurally builds the helical blades, hub, spokes and 90
  photovoltaic cell pads as two GLBs under `assets/`. Re-run it with Blender 5.x after editing.
- The model is 57 parts / 253 objects, 3.27 m tall. The footprint is deliberately full: the
  2×2 selection box spans −1…1 and the graphic is 0.97× that width.
- `tools/kit.py` renders with the fixed 45° industrial camera and west sun. The sprite is packed
  with `pack: {highlights: 0.28, edges: 0.035, cavity: 0.56, clarity: 0.095}` after a first pass
  was flagged for hard 1-px edges and over-detailed highlights.
- The lamp glow layer is folded into the always-running animation because
  `ElectricEnergyInterface` has no `working_visualisations` hook; the green and amber LEDs are
  visible at night.

## Files

| Path | Contents |
|---|---|
| [solar_wind.yaml](solar_wind.yaml) | Full editable kit spec, palette, region notes, prototype, pack settings |
| [make_rotor.py](make_rotor.py), `assets/` | Reproducible rotor geometry generator and its two exported GLBs |
| [reference.png](reference.png) | Supplied concept image copied for the source mapping |
| [preview/](preview/) | Packed day/night preview PNG and looping GIF from the rig |
| [ingame/](ingame/) | Real Factorio day, night, animation and report beside a vanilla solar panel |
| [score/](score/scorecard.md) | Style audit card, diagnostic overlay and JSON |
| [mods/fa-solar-wind/](../../mods/fa-solar-wind/) | Playable, self-contained mod (control logic, locale, graphics, test scenario) |
| [fa-solar-wind_0.1.0.zip](fa-solar-wind_0.1.0.zip) | Ready-to-install mod archive of that folder |

## Rebuild and verification

From the repository root, with the repo `.venv` and Blender 5.x (`BLENDER_EXE`):

```powershell
# Optional: regenerate the mesh assets after editing make_rotor.py
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 --python examples\solar-wind\make_rotor.py

# Build the model, render the 24-frame loop, pack sprites and keep data.lua/control.lua
.venv\Scripts\python.exe tools\kit.py all examples\solar-wind\solar_wind.yaml --mod mods\fa-solar-wind

# Required checks
.venv\Scripts\python.exe tools\lint.py mods\fa-solar-wind
.venv\Scripts\python.exe tools\score.py examples\solar-wind\solar_wind.yaml --mod mods\fa-solar-wind
.venv\Scripts\python.exe tools\ingame_shot.py mods\fa-solar-wind --compare solar-panel --out examples\solar-wind\ingame --frames 24 --every 4
```

The power regression is shipped inside the mod as a headless Factorio 2.1 test scenario. Put a
copy of the mod into a throwaway mod directory and run:

```powershell
factorio.exe --mod-directory <throwaway-mods> --test-scenario fa-solar-wind/power-test --disable-audio
```

It verifies 32 assertions and exits 0 with `SUMMARY passed=32 failed=0`; the scenario source is
[mods/fa-solar-wind/scenarios/power-test/control.lua](../../mods/fa-solar-wind/scenarios/power-test/control.lua).

`kit.py all` preserves an existing `data.lua` but regenerates the basic
`locale/en/locale.cfg`. The tooltip descriptions, recipe name and custom-status strings therefore
live in a separate `locale/en/solar-wind.cfg`, which Factorio loads alongside the generated file.

### Results from the final build

- Kit build: **0 validation errors, 0 warnings**; two spin motions close with no strobing.
- `tools/lint.py`: **0 errors, 0 warnings, 1 info note** (the generated 64 px icon carries no
  hand-tuned mipmap chain; the game still generates its mipmaps).
- `tools/ingame_shot.py --compare solar-panel`: both report `working`; the Solar Wind Power has
  fine detail 0.183 vs solar 0.181, p99 0.96 vs 0.95, 24-frame loop with 4.4% changing pixels.
  Its tall tower casts a longer eastward shadow than the low panel, which is expected for a
  3.27 m structure.
- `tools/score.py`: **7/7 style rules passed, 17/17 metrics in band**, 0 metrics outside the
  peers' extended bands (26 vanilla building peers).
- Headless power regression: **32 passed, 0 failed**. It covers 90 kW solo charge, 67.5 kW
  adjacent pair (measured 135 kW combined, not 180), stacked 50.625 kW, 2-tile inclusive boundary,
  3-tile clear boundary, diagonal edge distance, removal by script destroy, vanilla solar panel
  ignored (not a neighbour), and the clamped formula for 5+ neighbours.

### Notes / remaining optional work

- Output is steady day and night (the wind component is treated as complementary generation).
  The neighbour rule is independent of time of day.
- Icon mipmaps are the only lint note. They are optional and have not been hand-tuned.
- Custom remnants were not authored; the entity deliberately leaves the vanilla
  `solar-panel-remnants`.
