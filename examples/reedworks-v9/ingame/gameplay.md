# In-game check: fa-reedworks-v9

Factorio 2.1.25, day shot at zoom 1 (32 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.34 / 0.85 / 1.00 | 14.0 | 0.199 | 0.50 | +2.41 |
| chemical-plant | subject | north | working | 0.33 / 0.76 / 0.98 | 16.7 | 0.169 | 0.50 | +0.66 |
| fa-reedworks-v8 | subject | north | working | 0.35 / 0.78 / 0.95 | 14.7 | 0.267 | 0.50 | +2.06 |
| fa-reedworks-v9 | subject | north | working | 0.34 / 0.77 / 0.94 | 14.4 | 0.271 | 0.50 | +2.06 |
| fa-reedworks-v9 | subject | north | fluid_ingredient_shortage | 0.33 / 0.76 / 0.93 | 14.1 | 0.264 | 0.50 | +2.06 |

Compared with oil-refinery:

* **chemical-plant (north)**: fine detail 0.85x, highlights (p99) -0.02, mean brightness -0.02, chroma +2.7, shadow darkness +0.00.
* **fa-reedworks-v8 (north)**: fine detail 1.34x, highlights (p99) -0.05, mean brightness +0.01, chroma +0.6, shadow darkness +0.00.
* **fa-reedworks-v9 (north)**: fine detail 1.36x, highlights (p99) -0.06, mean brightness -0.00, chroma +0.4, shadow darkness +0.00.
* **fa-reedworks-v9 (north)**: fine detail 1.33x, highlights (p99) -0.07, mean brightness -0.02, chroma +0.1, shadow darkness +0.00.
