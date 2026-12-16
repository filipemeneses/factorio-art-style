# In-game check: fa-ore-hauler

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Saturation | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| car | compare | north | working | 0.30 / 0.78 / 0.97 | 0.24 | 0.201 | 0.50 | +0.41 |
| fa-ore-hauler | subject | north | working | 0.30 / 0.82 / 0.95 | 0.26 | 0.180 | 0.50 | +0.50 |

Compared with car:

* **fa-ore-hauler (north)**: fine detail 0.89x, highlights (p99) -0.03, mean brightness +0.00, saturation +0.02, shadow darkness -0.01.
