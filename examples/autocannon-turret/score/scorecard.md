# Scorecard: fa-autocannon-turret

turret, [2, 2] tiles. Compared with vanilla: gun-turret, laser-turret (first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.

| Metric | Ours | Band | | gun-turret | laser-turret |
|---|---|---|---|---|---|
| mean brightness | 0.342 | 0.273 to 0.385 | ok | 0.303 | 0.355 |
| bright end (p95) | 0.894 | 0.780 to 1.009 | ok | 0.820 | 0.969 |
| highlights (p99) | 0.976 | 0.960 to 1.040 | ok | 1.000 | 1.000 |
| % pixels above 0.85 | 6.851 | 3.297 to 12.076 | ok | 4.297 | 11.076 |
| colour (chroma C*) | 6.492 | 5.975 to 7.802 | ok | 7.302 | 6.475 |
| warmth (R-B) | 0.066 | 0.032 to 0.099 | ok | 0.069 | 0.062 |
| fine detail | 0.165 | 0.145 to 0.197 | ok | 0.165 | 0.177 |
| shape contrast @16px/tile | 0.204 | 0.185 to 0.282 | ok | 0.205 | 0.262 |
| mid detail (2-4 px) | 0.079 | 0.076 to 0.104 | ok | 0.080 | 0.100 |
| fine / coarse detail | 0.741 | 0.469 to 0.787 | ok | 0.687 | 0.569 |
| colour grain | 2.602 | 4.022 to 5.292 | **off** | 4.522 | 4.792 |
| % hard 1-px edges | 12.239 | 9.920 to 13.582 | ok | 10.920 | 12.582 |
| palette distance (CIELAB) | 3.2 | up to 8.2 | ok | 5.2 | 5.2 |

Metrics in band: **12 / 13**

## Structure (kit build report)

* loops close: yes (0 moving objects)
* validation: 0 error(s), 0 warning(s)
* 89 objects, 22.2 per tile, height 1.16 m
