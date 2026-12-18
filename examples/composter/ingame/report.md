# In-game check: fa-composter

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.34 / 0.85 / 1.00 | 13.9 | 0.101 | 0.50 | +2.41 |
| fa-composter | subject | north | working | 0.31 / 0.64 / 0.91 | 12.2 | 0.096 | 0.50 | +1.00 |
| fa-composter | subject | north | item_ingredient_shortage | 0.30 / 0.63 / 0.85 | 11.9 | 0.096 | 0.50 | +1.00 |

Compared with oil-refinery:

* **fa-composter (north)**: fine detail 0.95x, highlights (p99) -0.09, mean brightness -0.04, chroma -1.7, shadow darkness -0.00.
* **fa-composter (north)**: fine detail 0.95x, highlights (p99) -0.15, mean brightness -0.04, chroma -2.1, shadow darkness -0.00.
