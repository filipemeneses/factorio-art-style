# Develop

Locate the affected code and reproduce the issue with the smallest relevant fixture.
Read only the matching reference sections. Keep the original inputs and baseline for comparison.

| Change | Start here | Check |
|---|---|---|
| Spec or geometry | `blender/fakit/`, [SPEC](../../../../docs/SPEC.md) | Validate the affected example and inspect its blockout and material preview. |
| Rendering, packing or mod output | `blender/factorio_rig.py`, `tools/kit.py`, `tools/spritesheet.py`, `tools/kit_mod.py` | Build the affected kind. Use [Create](create.md#build-and-verify) for visual and in-game verification of changed output. |
| Blender add-on | `blender/addon/`, `blender/fakit/layout.py` (shared with the compiler) | Run `python blender/addon/smoke_test.py --kind all`; add `--subprocess` for the background render path. |
| Loading or scoring | `tools/gamedata.py`, `tools/score.py`, `tests/test_score.py` | Exercise the affected input paths. For compositing or visual changes inspect the resulting frame and overlays per [Audit](audit.md). |
| Calibration | `tools/calibrate.py`, [calibration report](../../../../docs/CALIBRATION.md) | Compare clean peers, false alarms and detection of edited sprites. |
| Sprite lint rules | `tools/lint.py`, `tests/test_lint.py` | Run `python tools/lint.py base` and `space-age` (about 2 min each) and the repo mods. Vanilla must stay at 0 errors and 0 warnings. |

Add or update regression tests for changed behavior. Run `python -m unittest discover -s tests`
for the offline suite. For docs-only work check links and command examples.

## Changes affecting scores

- Bump `METRICS_VERSION` in `tools/score.py` when measurements or compositing change.
- With the local game run `python tools/calibrate.py --check`. Use `--vehicles-only` for
  a focused iteration. Check for lost detections on individual edits as well as aggregate rates.
  For vehicle generalization run `python tools/validate_vehicles.py --directional --check`
  on other headings and available designs without refitting. Keep compass frames and transfer
  sprites held out. Rebuild only from off-compass slots with `tools/calibrate_directions.py`.
  Report coverage limits.
- When updating published references, add `--out docs/CALIBRATION.md --export docs/peers.json`
  to the full calibration command. Review the diff and rerun offline tests. See
  [Score and iterate](../../../../docs/WORKFLOW.md#score-and-iterate) for flags and limitations.
