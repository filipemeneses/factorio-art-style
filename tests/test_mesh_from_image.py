"""tools/mesh_from_image.py without a GPU: the graph, the picture, the axes, the cleaning, the
printed line, ComfyUI's errors and a fake ComfyUI for the whole run."""
import io
import json
import socket
import struct
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import mesh_from_image as mfi  # noqa: E402

try:
    import trimesh
    import creature_mesh  # noqa: F401
except ImportError:            # the mesh tools are optional (requirements-mesh.txt)
    trimesh = None

needs_mesh = unittest.skipIf(trimesh is None, "needs requirements-mesh.txt")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def part_picture(size=(300, 400), box=(60, 50, 240, 330)):
    """A grey block on transparency."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle(box, fill=(120, 110, 100, 255))
    return im


def generated(speck=True):
    """What the generator gives, in glTF axes (y up, the picture's viewer at +z): a body 1.6 high,
    a nose on the side the picture showed, and a floating speck."""
    body = trimesh.creation.box(extents=[0.8, 1.6, 0.6]).subdivide().subdivide().subdivide()   # 768 faces
    nose = trimesh.creation.box(extents=[0.2, 0.2, 0.4]).subdivide().subdivide()               # 192
    nose.apply_translation([0.0, 0.0, 0.4])
    parts = [body, nose]
    if speck:
        s = trimesh.creation.box(extents=[0.02, 0.02, 0.02])                                    # 12: under 2 %
        s.apply_translation([1.5, 1.5, 1.5])
        parts.append(s)
    return trimesh.util.concatenate(parts)


def blender_gltf_import(v):
    """Blender's glTF (and default OBJ) importer: y up -> z up."""
    return np.c_[v[:, 0], -v[:, 2], v[:, 1]]


class GraphTests(unittest.TestCase):
    def test_graph_carries_the_options_and_links_resolve(self):
        g = mfi.graph("fa_mesh_pump.png", seed=7, resolution=320, steps=12, prefix="mesh/fa_pump")
        json.dumps(g)
        self.assertEqual(g["2"]["inputs"]["image"], "fa_mesh_pump.png")
        self.assertEqual(g["1"]["inputs"]["ckpt_name"], mfi.CKPT)
        self.assertEqual(g[mfi.SAMPLER]["inputs"]["seed"], 7)
        self.assertEqual(g[mfi.SAMPLER]["inputs"]["steps"], 12)
        self.assertEqual(g["8"]["inputs"]["octree_resolution"], 320)
        self.assertEqual(g["10"]["inputs"]["filename_prefix"], "mesh/fa_pump")
        self.assertEqual(g["3"]["inputs"]["crop"], "none")     # the square goes in whole
        for nid, node in g.items():
            for v in node["inputs"].values():
                if isinstance(v, list):
                    self.assertIn(v[0], g, f"node {nid} links to a missing node")
        types = {n["class_type"] for n in g.values()}
        self.assertTrue(set(mfi.NODES) <= types)
        self.assertEqual(set(mfi.STAGES) - set(g), set())

    def test_crop_argument(self):
        self.assertEqual(mfi.parse_crop("10, 20,110,220"), (10, 20, 110, 220))
        for bad in ("10,20,5,220", "1,2,3", "a,b,c,d"):
            with self.assertRaises(Exception):
                mfi.parse_crop(bad)


class PictureTests(unittest.TestCase):
    def test_part_is_centred_on_a_white_square(self):
        pic, how = mfi.prepare(part_picture(), side=512)
        self.assertEqual(how, "alpha")
        self.assertEqual(pic.size, (512, 512))
        self.assertEqual(pic.mode, "RGB")
        a = np.asarray(pic).astype(int)
        self.assertTrue((a[0, 0] == 255).all() and (a[-1, -1] == 255).all())
        ys, xs = np.nonzero((a < 200).all(axis=2))
        self.assertAlmostEqual((ys.max() - ys.min() + 1) / 512, 0.85, delta=0.01)   # longer side fills 85 %
        self.assertAlmostEqual((ys.min() + ys.max()) / 2, 255.5, delta=1.5)
        self.assertAlmostEqual((xs.min() + xs.max()) / 2, 255.5, delta=1.5)
        self.assertAlmostEqual((xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1), 181 / 281, delta=0.01)

    def test_model_haze_goes_and_the_edge_stays(self):
        np.testing.assert_array_equal(mfi.harden(np.array([0, 60, 90, 128, 170, 255], np.uint8)),
                                      [0, 0, 0, 130, 255, 255])

    def test_an_images_own_alpha_is_kept_soft(self):
        im = part_picture()
        ImageDraw.Draw(im).rectangle((60, 50, 240, 100), fill=(0, 0, 0, 128))   # a half-clear top
        pic, how = mfi.prepare(im, side=512)
        self.assertEqual(how, "alpha")
        a = np.asarray(pic).astype(int)
        ys, xs = np.nonzero((a < 250).all(axis=2))
        top = a[ys.min() + 5, (xs.min() + xs.max()) // 2]
        self.assertTrue((abs(top - 127) < 10).all(), top)                   # black at half alpha on white

    def test_crop_takes_one_part_of_a_concept(self):
        im = Image.new("RGBA", (400, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((20, 20, 120, 180), fill=(200, 40, 40, 255))      # the part
        d.rectangle((250, 60, 380, 120), fill=(40, 40, 200, 255))     # its neighbour
        pic, _ = mfi.prepare(im, crop=(0, 0, 200, 200), side=256)
        a = np.asarray(pic).astype(int)
        red = (a[..., 0] > 150) & (a[..., 2] < 100)
        blue = (a[..., 2] > 150) & (a[..., 0] < 100)
        self.assertGreater(red.sum(), 1000)
        self.assertEqual(blue.sum(), 0)


@needs_mesh
class AxesTests(unittest.TestCase):
    def test_generated_front_faces_south_and_up_is_z(self):
        m = mfi.unit(mfi.to_kit(generated(speck=False), ".glb"))
        lo, hi = m.bounds
        self.assertAlmostEqual(lo[2], 0.0, places=6)                  # floor at z = 0
        self.assertAlmostEqual(m.extents[2], 1.0, places=6)           # the 1.6 high body is the largest side
        self.assertAlmostEqual(lo[0] + hi[0], 0.0, places=6)          # centred on x and y
        self.assertAlmostEqual(lo[1] + hi[1], 0.0, places=6)
        front = m.vertices[m.vertices[:, 1] < lo[1] + 1e-6]
        back = m.vertices[m.vertices[:, 1] > hi[1] - 1e-6]
        self.assertLess(np.ptp(front[:, 0]), 0.2)                     # the narrow nose is at -y (south)
        self.assertGreater(np.ptp(back[:, 0]), 0.4)

    def test_written_axes_come_back_through_blenders_importers(self):
        m = mfi.unit(mfi.to_kit(generated(speck=False), ".glb"))
        for ext in (".glb", ".obj"):
            np.testing.assert_allclose(blender_gltf_import(mfi.to_file(m.vertices, ext)), m.vertices, atol=1e-9)
        for ext in (".ply", ".stl"):                                  # imported z-up as written
            np.testing.assert_allclose(mfi.to_file(m.vertices, ext), m.vertices)
        # z-up inputs are taken as they are
        np.testing.assert_allclose(mfi.to_kit(m, ".ply").vertices, m.vertices)

    def test_glb_round_trip_keeps_kit_axes(self):
        m = mfi.unit(mfi.to_kit(generated(speck=False), ".glb"))
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "p.glb"
            mfi.write(m, out)
            back = trimesh.load(out, force="mesh", process=False)
        lo, hi = m.bounds
        k = blender_gltf_import(back.vertices)
        np.testing.assert_allclose(k.min(axis=0), lo, atol=1e-5)
        np.testing.assert_allclose(k.max(axis=0), hi, atol=1e-5)


@needs_mesh
class CleanTests(unittest.TestCase):
    def test_specks_go_and_the_part_keeps_its_pieces(self):
        m, dropped = mfi.drop_specks(generated(), 0.02)
        self.assertEqual(dropped, 1)
        self.assertEqual(len(m.split(only_watertight=False)), 2)       # body and nose stay
        self.assertLess(m.bounds[1][0], 1.0)

    def test_face_budget(self):
        m = trimesh.creation.icosphere(subdivisions=5)                 # 20480 faces
        out, dropped = mfi.clean(m, faces=3000)
        self.assertEqual(dropped, 0)
        self.assertLessEqual(len(out.faces), 3300)
        self.assertGreater(len(out.faces), 2000)
        self.assertAlmostEqual(max(out.extents), 2.0, places=2)       # the generator's scale

    def test_rebuild_makes_one_watertight_surface(self):
        a = trimesh.creation.box(extents=[1.0, 1.0, 1.0])
        b = trimesh.creation.box(extents=[0.4, 0.4, 0.4])
        b.apply_translation([0.0, 0.6, 0.0])                          # overlapping: inner faces
        with redirect_stdout(io.StringIO()):
            out, _ = mfi.clean(trimesh.util.concatenate([a, b]), rebuild=48, faces=20000)
        self.assertTrue(out.is_watertight)
        self.assertEqual(len(out.split(only_watertight=False)), 1)


class LineTests(unittest.TestCase):
    def test_spec_line_is_yaml_for_a_mesh_part(self):
        line = mfi.spec_line("pump", "meshes/pump.glb", "width", 2.5, "@metal")
        self.assertEqual(line, '- {id: pump, type: mesh, file: meshes/pump.glb, fit: width, size: 2.5, paint: "@metal"}')
        self.assertEqual(yaml.safe_load(line), [{"id": "pump", "type": "mesh", "file": "meshes/pump.glb",
                                                  "fit": "width", "size": 2.5, "paint": "@metal"}])
        self.assertIn("paint: concrete}", mfi.spec_line("house", "h.glb", paint="concrete"))

    def test_file_is_relative_to_the_spec(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "pump" / "meshes" / "head.glb"
            self.assertEqual(mfi.spec_file(out), "meshes/head.glb")
            self.assertEqual(mfi.spec_file(Path(d) / "head.glb"), "head.glb")
            self.assertEqual(mfi.spec_file(out, Path(d) / "specs" / "pump.yaml"), "../pump/meshes/head.glb")
            self.assertEqual(mfi.work_dir(out), Path(d) / "pump" / "build" / "meshes")

    @needs_mesh
    def test_report_gives_faces_bounds_and_size(self):
        m = mfi.unit(mfi.to_kit(generated(speck=False), ".glb"))
        text = mfi.report(m, "x/meshes/p.glb", "meshes/p.glb", "p", "height", 2.0, "@frame", dropped=3)
        self.assertIn(f"{len(m.faces)} faces", text)
        self.assertIn("3 specks dropped", text)
        self.assertIn("z 0..1.000", text)
        self.assertIn("2.00 high", text)
        self.assertTrue(text.splitlines()[-1].strip().startswith("- {id: p, type: mesh"))


class ComfyMessageTests(unittest.TestCase):
    def test_unreachable_server_says_how_to_start_it(self):
        port = free_port()
        url = f"http://127.0.0.1:{port}"
        with self.assertRaises(mfi.Unreachable) as c:
            mfi.Comfy(url).check()
        text = str(c.exception)
        self.assertIn(f"not reachable at {url}", text)
        self.assertIn(f"python main.py --port {port}", text)
        self.assertIn(mfi.CKPT, text)
        self.assertIn("FA_COMFY_URL", text)

    @needs_mesh
    def test_main_stops_when_unreachable(self):
        port = free_port()
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "part.png"
            part_picture().save(src)
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                code = mfi.main([str(src), "--out", str(Path(d) / "meshes" / "p.glb"),
                                 "--comfy", f"http://127.0.0.1:{port}"])
            self.assertEqual(code, 2)
            self.assertIn("not reachable", err.getvalue())
            self.assertFalse((Path(d) / "meshes").exists())

    @needs_mesh
    def test_missing_picture_and_empty_cut(self):
        with tempfile.TemporaryDirectory() as d:
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                code = mfi.main([str(Path(d) / "nothing.png"), "--out", str(Path(d) / "p.glb")])
            self.assertEqual(code, 2)
            self.assertIn("no such file", err.getvalue())
        with self.assertRaises(ValueError):
            mfi.prepare(Image.new("RGBA", (64, 64), (0, 0, 0, 0)))

    def test_refusal_names_the_node(self):
        body = json.dumps({
            "error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation", "details": ""},
            "node_errors": {"1": {"class_type": "ImageOnlyCheckpointLoader", "errors": [
                {"type": "value_not_in_list", "message": "Value not in list", "details": "ckpt_name: 'x' not in []"}]}}}).encode()
        text = mfi.describe_refusal(body)
        self.assertIn("Prompt outputs failed validation", text)
        self.assertIn("node 1 (ImageOnlyCheckpointLoader): Value not in list: ckpt_name", text)
        self.assertIn("plain text", mfi.describe_refusal(b"plain text"))

    def test_execution_error_names_node_and_exception(self):
        entry = {"status": {"status_str": "error", "completed": False, "messages": [
            ["execution_start", {"prompt_id": "p"}],
            ["execution_error", {"prompt_id": "p", "node_id": "7", "node_type": "KSampler",
                                 "exception_type": "torch.OutOfMemoryError",
                                 "exception_message": "CUDA out of memory\n", "traceback": ["  File x\n", "    boom\n"]}]]}}
        text = mfi.describe_error(entry)
        self.assertTrue(text.startswith("ComfyUI failed in node 7 (KSampler): torch.OutOfMemoryError: CUDA out of memory"))
        self.assertIn("boom", text)
        self.assertIn("interrupted", mfi.describe_error({"status": {"messages": [["execution_interrupted", {}]]}}))

    def test_glb_of_finds_the_saved_file(self):
        entry = {"outputs": {"10": {"3d": [{"filename": "fa_00001_.glb", "subfolder": "mesh", "type": "output"}]},
                             "2": {"images": [{"filename": "x.png"}]}}}
        self.assertEqual(mfi.glb_of(entry)["subfolder"], "mesh")
        self.assertIsNone(mfi.glb_of({"outputs": {}}))


def server_frame(data, opcode=1, fin=True):
    n = len(data)
    head = bytes([(0x80 if fin else 0) | opcode])
    head += bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n)
    return head + data


class WebsocketTests(unittest.TestCase):
    def test_frames(self):
        self.assertEqual(mfi.parse_frame(server_frame(b"hi")), (True, 1, b"hi", 4))
        big = b"x" * 300
        self.assertEqual(mfi.parse_frame(server_frame(big))[2], big)
        self.assertIsNone(mfi.parse_frame(server_frame(big)[:100]))
        self.assertIsNone(mfi.parse_frame(b"\x81"))
        masked = mfi.frame(10, b"pong!", mask=b"\x01\x02\x03\x04")
        self.assertEqual(mfi.parse_frame(masked), (True, 10, b"pong!", len(masked)))

    def test_recv_answers_pings_joins_fragments_and_skips_binary(self):
        a, b = socket.socketpair()
        ws = object.__new__(mfi.Socket)
        ws.sock, ws.buf, ws.op, ws.msg = a, bytearray(), None, b""
        try:
            b.sendall(server_frame(b"p1", opcode=9) + server_frame(b"\x00preview", opcode=2)
                      + server_frame(b'{"type": ', fin=False) + server_frame(b'"status"}', opcode=0)[:3])
            b.sendall(server_frame(b'"status"}', opcode=0)[3:])
            self.assertEqual(ws.recv(2.0), '{"type": "status"}')
            b.settimeout(2.0)
            pong = mfi.parse_frame(b.recv(64))
            self.assertEqual(pong[1:3], (10, b"p1"))
            self.assertIsNone(ws.recv(0.05))                               # nothing more: no wait past the timeout
            b.close()
            with self.assertRaises(ConnectionError):
                ws.recv(2.0)
        finally:
            a.close()


class FakeComfy:
    """A ComfyUI stand-in: the routes the tool uses, an optional /ws and a canned result."""

    def __init__(self, glb, ws=True, fail=False):
        self.glb, self.ws, self.fail = glb, ws, fail
        self.graph, self.uploads, self.views = None, [], []
        self.queued = threading.Event()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, obj, code=200, body=None, kind="application/json"):
                body = json.dumps(obj).encode() if body is None else body
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path, _, query = self.path.partition("?")
                if path == "/system_stats":
                    return self.reply({"system": {}})
                if path.startswith("/object_info/"):
                    n = path.rsplit("/", 1)[1]
                    if n == "ImageOnlyCheckpointLoader":
                        return self.reply({n: {"input": {"required": {"ckpt_name": [[mfi.CKPT, "other.safetensors"]]}}}})
                    return self.reply({n: {"input": {}}})
                if path == "/ws":
                    if not fake.ws:
                        return self.reply({}, 404)
                    self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
                    self.wfile.flush()
                    fake.queued.wait(10)
                    for ev in ({"type": "executing", "data": {"node": "7", "prompt_id": "someone-else"}},
                               {"type": "executing", "data": {"node": "1", "prompt_id": "p1"}},
                               {"type": "executing", "data": {"node": "7", "prompt_id": "p1"}},
                               {"type": "progress", "data": {"value": 10, "max": 20, "node": "7", "prompt_id": "p1"}},
                               {"type": "executing", "data": {"node": None, "prompt_id": "p1"}}):
                        self.wfile.write(server_frame(json.dumps(ev).encode()))
                    self.wfile.flush()
                    self.close_connection = True
                    return
                if path == "/history/p1":
                    if not fake.queued.is_set():
                        return self.reply({})
                    if fake.fail:
                        return self.reply({"p1": {"outputs": {}, "status": {"status_str": "error", "completed": False, "messages": [
                            ["execution_error", {"node_id": "8", "node_type": "VAEDecodeHunyuan3D",
                                                 "exception_type": "RuntimeError", "exception_message": "decode failed",
                                                 "traceback": []}]]}}})
                    return self.reply({"p1": {"status": {"status_str": "success", "completed": True, "messages": []},
                                              "outputs": {"10": {"3d": [{"filename": "fa_p_00001_.glb", "subfolder": "mesh",
                                                                         "type": "output"}]}}}})
                if path == "/view":
                    fake.views.append(query)
                    return self.reply(None, body=fake.glb, kind="model/gltf-binary")
                return self.reply({}, 404)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/upload/image":
                    fake.uploads.append(body)
                    return self.reply({"name": "fa_mesh_p.png", "subfolder": "", "type": "input"})
                if self.path == "/prompt":
                    fake.graph = json.loads(body)["prompt"]
                    fake.queued.set()
                    return self.reply({"prompt_id": "p1", "number": 0, "node_errors": {}})
                return self.reply({}, 404)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@needs_mesh
class RunTests(unittest.TestCase):
    def run_tool(self, fake, *extra):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        src = d / "part.png"
        part_picture().save(src)
        out = d / "meshes" / "p.glb"
        so, se = io.StringIO(), io.StringIO()
        with redirect_stdout(so), redirect_stderr(se):
            code = mfi.main([str(src), "--out", str(out), "--comfy", fake.url, *extra], poll=0.02)
        return code, out, so.getvalue(), se.getvalue(), d

    def setUp(self):
        self.glb = generated().export(file_type="glb")

    def test_whole_run_over_the_websocket(self):
        fake = FakeComfy(self.glb)
        self.addCleanup(fake.close)
        code, out, text, err, d = self.run_tool(fake, "--seed", "5", "--resolution", "300", "--size", "2")
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.graph[mfi.SAMPLER]["inputs"]["seed"], 5)
        self.assertEqual(fake.graph["8"]["inputs"]["octree_resolution"], 300)
        self.assertEqual(fake.graph["2"]["inputs"]["image"], "fa_mesh_p.png")
        self.assertIn(b"\x89PNG", fake.uploads[0])
        self.assertIn("subfolder=mesh", fake.views[0])
        self.assertIn("sampling", text)
        self.assertIn("step 10/20", text)
        self.assertIn("1 specks dropped", text)
        self.assertIn("- {id: p, type: mesh, file: meshes/p.glb, fit: width, size: 2,", text)
        self.assertIn("timings: cut-out", text)
        self.assertTrue((d / "build" / "meshes" / "p-input.png").is_file())
        self.assertTrue((d / "build" / "meshes" / "p-raw.glb").is_file())
        k = blender_gltf_import(trimesh.load(out, force="mesh", process=False).vertices)
        self.assertAlmostEqual(k[:, 2].min(), 0.0, places=5)
        self.assertAlmostEqual(np.ptp(k, axis=0).max(), 1.0, places=5)
        self.assertLess(np.ptp(k[k[:, 1] < k[:, 1].min() + 1e-5][:, 0]), 0.2)   # nose to the south

    def test_polls_without_a_websocket_and_prints_comfys_error(self):
        fake = FakeComfy(self.glb, ws=False, fail=True)
        self.addCleanup(fake.close)
        code, out, text, err, _ = self.run_tool(fake)
        self.assertEqual(code, 2)
        self.assertIn("no websocket", text)
        self.assertIn("node 8 (VAEDecodeHunyuan3D): RuntimeError: decode failed", err)
        self.assertFalse(out.exists())

    def test_missing_checkpoint_is_named(self):
        fake = FakeComfy(self.glb)
        self.addCleanup(fake.close)
        code, _, _, err, _ = self.run_tool(fake, "--ckpt", "hunyuan3d-dit-v2-mini.safetensors")
        self.assertEqual(code, 2)
        self.assertIn("no checkpoint hunyuan3d-dit-v2-mini.safetensors", err)
        self.assertIsNone(fake.graph)

    def test_a_mesh_input_is_cleaned_without_comfyui(self):
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / "p-raw.glb"
            raw.write_bytes(self.glb)
            out = Path(d) / "p.ply"
            with redirect_stdout(io.StringIO()) as so:
                code = mfi.main([str(raw), "--out", str(out), "--comfy", f"http://127.0.0.1:{free_port()}",
                                 "--paint", "concrete", "--fit", "height"])
            self.assertEqual(code, 0)
            m = trimesh.load(out, force="mesh", process=False)          # .ply: kit axes as written
            self.assertAlmostEqual(m.bounds[0][2], 0.0, places=5)
            self.assertAlmostEqual(m.extents[2], 1.0, places=5)
            self.assertIn("paint: concrete}", so.getvalue())


if __name__ == "__main__":
    unittest.main()
