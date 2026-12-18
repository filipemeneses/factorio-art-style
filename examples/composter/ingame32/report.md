# In-game check: fa-composter

Factorio 2.1.25, day shot at zoom 1 (32 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.34 / 0.85 / 1.00 | 14.0 | 0.195 | 0.50 | +2.41 |
| fa-composter | subject | north | working | 0.31 / 0.64 / 0.91 | 12.3 | 0.207 | 0.50 | +0.97 |

Compared with oil-refinery:

* **fa-composter (north)**: fine detail 1.06x, highlights (p99) -0.09, mean brightness -0.03, chroma -1.8, shadow darkness -0.00.
