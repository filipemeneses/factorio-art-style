# In-game check: fa-reedworks-v2

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.34 / 0.85 / 1.00 | 13.9 | 0.101 | 0.50 | +2.41 |
| fa-reedworks | subject | north | working | 0.32 / 0.71 / 0.96 | 12.2 | 0.106 | 0.50 | +2.52 |
| fa-reedworks-v2 | subject | north | working | 0.29 / 0.66 / 0.88 | 10.9 | 0.114 | 0.50 | +2.47 |
| fa-reedworks-v2 | subject | north | fluid_ingredient_shortage | 0.27 / 0.63 / 0.86 | 10.5 | 0.109 | 0.50 | +2.48 |

Compared with oil-refinery:

* **fa-reedworks (north)**: fine detail 1.05x, highlights (p99) -0.04, mean brightness -0.03, chroma -1.8, shadow darkness -0.00.
* **fa-reedworks-v2 (north)**: fine detail 1.13x, highlights (p99) -0.12, mean brightness -0.06, chroma -3.0, shadow darkness +0.00.
* **fa-reedworks-v2 (north)**: fine detail 1.08x, highlights (p99) -0.14, mean brightness -0.07, chroma -3.4, shadow darkness +0.00.
