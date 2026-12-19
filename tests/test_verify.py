import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ingame_shot  # noqa: E402
import kit_mod  # noqa: E402
import kit_verify as kv  # noqa: E402


def quiet(fn, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kw)


def row(name, role, status="working", direction="north", **m):
    return {"name": name, "role": role, "status": status, "direction": direction, "placed": True, **m}


PEER = row("oil-refinery", "compare", v_mean=0.34, v_p95=0.85, v_p99=1.0, chroma=13.9, detail=0.1, shadow=0.5,
           reach=2.4)
CARD = {"rules": {"light": {"ok": True}, "size": {"ok": True}}, "rules_failed": [], "in_band": 16, "of": 17,
        "off": ["value_p99"], "metrics": {"value_p99": 0.75}, "bands": {"highlights (p99)": [0.78, 1.0, False]},
        "palette_ok": True}


class PeerTests(unittest.TestCase):
    def test_peer_is_the_copied_prototype(self):
        self.assertEqual(kv.default_peer({"prototype": {"copy": "assembling-machine/oil-refinery"}}), "oil-refinery")
        self.assertEqual(kv.default_peer({}), "assembling-machine-2")
        self.assertEqual(kv.default_peer({"kind": "turret"}), "gun-turret")
        self.assertEqual(kv.default_peer({"kind": "vehicle"}), "car")


class FixTests(unittest.TestCase):
    def test_rows_from_the_skill_table(self):
        rows = kv.fix_rows()
        self.assertGreater(len(rows), 15)
        self.assertNotIn("Off", [off for off, _ in rows])

    def test_matching_by_metric_and_direction(self):
        rows = kv.fix_rows()
        self.assertIn("bare_steel", kv.fixes_for("value_p99", "low", rows)[0])
        self.assertEqual(len(kv.fixes_for("chroma", "high", rows)), 2)          # chroma high, warmth or chroma high
        self.assertEqual(len(kv.fixes_for("detail", "high", rows)), 1)          # not fine / coarse
        self.assertEqual(kv.fixes_for("value_p99", "high", rows), [])

    def test_off_metrics_and_palette(self):
        card = dict(CARD, palette_ok=False, palette_distance=8.0, palette_band=[0, 6.9])
        off = kv.off_metrics(card)
        self.assertEqual(off[0][:2], ("value_p99", "highlights (p99)"))
        self.assertEqual(off[0][-1], "low")
        self.assertEqual(off[1][0], "palette")


class SectionTests(unittest.TestCase):
    def test_game_rows_show_differences_and_problems(self):
        subject = row("fa-x", "subject", v_mean=0.30, v_p95=0.68, v_p99=0.93, chroma=12.2, detail=0.11,
                      shadow=0.50, reach=1.7)
        idle = row("fa-x", "subject", "no_recipe", "east", v_mean=0.3, v_p95=0.7, v_p99=0.9, chroma=12.0,
                   detail=0.1, shadow=0.6, reach=1.0)
        lines, problems = kv.game_section({"rows": [PEER, subject, idle], "frames": 32, "moving": 0.02},
                                          "oil-refinery", ["ingame/pair-north.png"])
        text = "\n".join(lines)
        self.assertIn("(-0.04 / -0.17 / -0.07)", text)
        self.assertIn("(1.10x)", text)
        self.assertEqual(len(problems), 2)                                      # no recipe, lighter shadow
        self.assertIn("no_recipe", problems[0])

    def test_score_table_carries_the_kit_change(self):
        lines, problems = kv.score_section(CARD, kv.fix_rows())
        self.assertIn("2/2 rules, 16/17 metrics in band.", lines[0])
        self.assertIn("highlights (p99) low", lines[-1])
        self.assertEqual(problems, [])

    def test_report_head(self):
        with tempfile.TemporaryDirectory() as d:
            path = kv.write_report(Path(d) / "v.md", "fa-x", "oil-refinery", [("Lint", ["ok"])], [], ["verify/lint.log"],
                                   ["ingame/pair-north.png"], off=1)
            text = path.read_text(encoding="utf-8")
        self.assertIn("**Nothing blocking.**", text)
        self.assertIn("1 metric outside its band", text)
        self.assertIn("Look at: `ingame/pair-north.png`", text)

    def test_facing_order(self):
        names = ["ingame/facings.png", "ingame/pair-west.png", "ingame/pair-north.png", "ingame/pair-east.png"]
        self.assertEqual(sorted(names, key=kv._facing_order),
                         ["ingame/pair-north.png", "ingame/pair-east.png", "ingame/pair-west.png", "ingame/facings.png"])


