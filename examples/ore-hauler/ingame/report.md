# In-game check: fa-ore-hauler

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| car | compare | north | working | 0.30 / 0.78 / 0.97 | 5.0 | 0.202 | 0.50 | +0.41 |
| fa-ore-hauler | subject | north | working | 0.31 / 0.83 / 0.96 | 5.8 | 0.174 | 0.50 | +0.50 |

Compared with car:

* **fa-ore-hauler (north)**: fine detail 0.86x, highlights (p99) -0.02, mean brightness +0.01, chroma +0.7, shadow darkness -0.00.
