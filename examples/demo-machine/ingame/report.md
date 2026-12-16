# In-game check: fa-demo-machine

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Saturation | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| assembling-machine-2 | compare | north | working | 0.32 / 0.77 / 0.92 | 0.38 | 0.164 | 0.50 | +0.23 |
| fa-demo-machine | subject | north | working | 0.33 / 0.80 / 0.95 | 0.38 | 0.157 | 0.50 | +0.75 |

Compared with assembling-machine-2:

* **fa-demo-machine (north)**: fine detail 0.95x, highlights (p99) +0.03, mean brightness +0.01, saturation +0.00, shadow darkness -0.00.
