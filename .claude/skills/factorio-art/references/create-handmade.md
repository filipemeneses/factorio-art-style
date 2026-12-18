# Create: hand-made Blender model

Don't rebuild a hand-made model as a spec. Have the user install the Blender add-on
(`python blender/addon/build.py`, then install `blender/addon/dist/factorio_art-*.zip`) and follow
[Your own model](../../../../docs/WORKFLOW.md#your-own-model-the-blender-add-on).

- The add-on's Model panel lists problems with fixes: loose objects, parts not under `FA_Pivot`,
  a turret without `Base`, lights in the model, node-driven emission and footprint overflow.
  Resolve them before rendering.
- Its output folder holds `NAME.json` (`handmade: true`). Use that file as `SPEC` for
  `tools/kit.py` and `tools/score.py`. `kit.py build` doesn't apply; `look`, `render` and `all`
  re-render the `build/NAME.blend` the add-on saved, so a change to the model needs a new
  render from the add-on first.
- The [spec checks](create.md#spec-checks) still describe what the model needs. Fixes go into
  the `.blend`, then render again from the add-on.
- [Build and verify](create.md#build-and-verify) steps 4 and 5 (in-game check and Audit) apply unchanged.
