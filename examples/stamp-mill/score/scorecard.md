# Scorecard: fa-stamp-mill

building, [5, 5] tiles. Compared with vanilla: assembling-machine-2, chemical-plant, centrifuge, oil-refinery, steam-engine (first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.

| Metric | Ours | Band | | assembling-machine-2 | chemical-plant | centrifuge | oil-refinery | steam-engine |
|---|---|---|---|---|---|---|---|---|
| mean brightness | 0.259 | 0.251 to 0.342 | ok | 0.307 | 0.281 | 0.312 | 0.303 | 0.293 |
| bright end (p95) | 0.729 | 0.638 to 0.801 | ok | 0.749 | 0.761 | 0.682 | 0.729 | 0.678 |
| highlights (p99) | 0.855 | 0.795 to 1.016 | ok | 0.902 | 0.976 | 0.878 | 0.851 | 0.835 |
| % pixels above 0.85 | 1.077 | -0.186 to 4.030 | ok | 1.986 | 3.030 | 1.147 | 1.037 | 0.814 |
| colour (chroma C*) | 8.982 | 8.189 to 14.029 | ok | 11.463 | 13.529 | 8.689 | 11.828 | 9.159 |
| warmth (R-B) | 0.070 | 0.022 to 0.152 | ok | 0.052 | 0.122 | 0.064 | 0.109 | 0.080 |
| fine detail | 0.117 | 0.065 to 0.204 | ok | 0.184 | 0.085 | 0.143 | 0.105 | 0.104 |
| shape contrast @16px/tile | 0.187 | 0.145 to 0.219 | ok | 0.173 | 0.197 | 0.165 | 0.199 | 0.172 |
| mid detail (2-4 px) | 0.059 | 0.046 to 0.078 | ok | 0.074 | 0.050 | 0.069 | 0.054 | 0.052 |
| fine / coarse detail | 0.719 | 0.295 to 1.028 | ok | 0.928 | 0.395 | 0.767 | 0.494 | 0.596 |
| colour grain | 3.688 | 3.813 to 8.765 | **off** | 8.265 | 5.387 | 4.313 | 5.148 | 4.727 |
| % hard 1-px edges | 7.152 | 1.124 to 11.913 | ok | 10.913 | 2.124 | 7.051 | 3.605 | 3.033 |
| % strong colour (accents) | 8.027 | 6.581 to 24.162 | ok | 14.905 | 23.162 | 7.581 | 15.410 | 8.008 |
| % cool colour | 3.949 | 2.399 to 18.192 | ok | 17.192 | 9.099 | 7.898 | 3.399 | 10.927 |
| % straight lines | 41.724 | 9.858 to 27.395 | **off** | 21.816 | 13.576 | 12.858 | 18.193 | 24.395 |
| % straight outline | 64.463 | 2.632 to 46.553 | **off** | 41.553 | 35.642 | 11.017 | 7.632 | 26.004 |
| palette distance (CIELAB) | 3.2 | up to 10.0 | ok | 7.0 | 4.6 | 5.2 | 5.9 | 4.0 |

Metrics in band: **14 / 17**

## Structure (kit build report)

* loops close: yes (17 moving objects)
* validation: 0 error(s), 0 warning(s)
* 397 objects, 15.9 per tile, height 4.53 m
