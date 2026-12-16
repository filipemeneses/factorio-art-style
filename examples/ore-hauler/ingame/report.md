# In-game check: fa-ore-hauler

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Saturation | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| car | compare | north | working | 0.30 / 0.78 / 0.97 | 0.23 | 0.202 | 0.50 | +0.41 |
| fa-ore-hauler | subject | north | working | 0.30 / 0.84 / 0.97 | 0.28 | 0.259 | 0.49 | +0.45 |

Compared with car:

* **fa-ore-hauler (north)**: fine detail 1.29x, highlights (p99) +0.00, mean brightness +0.00, saturation +0.05, shadow darkness -0.01.
