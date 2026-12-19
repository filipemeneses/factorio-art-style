# In-game check: fa-brick-kiln

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| stone-furnace | compare | north | working | 0.46 / 0.98 / 1.00 | 29.6 | 0.142 | 0.50 | +0.66 |
| fa-brick-kiln | subject | north | working | 0.38 / 0.69 / 0.81 | 15.1 | 0.133 | 0.50 | +1.14 |

Compared with stone-furnace:

* **fa-brick-kiln (north)**: fine detail 0.93x, highlights (p99) -0.19, mean brightness -0.08, chroma -14.5, shadow darkness -0.00.
