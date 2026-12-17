# Diffusion experiments: style LoRA, paint-over and blockout concepts

Notes from testing whether an image model can help make vanilla-style buildings (2026-12-17, on an
RTX 3060 12 GB). Short version:

* **Text-to-image does not make usable entities.** A prompt can carry features and materials, but
  not layout, footprint, ports, four facings, animation or separate layers. Keep the 3D kit as the
  backbone and use diffusion for looks and ideas.
* **Our own vanilla-style LoRA works.** FLUX.2 klein 4B base, trained on vanilla sprites, gives
  dense, grimy, three-quarter Factorio-looking concepts. The only public Factorio LoRA we found
  did not.
* **Blockout-guided concepts are the most useful result.** A `kit.py look --blockout` clay render
  painted over by the LoRA at strength 0.6 to 0.75 keeps the camera, footprint and port mouths,
  and invents vanilla-like detail inside that massing.
* **A local paint-over of finished renders helps only a little.** At strengths that keep the
  design it adds grime and shading. The remaining gap to vanilla (density, darker and warmer
  values, cavity shadow, large flat areas) is in the model, not the surface.

All comparisons below use one seed and a few prompts, so treat them as indicative.

## The existing Factorio LoRA

`rullaf/Qwen-Image-2512-lora-factorio-entity` on Hugging Face (ai-toolkit, rank 32, step 3000,
trigger word `factorio`, no model card) was the only Factorio entity LoRA found. Tested on
Qwen-Image-2512 fp8 with 8 entity prompts, both with the 4-step Lightning LoRA and at 20 steps,
CFG 4, at strengths 0.6 and 1.0 over 2 seeds.

It gives a plain background and a heavy industrial look, but every entity collapses into the same
domed, pipe-covered blob in grimy photoreal steampunk. At 0.6 the subject stays recognisable; at
1.0 it is dark and muddy. Lightning was not the cause. Not useful for vanilla-style concepts.

## Training a vanilla-style LoRA

### Dataset

```powershell
.venv\Scripts\python tools/make_lora_dataset.py --out .cache/lora_dataset/vanilla --octants 0,2,4,6 --sheet
```

[`tools/make_lora_dataset.py`](../tools/make_lora_dataset.py) uses `gamedata.entity_sprites`
(frame 0 at 64 px per tile). Each entity is centred on its main body, scaled to fill 84% of a
512 px square on flat light grey (232), with its shadow at 55% under it. It writes `NAME.png`,
`NAME.txt` (the caption), `metadata.jsonl`, `skipped.txt` and a contact sheet.

* **Intact:** turrets and vehicles also at facings 2, 4 and 6 (`NAME_d2` ...).
* **Frozen:** Space Age entities with a `frozen_patch` get the ice overlay drawn over the body
  (`NAME_frozen`).
* **Broken:** every entity with an intact image and a `corpse` gets one image per remnant variation
  (`NAME_brokenN`).
* **Captions:** `fctvanilla, [frozen |broken ]<name>, <type>, [covered in ice and frost, |destroyed
  wreck, scattered debris, ]game sprite, top-down three-quarter view, isolated on a plain light
  gray background`.

The current game data gives 192 images: 94 intact (52 entities), 18 frozen and 80 broken. 37
entities are skipped because `gamedata` cannot assemble them (inserters, combinators, logistic
chests, valves, fusion parts, signals and similar). Native sprites are only about 64 px per tile,
so 512 px is the right training size; larger only upscales.

**The images are Wube's artwork. Use the dataset for private training only, and do not
redistribute it or weights trained on it.** It stays in the ignored `.cache/` folder.

### Training

