# In-game check: fa-reedworks-v3

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.35 / 0.85 / 1.00 | 13.9 | 0.101 | 0.50 | +2.41 |
| chemical-plant | subject | north | working | 0.33 / 0.77 / 0.98 | 16.6 | 0.088 | 0.50 | +0.66 |
| fa-reedworks | subject | north | working | 0.32 / 0.71 / 0.96 | 12.2 | 0.106 | 0.50 | +2.52 |
| fa-reedworks-v2 | subject | north | working | 0.29 / 0.66 / 0.88 | 10.9 | 0.114 | 0.50 | +2.48 |
| fa-reedworks-v3 | subject | north | working | 0.35 / 0.78 / 0.90 | 12.1 | 0.129 | 0.50 | +1.98 |
| fa-reedworks-v3 | subject | north | fluid_ingredient_shortage | 0.34 / 0.77 / 0.89 | 11.8 | 0.127 | 0.50 | +1.97 |

Compared with oil-refinery:

* **chemical-plant (north)**: fine detail 0.87x, highlights (p99) -0.02, mean brightness -0.02, chroma +2.7, shadow darkness -0.00.
* **fa-reedworks (north)**: fine detail 1.05x, highlights (p99) -0.04, mean brightness -0.03, chroma -1.7, shadow darkness -0.00.
* **fa-reedworks-v2 (north)**: fine detail 1.13x, highlights (p99) -0.12, mean brightness -0.06, chroma -3.0, shadow darkness +0.00.
* **fa-reedworks-v3 (north)**: fine detail 1.28x, highlights (p99) -0.10, mean brightness +0.01, chroma -1.8, shadow darkness +0.00.
* **fa-reedworks-v3 (north)**: fine detail 1.26x, highlights (p99) -0.11, mean brightness -0.01, chroma -2.1, shadow darkness +0.00.
