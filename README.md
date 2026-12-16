# factorio-art-style

A toolkit for making **animated buildings and props in Factorio's own art style**. It reproduces
Wube's pipeline (Blender render layers → paint-over → `spritesheeter.py` → Lua). The camera,
lighting and layer formats were **measured from the vanilla 2.1 sprites**, not guessed.

![demo preview](examples/demo-machine/preview/fa-demo-machine-preview.gif)

## What's here

| Path | What it does |
|---|---|
| [docs/STYLE_GUIDE.md](docs/STYLE_GUIDE.md) | The art bible: projection, lighting, layers, palette, materials, animation and limits, each with how it was measured and the FFF sources. |
| [docs/WORKFLOW.md](docs/WORKFLOW.md) | Step-by-step pipeline, config reference and troubleshooting. |
| [blender/factorio_rig.py](blender/factorio_rig.py) | Blender rig and renderer (CLI + add-on panel). Builds the camera, sun, ground, tile guides and weathered material library, then renders `main`, `anim`, `shadow`, `glow`, `mask` and `integration` layers in 1, 4 or N directions. |
| [tools/spritesheet.py](tools/spritesheet.py) | Packer: sheets plus vanilla-format `.lua` metadata, `-graphics.lua`, icon, style check against vanilla, GIF and HTML preview. |
| [tools/ingame_shot.py](tools/ingame_shot.py) | In-game check: runs Factorio with a throwaway profile, places your entity beside a vanilla building, and saves day, night and animation screenshots plus a report comparing detail, highlights and shadow with vanilla. |
| [examples/demo-machine/](examples/demo-machine/) | Procedural 3×3 machine with a fan, flywheel, piston, lamps and tint panel. Exercises the whole pipeline. |
| [mods/fa-demo-machine/](mods/fa-demo-machine/) | Working example mod using the packed sprites. It loads in Factorio 2.1. |

## The measured essentials

* **Camera:** orthographic, **45°** tilt, square pixels, **64 px/tile** (`scale = 0.5`).
  A ground circle shows as a 1 : 0.71 ellipse.
* **Placement:** model on a real N×N m footprint. Its **south edge sits on the bottom of the tile
  square**, and height overhangs upward. The camera is aimed at `0.2071·N` north of centre.
* **Sun:** from the **west**, about **50°** up. Shadows fall east, strong ambient, heavy AO.
* **Layers:**
  * the body, split into static base + animated parts;
  * a **pure-black shadow** (`draw_as_shadow`; the engine applies opacity);
  * **RGB-on-black glow** (`draw_as_glow`, additive, usually in `working_visualisations`);
  * a **greyscale mask** (`apply_runtime_tint`, tint alpha 0.5).
* **Colour:** dark (mean value 0.26–0.38), warm (R > G > B), saturation 0.24–0.5, near-black crevices.
* **Edges:** thin, bright glints on convex edges facing the sun. Vanilla's brightest 1 % of pixels
  reach 0.89–0.93; the material library's edge highlights match that.

## Quick start

```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
blender -b --factory-startup --python examples/demo-machine/build_demo_machine.py
```

```powershell
blender examples/demo-machine/demo_machine.blend -b --python blender/factorio_rig.py -- render --config examples/demo-machine/demo_machine.json --out examples/demo-machine/renders
```

```powershell
.venv\Scripts\python tools/spritesheet.py examples/demo-machine/renders --out mods/fa-demo-machine/graphics/entity/fa-demo-machine --mod-path "__fa-demo-machine__/graphics/entity/fa-demo-machine"
```

To see it in the real game, next to a vanilla assembling machine (a game window opens for about
45 s; your own settings, saves and mods are untouched):

```powershell
.venv\Scripts\python tools/ingame_shot.py mods/fa-demo-machine --out examples/demo-machine/ingame
```

![in-game check](examples/demo-machine/ingame/day.png)

To play with it, copy `mods/fa-demo-machine` into your Factorio `mods` folder as `fa-demo-machine_0.1.0`.

For your own entity: run `setup` and `materials` on your .blend, model on the footprint guide,
sort the parts into `Static` / `Moving` collections, copy `demo_machine.json`, then render and
pack. See [docs/WORKFLOW.md](docs/WORKFLOW.md).

Tested with Blender 5.2.2 (Cycles, OptiX) and Factorio 2.1.25. The 32-frame demo renders in about
40 s on an RTX 3060.