class VerifyFlowTests(unittest.TestCase):
    def test_skipped_game_still_reports_lint_and_score(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            spec_path = d / "x.yaml"
            spec_path.write_text("name: fa-x\n", encoding="utf-8")
            (d / "mod").mkdir()

            def fake_run(cmd, log):
                Path(log).write_text("ran\n", encoding="utf-8")
                tool = Path(cmd[1]).name
                if tool == "lint.py":
                    out = Path(cmd[cmd.index("--out") + 1])
                    out.mkdir(parents=True, exist_ok=True)
                    (out / "lint.json").write_text(json.dumps({"counts": {"error": 0}, "issues": []}))
                elif tool == "score.py":
                    (d / "score").mkdir(exist_ok=True)
                    (d / "score" / "scorecard.json").write_text(json.dumps(CARD))
                return 0

            with mock.patch.object(kv, "_run", fake_run), \
                    mock.patch.object(ingame_shot, "preflight", lambda: ["the screen is locked: unlock it first"]):
                path, n = quiet(kv.verify, spec_path, {"name": "fa-x"}, d / "mod")
            text = path.read_text(encoding="utf-8")
            concept = {"lines": ["reference: silhouette overlap 74%; the concept is 9% taller at the same width",
                                 "  keep: twin stacks"], "picture": "verify/reference.png"}
            with mock.patch.object(kv, "_run", fake_run), \
                    mock.patch.object(ingame_shot, "preflight", lambda: ["the screen is locked: unlock it first"]):
                path, _ = quiet(kv.verify, spec_path, {"name": "fa-x"}, d / "mod", concept=concept)
            with_concept = path.read_text(encoding="utf-8")
        self.assertEqual(n, 1)
        self.assertIn("the game check did not run: the screen is locked", text)
        self.assertIn("16/17 metrics in band", text)
        self.assertIn("0 errors", text)
        self.assertIn("`score/where.png`", text)
        self.assertNotIn("Beside the concept", text)
        self.assertIn("## Beside the concept", with_concept)
        self.assertIn("keep: twin stacks", with_concept)
        self.assertLess(with_concept.index("`verify/reference.png`"), with_concept.index("`score/where.png`"))


class PairSheetTests(unittest.TestCase):
    def test_pairs_and_facings_at_one_to_one(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for k in ("day", "night"):
                Image.new("RGB", (2048, 384), (120, 90, 60)).save(d / f"{k}.png")
            layout = {"ppt": 64, "center": [0, 0], "gap": 4}
            rows = [dict(row("am2", "compare"), box=[-14, -1, -11, 2])]
            rows += [dict(row("fa-x", "subject", direction=w), box=[x, -1, x + 3, 2])
                     for w, x in (("north", -7), ("east", 0), ("south", 7))]
            paths = ingame_shot.pair_sheets(d, layout, rows)
            sizes = {}
            for p in paths:
                with Image.open(p) as im:
                    sizes[p.name] = im.size
        crop = (3 + 0.5 + 3) * 64                                              # box, half a tile west, 3 east
        self.assertEqual(sizes["pair-north.png"], (2 * crop + 8, 2 * (384 + 20)))
        self.assertEqual(sizes["facings.png"], (2 * crop + 8, 2 * (384 + 20)))
        self.assertEqual(len(paths), 4)


@unittest.skipUnless(os.name == "nt", "Windows checks")
class PreflightTests(unittest.TestCase):
    def test_disconnected_session_and_running_game(self):
        def fake(cmd, **kw):
            out = (">fcmen                                     1  Disc        4:05  12/18/2026 6:18 AM\n"
                   if cmd[0] == "query" else '"factorio.exe","1234","Console","1","900,000 K"\n')
            return subprocess.CompletedProcess(cmd, 0, stdout=out)
        with mock.patch("subprocess.run", fake):
            problems = ingame_shot.preflight()
        self.assertTrue(any("disconnected" in p for p in problems))
        self.assertTrue(any("already running" in p for p in problems))


class StampTests(unittest.TestCase):
    SPEC = {"name": "fa-test", "tiles": [3, 3], "factorio_version": "2.1", "parts": []}

    def test_unedited_data_lua_is_regenerated_and_edited_kept(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "data.lua"
            quiet(kit_mod.write_mod, d, "fa-test", self.SPEC, {})
            self.assertTrue(kit_mod.unedited(data))
            quiet(kit_mod.write_mod, d, "fa-test", dict(self.SPEC, prototype={"crafting_speed": 3}), {})
            self.assertIn("e.crafting_speed = 3", data.read_text(encoding="utf-8"))   # unedited: replaced
            data.write_text(data.read_text(encoding="utf-8").replace("= 3", "= 7"), encoding="utf-8")
            self.assertFalse(kit_mod.unedited(data))
            quiet(kit_mod.write_mod, d, "fa-test", self.SPEC, {})
            self.assertIn("e.crafting_speed = 7", data.read_text(encoding="utf-8"))   # edited: kept
            quiet(kit_mod.write_mod, d, "fa-test", self.SPEC, {}, force=True)
            self.assertNotIn("crafting_speed", data.read_text(encoding="utf-8"))

    def test_files_without_a_stamp_count_as_edited(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "data.lua").write_text("-- old\n", encoding="utf-8")
            self.assertFalse(kit_mod.unedited(Path(d) / "data.lua"))


if __name__ == "__main__":
    unittest.main()
