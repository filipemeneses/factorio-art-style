# In-game check: fa-brick-kiln

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| stone-furnace | compare | north | working | 0.47 / 1.00 / 1.00 | 30.8 | 0.137 | 0.50 | +0.66 |
| fa-brick-kiln | subject | north | working | 0.38 / 0.65 / 0.94 | 14.4 | 0.119 | 0.50 | +1.17 |

Compared with stone-furnace:

* **fa-brick-kiln (north)**: fine detail 0.87x, highlights (p99) -0.06, mean brightness -0.09, chroma -16.4, shadow darkness -0.00.
