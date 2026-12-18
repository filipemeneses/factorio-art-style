# In-game creature check: fa-arc-mite

| check | result | numbers |
|---|---|---|
| mites latch onto poles | pass | 3 latched, 15 walking at tick 640 |
| the network pays for the drain | pass | statistics 5456 kW for 5900 kW latched (0.92); raw {'small-arc-mite': 32600, 'medium-arc-mite': 0, 'big-arc-mite': 58333.33203125} |
| a nest hatches | pass | 2 hatched by tick 640 |
| fed mites split or lay nests | pass | 24 splits, 2 nests laid |
| the test networks are separate | pass | network ids 2 and 6 |
| they let go when the power is cut | pass | 15 fled; still on network A: 0 |
| they find another live network | pass | on network B: 8 |
| turrets shoot latched mites | pass | 8 latched kills, corpses 0 -> 10 |
| a nest erupts near an attractive pole | pass |  |

Peers' lit pixels (value = max RGB), day, zoom 2:

| peer | pixels | value p5 / mean / p95 |
|---|---|---|
| small-biter | 7541 | 0.40 / 0.62 / 0.83 |
| medium-biter | 15255 | 0.41 / 0.61 / 0.84 |
| small-wriggler-pentapod | 6528 | 0.31 / 0.53 / 0.75 |
| small-arc-mite | 7353 | 0.29 / 0.54 / 0.97 |
| medium-arc-mite | 14359 | 0.22 / 0.42 / 0.81 |
| big-arc-mite | 23297 | 0.18 / 0.40 / 0.88 |

Raw numbers per check:

```json
{
 "latched": {
  "latched": 3,
  "walking": 15,
  "nests": 1,
  "drain_w": 4100000,
  "poles": [
   {
    "name": "small-electric-pole",
    "x": -20.5,
    "y": 0.5,
    "mites": 2
   },
   {
    "name": "substation",
    "x": 6,
    "y": 1,
    "mites": 1
   }
  ],
  "total_latches": 3,
  "fled": 0,
  "splits": 0,
  "nests_laid": 0,
  "erupted": 0,
  "hatched": 2,
  "tick": 640,
  "network_a": 2,
  "network_b": 6
 },
 "drain": {
  "latched": 9,
  "walking": 9,
  "nests": 1,
  "drain_w": 5900000,
  "poles": [
   {
    "name": "small-electric-pole",
    "x": -20.5,
    "y": 0.5,
    "mites": 3
   },
   {
    "name": "medium-electric-pole",
    "x": -13.5,
    "y": 0.5,
    "mites": 4
   },
   {
    "name": "big-electric-pole",
    "x": -4,
    "y": 1,
    "mites": 1
   },
   {
    "name": "substation",
    "x": 6,
    "y": 1,
    "mites": 1
   }
  ],
  "total_latches": 9,
  "fled": 0,
  "splits": 0,
  "nests_laid": 0,
  "erupted": 0,
  "hatched": 2,
  "tick": 1000,
  "flow": {
   "small-arc-mite": 32600,
   "medium-arc-mite": 0,
   "big-arc-mite": 58333.33203125
  }
 },
 "fed": {
  "latched": 15,
  "walking": 32,
  "nests": 3,
  "drain_w": 10900000,
  "poles": [
   {
    "name": "small-electric-pole",
    "x": -20.5,
    "y": 0.5,
    "mites": 3
   },
   {
    "name": "medium-electric-pole",
    "x": -13.5,
    "y": 0.5,
    "mites": 4
   },
   {
    "name": "big-electric-pole",
    "x": -4,
    "y": 1,
    "mites": 6
   },
   {
    "name": "substation",
    "x": 6,
    "y": 1,
    "mites": 2
   }
  ],
  "total_latches": 15,
  "fled": 0,
  "splits": 24,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "tick": 1650
 },
 "cut": {
  "latched": 0,
  "walking": 47,
  "nests": 3,
  "drain_w": 0,
  "poles": {},
  "total_latches": 15,
  "fled": 15,
  "splits": 24,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "tick": 2050
 },
 "refuge": {
  "latched": 8,
  "walking": 39,
  "nests": 3,
  "drain_w": 7400000,
  "poles": [
   {
    "name": "big-electric-pole",
    "x": 0,
    "y": -40,
    "mites": 6
   },
   {
    "name": "medium-electric-pole",
    "x": 6.5,
    "y": -40.5,
    "mites": 2
   }
  ],
  "total_latches": 23,
  "fled": 15,
  "splits": 24,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "tick": 3200
 },
 "turret": {
  "latched": 0,
  "walking": 1,
  "nests": 3,
  "drain_w": 0,
  "poles": {},
  "total_latches": 23,
  "fled": 15,
  "splits": 24,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "turret_kills": 8,
  "tick": 3800,
  "corpses_before": 0,
  "corpses_after": 10
 }
}
```
