# Solar Wind Power

A 2×2 hybrid solar-wind generator for Factorio 2.1. It adds a placeable, craftable building with
a 24-frame spinning helical rotor and photovoltaic collector caps.

## Stats

- **Peak output: 90 kW** — 50% more than a vanilla solar panel's 60 kW.
- Steady output day and night.
- Each other Solar Wind Power whose 2×2 footprint is within 2 tiles of this one lowers its
  output by 25% (multiplicative): 90 → 67.5 → 50.625 → 37.97 → 28.48 kW, flooring at 22.5 kW.
- Distance is shortest edge-to-edge footprint distance and is inclusive at 2 tiles. A 3-tile gap
  is clear. Only `fa-solar-wind` buildings interact; vanilla solar panels are ignored.
- Hover the entity to read its live output: green `Clear airflow` when at 90 kW, yellow
  `Wake loss` with nearby count when penalised.

## Use

Copy the `fa-solar-wind_0.1.0` folder (or its zip) to your Factorio `mods` directory and enable
it. It needs only the base game. The recipe is enabled from the start and appears under the
energy crafting group:

> 4 solar panel + 8 steel plate + 10 iron gear wheel + 12 copper cable + 6 electronic circuit → 1 Solar Wind Power

Connect it to any electric network as a generator. It supplies only the power consumers actually
demand, up to its current rating.

## Tuning

`control.lua` starts with these constants:

```lua
local NOMINAL_W = 90000
local NEIGHBOUR_LIMIT = 2.0
local LOSS_PER_NEIGHBOUR = 0.25
local OUTPUT_FLOOR = 0.25
```

The values are read whenever a turbine is placed, removed, cloned or refreshed by script; no
per-entity migration is required. The entity uses the engine's scriptable
`electric-energy-interface` type because a static solar-panel prototype cannot express a local
runtime penalty.

## Test scenario

This mod ships a headless regression scenario at `scenarios/power-test/`. From a throwaway mod
profile:

```
factorio --mod-directory <profile-mods> --test-scenario fa-solar-wind/power-test --disable-audio
```

It checks 32 assertions covering charge rate, stacking, boundary distances, removal and status
feedback. The test file is `scenarios/power-test/control.lua`.
