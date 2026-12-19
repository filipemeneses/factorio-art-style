"""Offline coverage for the LM Studio building workflow."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gemma_building as gb
import kit


def sample():
    return dict(tiles=[3, 3], peer="chemical-plant", palette={"paint": "green"},
                parts=[dict(id="body", type="housing", size=[2.6, 3.6, 1.2], mask=True),
                       dict(id="rotor", type="fan", on="body.top", radius=0.6, turns=1),
                       dict(id="light", type="lamp", on="body.south", at=[0.8, 0.7])])


class BuildingTests(unittest.TestCase):
    def test_vision_request(self):
        args = SimpleNamespace(port=1234, model="google/gemma-4-12b")
        with tempfile.TemporaryDirectory() as tmp, patch.object(gb.http.client, "HTTPConnection") as http:
            path = Path(tmp) / "look.png"
            Image.new("RGB", (30, 30)).save(path)
            conn = http.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.__iter__.return_value = [
                b'data: {"choices":[{"delta":{"content":"PA"}}]}\n',
                b'\n',
                b'data: {"choices":[{"delta":{"content":"SS"},"finish_reason":"stop"}]}\n',
                b'data: [DONE]\n',
            ]
            self.assertEqual(gb.ask(args, "inspect", [gb.picture(path)]), "PASS")
            self.assertEqual(http.call_args.args, ("127.0.0.1", 1234))
            method, route, body, _ = conn.request.call_args.args
            self.assertEqual((method, route), ("POST", "/v1/chat/completions"))
            request = json.loads(body)
            self.assertTrue(request["stream"])
            self.assertEqual(request["model"], args.model)
            image = request["messages"][0]["content"][1]
            self.assertTrue(image["image_url"]["url"].startswith("data:image/png;base64,"))
            conn.close.assert_called_once()
            response.__iter__.return_value = [
                b'data: {"choices":[{"delta":{"content":"PASS"}}]}\n',
                b'data: {"choices":[{"finish_reason":"length"}]}\n',
            ]
            with self.assertRaisesRegex(RuntimeError, "response limit"):
                gb.ask(args, "inspect", [gb.picture(path)])

    def test_only_design_data_reaches_kit(self):
        raw = json.dumps(dict(sample(), name="../bad", prototype={"copy": "bad"}))
        spec, peer = gb.design(f"```json\n{raw}\n```", "fa-dryer")
        self.assertEqual(spec["name"], "fa-dryer")
        self.assertEqual(peer, "chemical-plant")
        with self.assertRaises(ValueError):
            gb.design(json.dumps(dict(sample(), extends="other.yaml")), "fa-dryer")
        self.assertNotIn("prototype", spec)
        for change in [dict(type="mesh"), dict(file="bad"), dict(on="later.top"), dict(id="rotor")]:
            obj = sample()
            obj["parts"][0].update(change)
            with self.assertRaises(ValueError):
                gb.design(json.dumps(obj), "fa-dryer")

    def test_feedback_and_full_pipeline(self):
        calls = []

        def fake_run(folder, label, tool, *args):
            calls.append(label)
            if label in ("blockout", "look"):
                self.assertEqual(kit.load_spec(args[1])["parts"][1]["on"], "body.top")
                (folder / "build").mkdir(exist_ok=True)
                Image.new("RGB", (16, 16)).save(folder / "build/fa-dryer-look.png")
            elif label in ("game", "score", "lint"):
                out = args[-1]
                out.mkdir()
                filename = {"game": "report.md", "score": "scorecard.md", "lint": "lint.md"}[label]
                (out / filename).write_text("| subject | north | working |")
                for name in ("day.png", "night.png", "anim.gif", "fa-dryer-scored.png", "where.png"):
                    Image.new("RGB", (16, 16)).save(out / name)

        args = SimpleNamespace(name="fa-dryer", brief="ore dryer", model="gemma-4", attempts=2, until="audit")
        raw = json.dumps(sample())
        replies = [raw, "REVISE silhouette", raw, "PASS", "PASS", "PASS", "PASS"]
        prompt = gb.instructions(args)
        self.assertIn("chimney", prompt)
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(gb, "ROOT", Path(tmp)),
              patch.object(gb, "instructions", return_value=prompt),
              patch.object(gb, "run", fake_run),
              patch.object(gb, "ask", side_effect=replies) as ask):
            gb.create(args)
            self.assertIn("REVISE silhouette", ask.call_args_list[2].args[1])
            self.assertEqual(calls, ["blockout", "blockout", "look", "pack", "lint", "game", "score"])
            with self.assertRaises(FileExistsError):
                gb.create(args)
