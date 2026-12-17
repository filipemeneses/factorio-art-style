# In-game check: fa-reedworks-v10

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | working | 0.34 / 0.85 / 1.00 | 13.9 | 0.101 | 0.50 | +2.41 |
| chemical-plant | subject | north | working | 0.33 / 0.77 / 0.98 | 16.7 | 0.090 | 0.50 | +0.66 |
| fa-reedworks | subject | north | working | 0.32 / 0.71 / 0.96 | 12.2 | 0.106 | 0.50 | +2.53 |
| fa-reedworks-v2 | subject | north | working | 0.29 / 0.66 / 0.89 | 10.9 | 0.114 | 0.50 | +2.48 |
| fa-reedworks-v3 | subject | north | working | 0.35 / 0.78 / 0.90 | 12.2 | 0.129 | 0.50 | +1.98 |
| fa-reedworks-v4 | subject | north | working | 0.34 / 0.75 / 0.88 | 13.6 | 0.131 | 0.50 | +1.98 |
| fa-reedworks-v5 | subject | north | working | 0.35 / 0.78 / 0.93 | 12.5 | 0.134 | 0.50 | +2.03 |
| fa-reedworks-v6 | subject | north | working | 0.35 / 0.80 / 0.93 | 14.1 | 0.140 | 0.50 | +2.06 |
| fa-reedworks-v7 | subject | north | working | 0.35 / 0.79 / 0.95 | 14.8 | 0.131 | 0.50 | +2.06 |
| fa-reedworks-v8 | subject | north | working | 0.35 / 0.79 / 0.94 | 14.6 | 0.132 | 0.50 | +2.06 |
| fa-reedworks-v9 | subject | north | working | 0.34 / 0.77 / 0.93 | 14.4 | 0.131 | 0.50 | +2.06 |
| fa-reedworks-v10 | subject | north | working | 0.35 / 0.75 / 0.92 | 14.7 | 0.105 | 0.50 | +2.06 |
| fa-reedworks-v10 | subject | north | fluid_ingredient_shortage | 0.33 / 0.75 / 0.92 | 14.2 | 0.102 | 0.50 | +2.06 |

Compared with oil-refinery:

* **chemical-plant (north)**: fine detail 0.89x, highlights (p99) -0.02, mean brightness -0.01, chroma +2.8, shadow darkness -0.00.
* **fa-reedworks (north)**: fine detail 1.05x, highlights (p99) -0.04, mean brightness -0.03, chroma -1.7, shadow darkness -0.00.
* **fa-reedworks-v2 (north)**: fine detail 1.12x, highlights (p99) -0.11, mean brightness -0.06, chroma -3.0, shadow darkness +0.00.
* **fa-reedworks-v3 (north)**: fine detail 1.28x, highlights (p99) -0.10, mean brightness +0.01, chroma -1.7, shadow darkness +0.00.
* **fa-reedworks-v4 (north)**: fine detail 1.30x, highlights (p99) -0.12, mean brightness -0.00, chroma -0.3, shadow darkness +0.00.
* **fa-reedworks-v5 (north)**: fine detail 1.32x, highlights (p99) -0.07, mean brightness +0.01, chroma -1.4, shadow darkness +0.00.
* **fa-reedworks-v6 (north)**: fine detail 1.39x, highlights (p99) -0.07, mean brightness +0.01, chroma +0.2, shadow darkness +0.00.
* **fa-reedworks-v7 (north)**: fine detail 1.30x, highlights (p99) -0.05, mean brightness +0.01, chroma +0.9, shadow darkness +0.00.
* **fa-reedworks-v8 (north)**: fine detail 1.30x, highlights (p99) -0.06, mean brightness +0.01, chroma +0.7, shadow darkness +0.00.
* **fa-reedworks-v9 (north)**: fine detail 1.30x, highlights (p99) -0.07, mean brightness -0.00, chroma +0.5, shadow darkness +0.00.
* **fa-reedworks-v10 (north)**: fine detail 1.04x, highlights (p99) -0.08, mean brightness +0.00, chroma +0.8, shadow darkness +0.00.
* **fa-reedworks-v10 (north)**: fine detail 1.01x, highlights (p99) -0.08, mean brightness -0.01, chroma +0.3, shadow darkness +0.00.
