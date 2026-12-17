# Reedworks III

![Three generations in order, working in Factorio](ingame/v1-v2-v3.gif)

Each 5×5 machine accepts 100 water at the left port and produces 100 purified water at the right every two seconds at full power. The recipe uses 300 kW. The solar panels and pipe windows are decorative. All three versions share a fluid and can coexist. The example supplies no downstream consumer.

## Art review

My assessment is **8.5/10**. The strongest improvement over II is the shape of the space under the planted terrace. The lip, dark filter screen and bright moving water now read separately at play size. The two small roof panels, ribbed vessel, grated platform and hanging vines recover specific features of the concept. The original had a broader, heavier concrete silhouette, deeper vegetation and a less uniform distribution of rust. The 5×5 version compresses the gallery and leaves less room for growth.

The [spec](reedworks.yaml) records seven source regions and their design decisions. A person or model chooses those regions and interprets the missing geometry. The reference tool samples a material patch. The Blender builders supply the geometry and animation. The concept's five apparent pipe runs become two grid connections. The slab group turns 19° and the steel group 8° under the fixed kit camera. This is a single-facing machine.

![Refinery, chemical plant, working III and idle III at 32 pixels per tile](ingame/peers.png)

The refinery uses a stronger hot focal point and more varied metal wear. The chemical plant groups its machinery around a bold yellow housing. III is easiest to identify by the two pools and the fall. Its narrower colour accents and finer roof details compete at reduced scale. The plume can disappear into the light roof. At night the small green status light is the clearest production cue.

| Same daylight capture at 64 px/tile | Mean brightness | Fine detail |
|---|---:|---:|
| Oil refinery | 0.35 | 0.101 |
| Chemical plant | 0.33 | 0.088 |
| Reedworks I | 0.32 | 0.106 |
| Reedworks II | 0.29 | 0.114 |
| Reedworks III | 0.35 | 0.129 |

Reducing local contrast in the packer took III from 0.158 to 0.129 in fine detail. The final still passes [7 rules and 17 metric bands](score/scorecard.md) across 26 peers. Straight lines fell from 38.5% in II to 20.1% in III. The scorer omits working effects. The [day](ingame/day.png), [night](ingame/night.png) and [animated](ingame/anim.gif) captures show them.

## Reuse and verification

Follow the [assembly and comparison workflow](../../docs/REFERENCE.md#turning-a-structure-within-the-grid). Keep the [process definition](../../mods/fa-reedworks-v3/data-updates.lua) with the generated mod. For other buildings, replace the water recipe, port definitions and source regions.

The [in-game setup](check.lua) checks the recipe, water intake and rejection of crude oil. The second III is starved. Both copies show surface movement and ivy sway. Only the supplied one shows falling water, spray, mist and a lit indicator. The [eight motion checks](ingame/motion.txt) sample exposed regions across 24 frames. The original sample rectangles crossed roof ivy and a diagonal waterline. Inspect the red change map before attributing movement to a particular effect.

![Working and idle motion with cyan test regions](ingame/motion.png)