[ostris ai-toolkit](https://github.com/ostris/ai-toolkit) with FLUX.2 klein 4B base (Apache 2.0).
Split the dataset by state into three folders so each can have its own repeats. The settings that
fit a 12 GB card, abridged (they go under `config.process[0]` of a `diffusion_trainer` job, as in
ai-toolkit's example configs; `trigger_word` is null because every caption starts with
`fctvanilla`):

```yaml
model: {arch: flux2_klein_4b, quantize: true, qtype: qfloat8, quantize_te: true, qtype_te: qfloat8, low_vram: true}
network: {type: lora, linear: 32, linear_alpha: 32, conv: 16, conv_alpha: 16}
train: {steps: 2000, lr: 0.0001, optimizer: adamw8bit, batch_size: 1, gradient_checkpointing: true,
        noise_scheduler: flowmatch, timestep_type: weighted, dtype: bf16}
datasets:                       # all at resolution [512], caption_dropout_rate 0.05
  - {folder_path: .../intact, num_repeats: 2}
  - {folder_path: .../frozen, num_repeats: 4}
  - {folder_path: .../broken, num_repeats: 1}
save: {save_every: 250}
sample: {sample_every: 250, width: 512, height: 512, sample_steps: 20, guidance_scale: 4}
```

About 3.0 to 3.3 s per step at about 11 GB of VRAM. With samples every 250 steps, the run took
about 1 h 45 min. Close other GPU programs first.

Held-out sample prompts (a water treatment plant intact, frozen and broken, and a plasma turret)
across checkpoints:

| Step | Result |
|---|---|
| 250 | Cleanest style match: compact three-quarter objects, soft shadow, clear frozen and broken variants. Simple detail. |
| 500 | Objects bloat into wide domes. |
| 750 | Good framing; the turret turns into a top-down tube. |
| 1000 | Collapses into flat top-down texture tiles. Transient: later steps recover. |
| 1250 | Recovers, some views still flat. |
| 1500 to 1750 | Three-quarter view, good shadows, dense detail. |
| 2000 | Most detailed and most game-like. Wider, squarer footprints. |

Step 2000 is the best all-round checkpoint, with 250 as the cleaner alternative.

### Running it in ComfyUI

FLUX.2 klein graph: `UNETLoader` (`flux-2-klein-base-4b`), `CLIPLoader` (`qwen_3_4b`, type
`flux2`), `VAELoader` (`flux2-vae`), `LoraLoaderModelOnly`, `CLIPTextEncode` for the prompt and an
empty negative, `CFGGuider` (CFG 4), `KSamplerSelect` (euler), `Flux2Scheduler`, `RandomNoise`,
`EmptyFlux2LatentImage` and `SamplerCustomAdvanced`. A 512 px image at 20 steps takes about 20 s.

For image-to-image, replace the empty latent with `LoadImage` and `VAEEncode`, and pass the
scheduler's sigmas through `SplitSigmasDenoise`, using its `low_sigmas` output. Its `denoise` is the
strength.

* ComfyUI lists LoRAs in subfolders with a backslash on Windows (`factorio\name.safetensors`).
* With `--use-sage-attention` or `--enable-triton-backend`, Qwen-Image renders came out all black.
  Leave those flags off for these tests.
* ComfyUI caches identical prompts and returns no new output for them. Change the seed or prefix.

### What text-to-image can and cannot do

The LoRA follows a prompt's materials and parts. "Eco-brutalist water treatment plant" gave low
concrete blocks with settling basins and reeds that read as Factorio sprites. A prompt listing
every feature of Reedworks III (terraces, roof garden, waterfall, pressure vessel on a gantry,
solar panels, mist vent, two pipe mouths) produced those parts in a different arrangement. It
never reproduces a given layout, so it is for ideas only.

## Local paint-over of finished renders

The Gemini paint-over in [`tools/paintover.py`](../tools/paintover.py) needs a paid key. As a
local alternative, `paint_image()` was called with a caller that runs the image-to-image graph
above. Everything else was unchanged: the crop, the context frame, the alpha rule and the IoU
check. The test used the Reedworks III base layer, at strengths 0.25, 0.4 and 0.55, without a
LoRA and with the step 250 and step 2000 checkpoints. Each painting takes 15 to 20 s.
`paintover.py` has no local backend yet.

* **Strength:** up to 0.4, the silhouette IoU stays around 0.95. At 0.55 the model redesigns the
  building (new pool shape, a grille instead of the shed).
* **`--mode blend`** drifts the design. The red valve wheels turn brown, the hazard stripes and
  the brass porthole disappear, the pipe mouths whiten, and pale fringes appear on some edges.
* **Best variant:** detail mode with a wider radius: `paint_image(..., mode="detail",
  detail_radius=6, detail_clip=0.25, strength=1)`. The CLI has no radius flag; its default is 2. It
  keeps every colour and part and adds grime, shading and edge definition.
* **The LoRA** barely differs from base klein at these strengths. Its training mostly affects
  composition, not surface.

Beside the vanilla oil refinery at native size, the painted render is still flatter, paler and
cooler. To close that gap, change the model: more parts, and darker, warmer materials.

## Blockout-guided concepts

Render the spec's grey clay stage, then let the LoRA paint a concept over it:

1. `python tools/kit.py look SPEC --blockout`. Run it on a copy of the spec in another folder,
   so it does not overwrite the example's `build/`.
2. Composite the main layers (base, plus the first frame of the animated ones) from
   `build/look/r/`. Pad them to 84% fill on light grey (232), the training framing, and scale to
   768 px.
3. Run image-to-image with the step 2000 LoRA and a prompt that names the building and its
   materials. Use 28 steps and CFG 4. Each image takes about 45 s.

Rough silhouette agreement with the blockout (the paintings add cast shadows, which lowers it):

| Blockout | Model | 0.6 | 0.75 | 0.9 |
|---|---|---|---|---|
| Reedworks III clay | base | 0.74 | 0.70 | 0.56 |
| | LoRA 2000 | 0.77 | 0.63 | 0.53 |
| | LoRA 250 | 0.78 | 0.55 | 0.54 |
| 10-part massing | base | 0.93 | 0.79 | 0.72 |
| | LoRA 2000 | 0.95 | 0.71 | 0.59 |
| | LoRA 250 | 0.96 | 0.72 | 0.40 |

* **Strength 0.6** keeps the camera, footprint and both pipe mouths. It rearranges detail inside
  the massing.
* **Strength 0.75** gives design variations that usually still keep the ports and camera. The
  Reedworks III clay with the step 2000 LoRA at 0.75 was the best concept of the whole test. It
  has stepped organic concrete basins, a waterfall, a riveted vessel on a gantry, ferns and red
  valves, with the pipe mouths where the spec puts them. It reads denser than our render.
* **Strength 0.9** ignores the blockout.
* **The LoRA matters here, unlike in the paint-over.** Base klein stays clean, grey and
  architectural. Step 2000 adds the dark, dense, rusty finish.
* **A flat blockout is read as a floor plan.** One made of deep roof planes with a slab grid and
  few visible walls was rebuilt into a different, symmetric design at 0.75. Give blockouts
  readable walls and height steps.

The concepts are not sprites: they have no facings, animation or layers. The intended loop is
blockout → concept → refine the spec from the concept → render with the kit. The last two steps
have not been tested yet.

## Spec pitfall found on the way

PyYAML reads `-.7` as the string `"-.7"`, not a number (`.7` and `-0.7` are fine). In a spec this
shows up as `TypeError: unsupported operand type(s) for +: 'float' and 'str'`. Write `-0.7`.

## Open directions

* Close the loop: read a concept, change the spec to match, and compare the kit render with the
  concept and with vanilla.
* Add a local backend to `paintover.py` that uses the detail-mode settings above.
* Blockouts with flat colours per material (concrete, metal, water, plants), so the concept keeps
  materials where the spec has them.
* LoRA v2: detailed per-image captions describing parts and layout, and checkpoints picked with a
  fixed prompt and seed set.
