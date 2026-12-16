# Scorecard: fa-ore-hauler

vehicle, [2, 3] tiles. Compared with vanilla: car, tank (first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.

| Metric | Ours | Band | | car | tank |
|---|---|---|---|---|---|
| mean brightness | 0.286 | 0.249 to 0.326 | ok | 0.296 | 0.279 |
| bright end (p95) | 0.824 | 0.717 to 0.840 | ok | 0.800 | 0.757 |
| highlights (p99) | 0.949 | 0.936 to 1.016 | ok | 0.976 | 0.976 |
| % pixels above 0.85 | 3.935 | 1.590 to 4.782 | ok | 3.782 | 2.590 |
| colour (chroma C*) | 4.068 | 3.621 to 5.176 | ok | 4.121 | 4.676 |
| warmth (R-B) | 0.019 | 0.006 to 0.068 | ok | 0.038 | 0.036 |
| fine detail | 0.168 | 0.114 to 0.217 | ok | 0.197 | 0.134 |
| shape contrast @16px/tile | 0.208 | 0.182 to 0.227 | ok | 0.207 | 0.202 |
| mid detail (2-4 px) | 0.078 | 0.063 to 0.081 | ok | 0.077 | 0.067 |
| fine / coarse detail | 1.015 | 0.584 to 0.938 | **off** | 0.838 | 0.684 |
| colour grain | 2.253 | 2.835 to 4.240 | **off** | 3.335 | 3.740 |
| % hard 1-px edges | 15.344 | 5.794 to 15.007 | **off** | 14.007 | 6.794 |
| palette distance (CIELAB) | 2.8 | up to 8.7 | ok | 5.7 | 5.2 |

Metrics in band: **10 / 13**

## Structure (kit build report)

* loops close: yes (0 moving objects)
* validation: 0 error(s), 0 warning(s)
* 210 objects, 35.0 per tile, height 1.36 m
