# In-game creature check: fa-arc-mite

| check | result | numbers |
|---|---|---|
| mites latch onto poles | pass | 3 latched, 14 walking at tick 640 |
| the network pays for the drain | pass | statistics 4380 kW for 4400 kW latched (1.00); raw {'small-arc-mite': 14666.666666666666, 'medium-arc-mite': 0, 'big-arc-mite': 58333.33203125} |
| a nest hatches | pass | 1 hatched by tick 640 |
| fed mites split or lay nests | pass | 14 splits, 2 nests laid |
| the test networks are separate | pass | network ids 2 and 6 |
| they let go when the power is cut | pass | 15 fled; still on network A: 0 |
| they find another live network | pass | on network B: 8 |
| turrets shoot latched mites | pass | 8 latched kills, corpses 0 -> 8 |
| a nest erupts near an attractive pole | pass |  |

Peers' lit pixels (value = max RGB), day, zoom 2:

| peer | pixels | value p5 / mean / p95 |
|---|---|---|
| small-biter | 7671 | 0.36 / 0.61 / 0.82 |
| medium-biter | 14953 | 0.37 / 0.59 / 0.83 |
| small-wriggler-pentapod | 6457 | 0.30 / 0.53 / 0.75 |
| small-arc-mite | 7384 | 0.29 / 0.55 / 1.00 |
| medium-arc-mite | 14421 | 0.24 / 0.43 / 0.83 |
| big-arc-mite | 23464 | 0.20 / 0.41 / 0.93 |

Raw numbers per check:

```json
{
 "latched": {
  "latched": 3,
  "walking": 14,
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
  "hatched": 1,
  "tick": 640,
  "network_a": 2,
  "network_b": 6
 },
 "drain": {
  "latched": 4,
  "walking": 13,
  "nests": 1,
  "drain_w": 4400000,
  "poles": [
   {
    "name": "small-electric-pole",
    "x": -20.5,
    "y": 0.5,
    "mites": 2
   },
   {
    "name": "medium-electric-pole",
    "x": -13.5,
    "y": 0.5,
    "mites": 1
   },
   {
    "name": "substation",
    "x": 6,
    "y": 1,
    "mites": 1
   }
  ],
  "total_latches": 4,
  "fled": 0,
  "splits": 0,
  "nests_laid": 0,
  "erupted": 0,
  "hatched": 1,
  "tick": 1000,
  "flow": {
   "small-arc-mite": 14666.666666666666,
   "medium-arc-mite": 0,
   "big-arc-mite": 58333.33203125
  }
 },
 "fed": {
  "latched": 14,
  "walking": 23,
  "nests": 3,
  "drain_w": 13800000,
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
    "mites": 2
   },
   {
    "name": "substation",
    "x": 6,
    "y": 1,
    "mites": 5
   }
  ],
  "total_latches": 14,
  "fled": 0,
  "splits": 14,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "tick": 1650
 },
 "cut": {
  "latched": 0,
  "walking": 37,
  "nests": 3,
  "drain_w": 0,
  "poles": {},
  "total_latches": 15,
  "fled": 15,
  "splits": 14,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "tick": 2050
 },
 "refuge": {
  "latched": 8,
  "walking": 29,
  "nests": 3,
  "drain_w": 9700000,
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
  "splits": 14,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "tick": 3200
 },
 "turret": {
  "latched": 0,
  "walking": 0,
  "nests": 3,
  "drain_w": 0,
  "poles": {},
  "total_latches": 23,
  "fled": 15,
  "splits": 14,
  "nests_laid": 2,
  "erupted": 0,
  "hatched": 7,
  "turret_kills": 8,
  "tick": 3800,
  "corpses_before": 0,
  "corpses_after": 8
 }
}
```
