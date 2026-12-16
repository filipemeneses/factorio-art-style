# In-game check: fa-stamp-mill

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Saturation | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | no_recipe | 0.31 / 0.73 / 0.85 | 0.41 | 0.099 | 0.50 | +2.41 |
| fa-stamp-mill | subject | north | working | 0.29 / 0.80 / 0.92 | 0.37 | 0.173 | 0.50 | +1.44 |

Compared with oil-refinery:

* **fa-stamp-mill (north)**: fine detail 1.75x, highlights (p99) +0.07, mean brightness -0.02, saturation -0.04, shadow darkness -0.00.

## Problems

* oil-refinery (north): no_recipe
