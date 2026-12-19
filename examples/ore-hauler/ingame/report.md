# In-game check: fa-ore-hauler

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| car | compare | north | working | 0.30 / 0.78 / 0.97 | 5.0 | 0.202 | 0.50 | +0.41 |
| fa-ore-hauler | subject | north | working | 0.30 / 0.80 / 0.98 | 6.4 | 0.164 | 0.48 | +0.52 |

Compared with car:

* **fa-ore-hauler (north)**: fine detail 0.81x, highlights (p99) +0.01, mean brightness +0.00, chroma +1.5, shadow darkness -0.02.
