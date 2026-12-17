# In-game resource check: fa-gold

Patch pixels that differ from bare ground. `lit` are the ore pixels at or above ground
brightness; `shadow` the darker ones (cast shadows, dark dust, crevices).

| ore | covered | shadow | lit mean RGB | lit luminance p5/50/95 | chroma |
|---|---|---|---|---|---|
| iron-ore | 44.9% | 22.6% | (111, 122, 123) | 0.25 / 0.44 / 0.82 | 8.8 |
| copper-ore | 39.4% | 16.6% | (196, 118, 79) | 0.27 / 0.50 / 0.85 | 44.8 |
| gold-ore | 37.5% | 19.3% | (170, 129, 39) | 0.27 / 0.46 / 0.89 | 52.3 |
