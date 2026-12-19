# factorio-art-style

Turn a concept image and a sentence on what an entity does into a working Factorio mod whose
sprites match the vanilla 2.1 art style. The flow: concept → reference card → **spec** (a YAML
list of parts and where they sit) → quick look → Blender render, sprite sheets and mod → check in
game beside its vanilla **peer** (the vanilla entity it is compared with). The camera, sun and
layers were measured from vanilla's own sprites. An LLM agent starts at [AGENTS.md](AGENTS.md).

![The vanilla oil refinery on the left and the kit-made chemical works on the right, in Factorio](examples/chemical-works/ingame/vs-oil-refinery.gif)

## What it can make

| Kind | Example, in game beside its vanilla peer | Start with |
|---|---|---|
| Buildings: crafting machines, drills, tanks, labs, beacons, solar panels, accumulators, containers | [Chemical works](examples/chemical-works/chemical_works.yaml) <img src="examples/chemical-works/ingame/day.png" height="80" alt="Chemical works beside the oil refinery and chemical plant"> | `kit.py new NAME.yaml --copy TYPE/NAME` |
| Turrets: a 64-direction head on a still pedestal | [Autocannon turret](examples/autocannon-turret/autocannon_turret.yaml) <img src="examples/autocannon-turret/ingame/day.png" height="80" alt="Autocannon turret beside the gun turret"> | `kit.py new NAME.yaml --copy ammo-turret/gun-turret` |
| Vehicles in 64 directions | [Ore hauler](examples/ore-hauler/ore_hauler.yaml) <img src="examples/ore-hauler/ingame/day.png" height="80" alt="Ore hauler beside the car"> | `kit.py new NAME.yaml --copy car/car` |
| Creatures with nests and tiers | [Arc mite](examples/arc-mite/arc_mite.yaml) <img src="examples/arc-mite/ingame/nest.png" height="80" alt="Arc mite nest, copper with blue arcs, beside a vanilla spawner"> | `creature_kit.py new NAME.yaml --ref FOLDER` |
| Resources: ore, plate, molten metal | [Gold](examples/gold/gold.yaml) <img src="examples/gold/ingame/day.png" height="80" alt="Gold ore patch, belt, items and tank beside iron and copper"> | a copy of its spec, then `resource_kit.py all` |

How each scores against vanilla: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## How a request flows

Each step is one `tools/kit.py` command. Between steps the spec is edited
([SPEC.md](docs/SPEC.md); `kit.py parts` lists every part).

1. `ref concept.png --out examples/NAME`: a cut-out and reference card (colours, a suggested
   `palette:` in hex where no library paint is close, detail crops) and the `reference:` line.
2. `new examples/NAME/NAME.yaml --copy TYPE/NAME`: a starter spec around the vanilla entity.
3. `look SPEC --blockout`, then `look SPEC`: a quick still picture, compared with the concept.
4. `all SPEC --mod mods/NAME`: render, pack the sprite sheets and write the mod.
5. `verify SPEC --mod mods/NAME`: lint, score and in-game shots beside the peer, in one report.

An LLM agent drives these steps through [AGENTS.md](AGENTS.md) and the
[factorio-art skill](.claude/skills/factorio-art/SKILL.md); a person can run the same commands.
This concept, for example, became the 2×2 [Solar Wind Power](examples/solar-wind/README.md):

<img src="examples/solar-wind/reference.png" height="200" alt="Concept: a twisted vertical-axis wind rotor on a steel lattice base"> <img src="examples/solar-wind/ingame/anim.gif" height="200" alt="Solar Wind Power in Factorio, rotor turning, beside four solar panels">

## Requirements

- Python 3.10 or later with [requirements.txt](requirements.txt).
- Blender 5.2, found through `--blender`, `$env:BLENDER_EXE`, PATH or the usual install folders.
- Factorio 2.1 (`$env:FACTORIO_EXE` or Steam) for `new`, `verify` and `lint.py`. It runs on a
  throwaway profile: your saves, settings and mods are untouched.

Optional:

- Concept cut-out: [requirements-concept.txt](requirements-concept.txt) and the isnet-general-use
  model in `.cache/models/` (the URL is in [tools/concept.py](tools/concept.py)).
- `type: mesh` parts from a picture: ComfyUI with Hunyuan3D-2 and
  [requirements-mesh.txt](requirements-mesh.txt), for [tools/mesh_from_image.py](tools/mesh_from_image.py).
