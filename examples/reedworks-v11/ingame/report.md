# In-game check: fa-reedworks-v11

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.35 / 0.85 / 1.00 | 13.9 | 0.101 | 0.50 | +2.41 |
| chemical-plant | subject | north | working | 0.33 / 0.77 / 0.98 | 16.6 | 0.090 | 0.50 | +0.66 |
| fa-reedworks-v10 | subject | north | working | 0.35 / 0.76 / 0.92 | 14.6 | 0.105 | 0.50 | +2.06 |
| fa-reedworks-v11 | subject | north | working | 0.34 / 0.76 / 0.92 | 14.2 | 0.104 | 0.50 | +2.06 |
| fa-reedworks-v11 | subject | north | fluid_ingredient_shortage | 0.33 / 0.75 / 0.92 | 14.0 | 0.101 | 0.50 | +2.16 |

Compared with oil-refinery:

* **chemical-plant (north)**: fine detail 0.89x, highlights (p99) -0.02, mean brightness -0.02, chroma +2.7, shadow darkness +0.00.
* **fa-reedworks-v10 (north)**: fine detail 1.04x, highlights (p99) -0.08, mean brightness +0.00, chroma +0.7, shadow darkness +0.00.
* **fa-reedworks-v11 (north)**: fine detail 1.03x, highlights (p99) -0.08, mean brightness -0.00, chroma +0.3, shadow darkness +0.00.
* **fa-reedworks-v11 (north)**: fine detail 1.00x, highlights (p99) -0.08, mean brightness -0.01, chroma +0.1, shadow darkness +0.00.
