# In-game check: fa-reedworks-destroyed

Factorio 2.1.25, day shot at zoom 2 (64 px per tile, 1:1 with HR sprites). Building and shadow pixels are found by comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is how much it darkens the ground (lower = darker); reach is how far it extends east of the footprint, in tiles.

| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |
|---|---|---|---|---|---|---|---|---|
| oil-refinery | compare | north | destroyed: oil-refinery-remnants | 0.29 / 0.61 / 0.72 | 15.3 | 0.094 | 0.70 | +3.36 |
| fa-reedworks-v5 | subject | north | destroyed: oil-refinery-remnants | 0.31 / 0.63 / 0.71 | 16.5 | 0.094 | 0.73 | +3.39 |
| fa-reedworks-destroyed | subject | north | destroyed: fa-reedworks-destroyed-remnants | 0.32 / 0.60 / 0.80 | 11.7 | 0.093 | 0.60 | +1.52 |

Compared with oil-refinery:

* **fa-reedworks-v5 (north)**: fine detail 1.00x, highlights (p99) -0.01, mean brightness +0.02, chroma +1.2, shadow darkness +0.03.
* **fa-reedworks-destroyed (north)**: fine detail 1.00x, highlights (p99) +0.08, mean brightness +0.02, chroma -3.6, shadow darkness -0.10.

## Problems

* fa-reedworks-v5 (north): left oil-refinery-remnants, not a corpse of its own