- Paint-over and critique by a Gemini image model: `$env:GEMINI_API_KEY`
  ([paint-over](docs/WORKFLOW.md#automated-paint-over-with-gemini)).
- Local design loop: LM Studio serving a vision-capable Gemma 4 model, for
  [tools/gemma_building.py](tools/gemma_building.py) ([below](#design-one-with-a-local-gemma-model)).

## Quick start

```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
.venv\Scripts\python tools/kit.py new examples/my-drill/my_drill.yaml --copy mining-drill/electric-mining-drill
```

```powershell
.venv\Scripts\python tools/kit.py look examples/my-drill/my_drill.yaml --blockout
```

```powershell
.venv\Scripts\python tools/kit.py all examples/my-drill/my_drill.yaml --mod mods/fa-my-drill
```

```powershell
.venv\Scripts\python tools/kit.py verify examples/my-drill/my_drill.yaml --mod mods/fa-my-drill
```

`verify` writes `examples/my-drill/verify/verify.md`: what to fix first, then each check.

Prefer modelling by hand? The [Blender add-on](docs/WORKFLOW.md#your-own-model-the-blender-add-on)
gives your scene the same rig, materials and layers; its output packs and mods like a spec.

## Design one with a local Gemma model

Start LM Studio's local server with a vision-capable Gemma 4 model (default `127.0.0.1:1234` and
`google/gemma-4-12b`; change them with `--port` and `--model`, and set `LM_API_TOKEN` if the server
needs one). Load it with at least 8192 tokens of context for longer briefs and revisions.

```powershell
.venv\Scripts\python tools/gemma_building.py fa-ore-dryer "3x3 copper ore dryer with twin exhausts"
```

Use a fresh slug each run. By default it builds, packs, lints, captures the game and scores. Gemma
sees the previews, day and night shots, an animation sample and the audit images, and can ask for a
revised design, up to `--attempts 3`. Each attempt lands in `examples/<slug>/attempt-N/`; only its
YAML is committed. `--until spec`, `blockout`, `look` or `mod` stops earlier. It designs
single-facing machines with assembling-machine-2 gameplay: custom recipes and fluid connections need
manual edits.

## Check any mod's sprites

Score one transparent 64 px/tile frame against the [bundled vanilla measurements](docs/peers.json),
without Blender or the game. A metric is **in band** when it lies within vanilla's measured range
([reading the scorecard](docs/WORKFLOW.md#score-and-iterate)).

```powershell
.venv\Scripts\python tools/score.py --image examples/chemical-works/score/fa-chemical-works-scored.png --tiles 5x5
```

`tools/lint.py MOD` checks how any mod defines its sprites (files, sheet sizes, frame grids,
flags, icons, loop seams) and gives a fix for each issue ([LINT.md](docs/LINT.md)).

## Documentation

| Group | Doc | What it holds |
|---|---|---|
| Make | [WORKFLOW.md](docs/WORKFLOW.md) | The pipeline step by step, the Blender add-on, troubleshooting |
| Make | [SPEC.md](docs/SPEC.md) | The spec format: placement, palette, every part, motions |
| Make | [REFERENCE.md](docs/REFERENCE.md) | Reading a concept image; the Reedworks I–XI case study |
| Make | [CREATURES.md](docs/CREATURES.md), [RESOURCES.md](docs/RESOURCES.md) | Creatures and nests; ore, plate and molten metal |
| Check | [LINT.md](docs/LINT.md) | Lint any mod's sprite definitions |
| Check | [BENCHMARKS.md](docs/BENCHMARKS.md) | Benchmark scores and their history |
| Check | [CALIBRATION.md](docs/CALIBRATION.md) | How the audit scores held-out vanilla sprites and edits |
| Learn | [STYLE_GUIDE.md](docs/STYLE_GUIDE.md) | The art bible, each number with how it was measured |
| Learn | [FFF_NOTES.md](docs/FFF_NOTES.md) | What Wube's Friday Facts say about the art |
| Learn | [DIFFUSION.md](docs/DIFFUSION.md) | Image-model experiments: style LoRA, paint-over, concepts |

Every tool prints its usage with `-h`.

## What was measured from vanilla

- **Camera:** orthographic, 45° tilt, 64 px per tile (`scale = 0.5`), footprint's south edge on
  the bottom of the tile square.
- **Sun:** from the west, about 50° up; shadows fall east; strong ambient light and occlusion.
- **Layers:** body (still base plus animated parts), black shadow (`draw_as_shadow`), RGB-on-black
  glow (`draw_as_glow`), greyscale tint mask (`apply_runtime_tint`).
- **Colour:** dark (mean value 0.26–0.38), warm (R > G > B), chroma C* about 5–14, near-black
  crevices, thin bright glints on sunlit edges.

How each was measured, with the Friday Facts sources: [STYLE_GUIDE.md](docs/STYLE_GUIDE.md).

## License

GPL-3.0-or-later: see [LICENSE](LICENSE). It covers this repository's code, docs and art.
Factorio and its graphics, which appear in the in-game screenshots, belong to Wube Software.
