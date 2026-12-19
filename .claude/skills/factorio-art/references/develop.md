# Develop

Locate the affected code and reproduce the issue with the smallest relevant fixture.
Read only the matching reference sections. Keep the original inputs and baseline for comparison.

- Grep for the function and read its range once: `blender/factorio_rig.py` (1.5k lines),
  `blender/fakit/creature.py` (2.1k) and `tools/kit.py` were the files past runs re-read most.
- Write a probe or measurement longer than about 5 lines to a scratch file and rerun it there:
  inline heredocs and `python -c` break on quoting and get rewritten whole. Edit source with
  the Edit tool, which keeps CRLF.

| Change | Start here | Check |
|---|---|---|
| Spec or geometry | `blender/fakit/`, [SPEC](../../../../docs/SPEC.md) | Validate the affected example and inspect its blockout and material preview. |
| Rendering, packing or mod output | `blender/factorio_rig.py`, `tools/kit.py`, `tools/spritesheet.py`, `tools/kit_mod.py` | Build the affected kind. Use [Create](create.md#build-and-verify) for visual and in-game verification of changed output. |
| Blender add-on | `blender/addon/`, `blender/fakit/layout.py` (shared with the compiler) | Run `python blender/addon/smoke_test.py --kind all`; add `--subprocess` for the background render path. |
| Loading or scoring | `tools/gamedata.py`, `tools/score.py`, `tests/test_score.py` | Exercise the affected input paths. For compositing or visual changes inspect the resulting frame and overlays per [Audit](audit.md). |
| Calibration | `tools/calibrate.py`, [calibration report](../../../../docs/CALIBRATION.md) | Compare clean peers, false alarms and detection of edited sprites. |
| Sprite lint rules | `tools/lint.py`, `tests/test_lint.py` | Run `python tools/lint.py base` and `space-age` (about 2 min each, in the background) and the repo mods. Vanilla must stay at 0 errors and 0 warnings. |

Add or update regression tests for changed behavior. Run `python -m unittest discover -s tests`
for the offline suite (under a minute: foreground is fine). For docs-only work check links and
command examples; `tests/test_section.py` checks that the skill's `docs/` anchors exist.

## Changes affecting scores

- Bump `METRICS_VERSION` in `tools/score.py` when measurements or compositing change.
- With the local game run `python tools/calibrate.py --check` in the background. Use
  `--vehicles-only` for a focused iteration. Check for lost detections on individual edits
  as well as aggregate rates.
  For vehicle generalization run `python tools/validate_vehicles.py --directional --check`
  on other headings and available designs without refitting. Keep compass frames and transfer
  sprites held out. Rebuild only from off-compass slots with `tools/calibrate_directions.py`.
  Report coverage limits.
- When updating published references, add `--out docs/CALIBRATION.md --export docs/peers.json`
  to the full calibration command. Review the diff and rerun offline tests. See
  [Score and iterate](../../../../docs/WORKFLOW.md#score-and-iterate) for flags and limitations.

## Traps that each cost a run

Python and files:
- Read specs with `kit.load_spec` (or `kit._spec_loader`). Plain PyYAML reads the key `on:` as
  `True`, which drops every mounted part.
- `Image.fromarray(x, mode="F")` misreads float64 arrays (black or NaN images): cast to float32.
- Python salts `hash()` per process: seed from `zlib.crc32`, as `parts._rng` does.

Blender:
- `visible_shadow = False` also hides an object from Cycles' AO node. To drop only a ground
  shadow, turn it off for the shadow pass alone (`GroundShadowSwap` in `factorio_rig.py`).
- Faces of two objects in one plane (a cap laid flush on a cap) render black or mottled in
  Cycles, grey model too: set one a few mm in, as `cylinder_part`'s rims are.
- Lathed meshes (`pressure_vessel`, swept pipes) can have inward normals: a normal-based mask
  must flip on Backfacing.
- Iterating a set of BMesh faces follows memory addresses, so the same seed gives different
  results: walk faces in mesh order.
- A new object's `bound_box` is empty until the depsgraph is evaluated.
- The noise texture node's `W` socket exists only in 4D mode.
- Bullet: a BOX shape is centred on the object origin; the rigid-body step uses
  `scene.render.fps` and ignores `fps_base`; children of rigid bodies are not moved by the
  simulation (compose their matrices by hand).
- Build segments at their true length. A unit segment scaled to length stretches its noise
  into bands.
- `creature_mesh.py shell` keeps only the largest connected piece: a test mesh must grow its
  parts out of the body, not add separate pieces.
- The first Cycles render in a session can spend minutes compiling GPU kernels: time renders
  after it.

Factorio Lua (the API reference ships with the game: `doc-html/runtime-api.json` and the
prototype docs beside it; check names there):
- Factorio runs Lua 5.2: no `//`.
- An empty optional table such as `target_effects = {}` fails to load ("Key type not found"):
  leave the key out.
- In a scenario's `control.lua`, `require` works only at load time, not inside `on_init`.
- A scenario cannot write another mod's `settings.global`: give the mod a remote interface for
  test overrides. Remote calls pass positions as `{x, y}` arrays: normalise them.
- `LuaEntity.active` is read-only in 2.x: freeze an entity with `disabled_by_script = true`.
- `create_entity` raises no build event unless `raise_built = true`; scripts that track entities
  through those events miss the rest.
- Nauvis cloud shadows move: screenshots need `hide_clouds = true`.
- A scenario's Lua can be checked with no display: see the headless run in
  [RESOURCES](../../../../docs/RESOURCES.md).
