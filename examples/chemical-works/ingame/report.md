# In-game check: fa-chemical-works

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | no_recipe | 0.31 / 0.73 / 0.85 | 12.0 | 0.099 | 0.50 | +2.89 |
| chemical-plant | compare | north | working | 0.35 / 0.77 / 0.98 | 16.1 | 0.089 | 0.50 | +1.16 |
| fa-chemical-works | subject | north | working | 0.28 / 0.60 / 0.79 | 10.7 | 0.098 | 0.50 | +2.17 |

Compared with oil-refinery:

* **fa-chemical-works (north)**: fine detail 0.99x, highlights (p99) -0.06, mean brightness -0.03, chroma -1.3, shadow darkness -0.00.

## Problems

* oil-refinery (north): no_recipe
