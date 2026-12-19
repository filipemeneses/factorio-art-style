# In-game check: fa-autocannon-turret

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| gun-turret | compare | north | no_ammo | 0.34 / 0.88 / 1.00 | 12.5 | 0.166 | 0.50 | +0.86 |
| fa-autocannon-turret | subject | north | no_ammo | 0.30 / 0.85 / 0.97 | 8.4 | 0.160 | 0.50 | +0.67 |

Compared with gun-turret:

* **fa-autocannon-turret (north)**: fine detail 0.96x, highlights (p99) -0.03, mean brightness -0.04, chroma -4.1, shadow darkness +0.00.
