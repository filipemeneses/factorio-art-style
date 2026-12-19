"""Turn a picture of one part into a mesh a spec can use, with Hunyuan3D-2 on a local ComfyUI.

    python tools/mesh_from_image.py IMAGE --out examples/NAME/meshes/PART.glb [options]

1. The part is cut out of IMAGE (tools/concept.py: the image's own alpha or the local isnet
   model; --crop takes it from a region of a larger concept) and centred on a white square.
2. ComfyUI turns it into a mesh with Hunyuan3D-2 (hunyuan3d-dit-v2_fp16.safetensors) and the GLB
   comes back. The tool waits on ComfyUI's websocket and prints each stage.
3. Pieces under 2 % of the largest one's faces go (floating specks). --rebuild remakes the
   surface from voxels (watertight, no inner faces) and --smooth relaxes it. It is decimated to
   --faces.
4. It is turned to the kit's axes (up +z; the side the picture shows toward -y, south, where the
   game camera is), centred on x and y with its floor at z = 0, scaled so its largest side is 1
   and written in the axes Blender imports the format with (y up for .glb and .obj).
5. The `type: mesh` line to paste into the spec is printed last, with faces and bounds.

The prepared picture and the raw GLB stay in the work folder (examples/NAME/build/meshes/). Give
the raw GLB, or any .glb .gltf .obj .ply .stl, as IMAGE to clean it again without ComfyUI: a new
--faces or --rebuild costs no GPU time.

ComfyUI: --comfy, else FA_COMFY_URL, else http://127.0.0.1:8199 (not localhost: on Windows that
tries IPv6 first and costs 2 s a request against ComfyUI's IPv4-only default). It needs the
Hunyuan3D-2 nodes (built in to current ComfyUI) and the checkpoint in models/checkpoints. The
cut-out model is found as tools/concept.py says (--segment-model, FA_SEGMENT_MODEL,
.cache/models/).

Generate one part per picture (a tank, a pump head, a rotor), never a whole building: the
generator bakes thick legs into bodies and makes plate seams shallow. The side facing the
picture's viewer ends up facing south. From a 3/4 view it squares the part up, turning the face
nearest the viewer south, and guesses the hidden side (a pump drawn with one flywheel came out
with two): set `orient` in 90 degree steps to show another face.

Needs requirements-mesh.txt; the cut-out also wants requirements-concept.txt.
"""

import argparse
import base64
import functools
import json
import os
import socket
import ssl
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

say = functools.partial(print, flush=True)     # progress shows when the output is a file too

DEFAULT_COMFY = "http://127.0.0.1:8199"
CKPT = "hunyuan3d-dit-v2_fp16.safetensors"
MESH_INPUTS = {".glb", ".gltf", ".obj", ".ply", ".stl"}
MESH_OUTPUTS = {".glb", ".obj", ".ply", ".stl"}
Y_UP = {".glb", ".gltf", ".obj"}                 # Blender imports these y-up and turns them z-up
NODES = ("ImageOnlyCheckpointLoader", "Hunyuan3Dv2Conditioning", "EmptyLatentHunyuan3Dv2",
         "VAEDecodeHunyuan3D", "VoxelToMesh", "SaveGLB")
SAMPLER = "7"
STAGES = {"1": "loading the model", "7": "sampling", "8": "decoding the shape", "9": "meshing",
          "10": "saving the GLB"}


class ComfyError(RuntimeError):
    def __init__(self, message, body=b""):
        super().__init__(message)
        self.body = body


class Unreachable(ComfyError):
    pass


# -- the picture -------------------------------------------------------------------------------

def parse_crop(text):
    try:
        box = tuple(int(round(float(v))) for v in text.replace(" ", "").split(","))
    except ValueError:
        box = ()
    if len(box) != 4 or box[2] <= box[0] or box[3] <= box[1]:
        raise argparse.ArgumentTypeError(f"--crop wants X0,Y0,X1,Y1 in pixels, got {text!r}")
    return box


def harden(mask):
    """A steep ramp around half alpha: the model's unsure haze (background it half kept, as in a
    small crop of a busy concept) goes, the anti-aliased edge stays. Less debris and a faster
    decode, but on the one concept crop tried the part came out lower and stubbier: opt-in."""
    a = np.asarray(mask, dtype=np.float32) / 255.0
    return np.round(np.clip((a - 0.5) * 4.0 + 0.5, 0.0, 1.0) * 255).astype(np.uint8)


def prepare(im, crop=None, fill=0.85, side=1024, model=None, hard=False):
    """(the part on a white square, how it was cut out): the input Hunyuan3D-2 expects. The
    part's longer side fills `fill` of the square, as the generator's own preprocessing does.
    `hard` hardens a segmentation model's mask; an image's own alpha is always kept."""
    import concept
    if crop:
        im = im.crop(crop)
    mask, how = concept.segment(im, model)
    if how == "isnet" and hard:
        mask = harden(mask)
    part, _ = concept.cut(im, mask, margin=0)
    k = fill * side / max(part.size)
    size = (max(1, round(part.width * k)), max(1, round(part.height * k)))
    part = part.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")
    square = Image.new("RGBA", (side, side), (255, 255, 255, 255))
    square.alpha_composite(part, ((side - size[0]) // 2, (side - size[1]) // 2))
    return square.convert("RGB"), how


# -- ComfyUI -----------------------------------------------------------------------------------

def graph(image, seed=1, resolution=256, ckpt=CKPT, steps=20, cfg=5.0, prefix="mesh/fa_part"):
    """The API graph: picture -> Hunyuan3D-2 latent -> octree decode -> surface-net mesh -> GLB."""
    return {
        "1": {"class_type": "ImageOnlyCheckpointLoader", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "LoadImage", "inputs": {"image": image}},
        "3": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["1", 1], "image": ["2", 0], "crop": "none"}},
        "4": {"class_type": "Hunyuan3Dv2Conditioning", "inputs": {"clip_vision_output": ["3", 0]}},
        "5": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 1.0}},
        "6": {"class_type": "EmptyLatentHunyuan3Dv2", "inputs": {"resolution": 3072, "batch_size": 1}},
        SAMPLER: {"class_type": "KSampler", "inputs": {
            "model": ["5", 0], "positive": ["4", 0], "negative": ["4", 1], "latent_image": ["6", 0],
            "seed": int(seed), "steps": int(steps), "cfg": float(cfg), "sampler_name": "euler",
            "scheduler": "normal", "denoise": 1.0}},
        "8": {"class_type": "VAEDecodeHunyuan3D", "inputs": {
            "samples": ["7", 0], "vae": ["1", 2], "num_chunks": 8000, "octree_resolution": int(resolution)}},
        "9": {"class_type": "VoxelToMesh", "inputs": {"voxel": ["8", 0], "algorithm": "surface net", "threshold": 0.6}},
        "10": {"class_type": "SaveGLB", "inputs": {"mesh": ["9", 0], "filename_prefix": prefix}},
    }


def unreachable_text(url, reason, ckpt=CKPT):
    port = urllib.parse.urlsplit(url).port or 8188
    return (f"ComfyUI is not reachable at {url} ({reason}). Nothing was generated.\n"
            f"Start it, with the Hunyuan3D-2 checkpoint {ckpt} in its models/checkpoints, from the\n"
            f"ComfyUI folder:\n"
            f"    python main.py --port {port}\n"
            f"then rerun this command. --comfy URL or FA_COMFY_URL points at another server.")


def describe_refusal(body):
    """ComfyUI's answer to a graph it would not queue (HTTP 400), as lines."""
    try:
        r = json.loads(body)
    except (ValueError, TypeError):
        return (body or b"").decode("utf-8", "replace")[:1500]
    lines = []
    err = r.get("error")
    if isinstance(err, dict):
        lines.append(": ".join(s for s in (err.get("message"), err.get("details")) if s))
    elif err:
        lines.append(str(err))
    for nid, ne in sorted((r.get("node_errors") or {}).items()):
        for e in ne.get("errors", []):
            what = ": ".join(s for s in (e.get("message"), e.get("details")) if s)
            lines.append(f"node {nid} ({ne.get('class_type', '?')}): {what}")
    return "\n".join(lines) or str(r)[:1500]


def describe_error(entry):
    """Why a finished job failed, from its history entry."""
    status = entry.get("status") or {}
    for kind, data in status.get("messages") or []:
        if kind == "execution_error":
            tb = "".join((data.get("traceback") or [])[-3:]).rstrip()
            text = (f"ComfyUI failed in node {data.get('node_id')} ({data.get('node_type')}): "
                    f"{data.get('exception_type', '')}: {data.get('exception_message', '').strip()}")
            return text + ("\n" + tb if tb else "")
        if kind == "execution_interrupted":
            return "ComfyUI: the job was interrupted"
    return f"ComfyUI: the job ended with status {status.get('status_str')!r}"


def glb_of(entry):
    """The first .glb a finished job saved: {filename, subfolder, type}."""
    for nid in sorted(entry.get("outputs") or {}, key=str):
        for items in entry["outputs"][nid].values():
            for f in items if isinstance(items, list) else []:
                if isinstance(f, dict) and str(f.get("filename", "")).lower().endswith(".glb"):
                    return f
    return None


def parse_frame(buf):
    """One websocket frame from the front of `buf`: (fin, opcode, payload, bytes used), or None
    while it is incomplete."""
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    n, i = b1 & 0x7F, 2
    if n == 126:
        if len(buf) < 4:
            return None
        n, i = struct.unpack(">H", bytes(buf[2:4]))[0], 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n, i = struct.unpack(">Q", bytes(buf[2:10]))[0], 10
    mask = None
    if b1 & 0x80:
        if len(buf) < i + 4:
            return None
        mask, i = bytes(buf[i:i + 4]), i + 4
    if len(buf) < i + n:
        return None
    data = bytes(buf[i:i + n])
    if mask:
        data = bytes(c ^ mask[k % 4] for k, c in enumerate(data))
    return bool(b0 & 0x80), b0 & 0x0F, data, i + n


def frame(opcode, data, mask=None):
    """A client frame (a client masks what it sends)."""
    mask = mask or os.urandom(4)
    n = len(data)
    if n < 126:
        head = bytes([0x80 | opcode, 0x80 | n])
    elif n < 65536:
        head = bytes([0x80 | opcode, 0x80 | 126]) + struct.pack(">H", n)
    else:
        head = bytes([0x80 | opcode, 0x80 | 127]) + struct.pack(">Q", n)
    return head + mask + bytes(c ^ mask[k % 4] for k, c in enumerate(data))


class Socket:
    """Just enough of a websocket client for ComfyUI's /ws events (no extra package)."""

    def __init__(self, url, client_id, timeout=10.0):
        u = urllib.parse.urlsplit(url)
        port = u.port or (443 if u.scheme == "https" else 80)
        s = socket.create_connection((u.hostname, port), timeout=timeout)
        if u.scheme == "https":
            s = ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path.rstrip("/") + "/ws?clientId=" + client_id
        s.sendall((f"GET {path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\n"
                   f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                s.close()
                raise ConnectionError("websocket handshake: connection closed")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if not head.split(b"\r\n", 1)[0].split(b" ")[1:2] == [b"101"]:
            s.close()
            raise ConnectionError("websocket handshake refused: " + head.split(b"\r\n", 1)[0].decode("latin-1"))
        self.sock, self.buf, self.op, self.msg = s, bytearray(rest), None, b""

    def recv(self, timeout):
        """The next text message, or None if none came within `timeout` seconds."""
        end = time.monotonic() + timeout
        while True:
            f = parse_frame(self.buf)
            if f is None:
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.sock.settimeout(left)
                try:
                    chunk = self.sock.recv(65536)
                except socket.timeout:
                    return None
                if not chunk:
                    raise ConnectionError("websocket closed")
                self.buf += chunk
                continue
            fin, op, data, used = f
            del self.buf[:used]
            if op == 8:
                raise ConnectionError("websocket closed by ComfyUI")
            if op == 9:
                self.sock.sendall(frame(10, data))
                continue
            if op in (1, 2):
                self.op, self.msg = op, data
            elif op == 0:
                self.msg += data
            else:
                continue
            if fin and self.op == 1:
                return self.msg.decode("utf-8", "replace")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Comfy:
    def __init__(self, url, poll=5.0, log=say):
        self.url, self.poll, self.log = url.rstrip("/"), poll, log

    def request(self, path, data=None, headers=None, timeout=60):
        req = urllib.request.Request(self.url + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise ComfyError(f"ComfyUI {path.split('?')[0]}: HTTP {e.code}", e.read()) from None

    def json(self, path, payload=None, timeout=60):
        data = None if payload is None else json.dumps(payload).encode()
        headers = {"Content-Type": "application/json"} if data else None
        return json.loads(self.request(path, data, headers, timeout))

    def check(self, ckpt=CKPT):
        """Raise Unreachable when no server answers, ComfyError when it lacks the nodes or model."""
        try:
            self.json("/system_stats", timeout=5)
        except (urllib.error.URLError, OSError, ValueError) as e:
            reason = getattr(e, "reason", None) or e
            raise Unreachable(unreachable_text(self.url, reason, ckpt)) from None
        info = {n: self.json(f"/object_info/{n}", timeout=30).get(n) for n in NODES}
        missing = [n for n, v in info.items() if not v]
        if missing:
            raise ComfyError(f"this ComfyUI has no {', '.join(missing)} node: update it for Hunyuan3D-2")
        opt = info["ImageOnlyCheckpointLoader"]["input"]["required"]["ckpt_name"]
        names = opt[0] if isinstance(opt[0], list) else (opt[1] or {}).get("options", [])
        if ckpt not in names:
            near = [n for n in names if "hunyuan" in n.lower()]
            raise ComfyError(f"ComfyUI has no checkpoint {ckpt} in models/checkpoints"
                             + (f" (it has {', '.join(near)}: pass --ckpt)" if near else ""))

    def upload(self, png, name):
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                f"Content-Type: image/png\r\n\r\n").encode() + png + (
                f'\r\n--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{b}--\r\n').encode()
        r = json.loads(self.request("/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"}))
        return (r["subfolder"] + "/" if r.get("subfolder") else "") + r["name"]

    def queue(self, g, client_id):
        try:
            return self.json("/prompt", {"prompt": g, "client_id": client_id})["prompt_id"]
        except ComfyError as e:
            raise ComfyError("ComfyUI refused the graph:\n" + describe_refusal(e.body)) from None

    def history(self, pid):
        e = self.json(f"/history/{pid}").get(pid)
        if e and (e.get("status") or {}).get("completed") is not None:
            return e
        return None

    def wait(self, pid, ws, timeout):
        """The job's history entry. Events come over the websocket; without it, or when it is
        quiet for 30 s, the history is checked instead."""
        t0 = time.monotonic()
        end, stage, quarter, done = t0 + timeout, None, 0, False
        while time.monotonic() < end:
            if ws is not None and not done:
                try:
                    msg = ws.recv(min(30.0, max(0.1, end - time.monotonic())))
                except OSError as e:
                    self.log(f"  websocket lost ({e}); checking every {self.poll:g} s")
                    ws = None
                    continue
                if msg is not None:
                    try:
                        ev = json.loads(msg)
                    except ValueError:
                        continue
                    kind, data = ev.get("type"), ev.get("data") or {}
                    if data.get("prompt_id") not in (None, pid):
                        continue
                    if kind == "executing":
                        node = data.get("node")
                        if node is None:
                            done = data.get("prompt_id") == pid
                        elif node in STAGES and node != stage:
                            stage = node
                            self.log(f"  {time.monotonic() - t0:6.1f} s  {STAGES[node]}")
                    elif kind == "progress" and data.get("node") == SAMPLER and data.get("max"):
                        q = 4 * int(data.get("value", 0)) // int(data["max"])
                        if q > quarter:
                            quarter = q
                            self.log(f"  {time.monotonic() - t0:6.1f} s  step {data.get('value')}/{data['max']}")
                    elif kind in ("execution_success", "execution_error", "execution_interrupted"):
                        done = True
                    if not done:
                        continue
            elif not done:
                time.sleep(max(0.0, min(self.poll, end - time.monotonic())))
            entry = self.history(pid)
            if entry is not None:
                return entry
            if done:
                time.sleep(0.2)                  # the history is written just after the last event
        raise ComfyError(f"no result from ComfyUI after {timeout:g} s; the job may still be running there")

    def generate(self, g, timeout=1200):
        """Queue the graph and return the GLB's bytes."""
        cid = uuid.uuid4().hex
        try:
            ws = Socket(self.url, cid)
        except OSError as e:
            self.log(f"  no websocket ({e}); checking every {self.poll:g} s")
            ws = None
        try:
            pid = self.queue(g, cid)
            entry = self.wait(pid, ws, timeout)
        finally:
            if ws is not None:
                ws.close()
        if (entry.get("status") or {}).get("status_str") != "success":
            raise ComfyError(describe_error(entry))
        f = glb_of(entry)
        if f is None:
            raise ComfyError("ComfyUI finished without saving a GLB")
        q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""),
                                    "type": f.get("type", "output")})
        return self.request("/view?" + q, timeout=120)


# -- the mesh ----------------------------------------------------------------------------------

def drop_specks(m, keep=0.02):
    """(mesh, pieces dropped): only pieces (faces joined by edges) with at least `keep` of the
    largest one's faces. Labels faces instead of splitting: a noisy decode has 100k+ pieces."""
    import trimesh
    labels = trimesh.graph.connected_component_labels(m.face_adjacency, node_count=len(m.faces))
    counts = np.bincount(labels)
    good = counts >= keep * counts.max()
    if good.all():
        return m, 0
    out = m.copy()
    out.update_faces(good[labels])
    out.remove_unreferenced_vertices()
    return out, int((~good).sum())


def clean(m, keep=0.02, rebuild=0, smooth=0, faces=40000):
    """(mesh, pieces dropped). Specks go first; the rest runs at the generator's scale (largest
    side 2), which tools/creature_mesh.py's voxel sizes assume. `rebuild` is voxels across the
    largest side (0: keep the generated surface)."""
    import creature_mesh as cm
    from trimesh import smoothing
    m, dropped = drop_specks(m, keep)
    m.apply_translation(-m.bounds.mean(axis=0))
    m.apply_scale(2.0 / max(m.extents))
    if rebuild:
        pitch = 2.0 / rebuild
        occ, lo = cm.voxels(m, pitch)
        m, more = drop_specks(cm.rebuild(occ, lo, pitch, source=m), keep)
        dropped += more
    if smooth:
        smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=smooth)
    return cm.decimate(m, faces), dropped


def to_kit(m, ext=".glb"):
    """File axes to the kit's: z up, the picture's viewer toward -y (south, the game camera's
    side). y-up formats (Hunyuan's glTF puts the viewer at +z) turn as Blender's importer turns
    them; .ply and .stl are z-up already."""
    import creature_mesh as cm
    import trimesh
    if ext in Y_UP:
        return cm.to_creature(m, None)
    return trimesh.Trimesh(m.vertices.copy(), m.faces, process=False)


def to_file(vertices, ext):
    """Kit axes to the file's, so that Blender's importer brings it back to kit axes."""
    v = np.asarray(vertices)
    if ext in Y_UP:
        return np.c_[v[:, 0], v[:, 2], -v[:, 1]]
    return v.copy()


def unit(m):
    """Centred on x and y, floor at z = 0, largest side 1."""
    import creature_mesh as cm
    m = cm.ground(m)
    m.apply_scale(1.0 / max(m.extents))
    return m


def write(m, out):
    import trimesh
    out.parent.mkdir(parents=True, exist_ok=True)
    trimesh.Trimesh(to_file(m.vertices, out.suffix.lower()), m.faces, process=False).export(out)


def spec_file(out, spec=None):
    """`out` as the spec's `file:` value: relative to the spec's folder, which is the folder
    above a `meshes` folder unless --spec says otherwise."""
    out = Path(out).resolve()
    base = Path(spec).resolve().parent if spec else (out.parent.parent if out.parent.name == "meshes" else out.parent)
    try:
        return Path(os.path.relpath(out, base)).as_posix()
    except ValueError:                           # another drive
        return out.as_posix()


def spec_line(part, file, fit="width", size=1.0, paint="@metal"):
    paint = f'"{paint}"' if paint.startswith("@") else paint
    return f"- {{id: {part}, type: mesh, file: {file}, fit: {fit}, size: {size:g}, paint: {paint}}}"


def report(m, out, file, part, fit="width", size=1.0, paint="@metal", dropped=0):
    """What to tell the user once the mesh is written: faces, bounds and the spec line."""
    w, d, h = (float(x) for x in m.extents)
    k = size / max(w, d) if fit == "width" else size / h
    water = "watertight" if m.is_watertight else "not watertight"
    return "\n".join([
        f"{out}: {len(m.faces)} faces, {water}, {dropped} specks dropped",
        f"bounds in kit axes (largest side 1; the picture's front faces -y, south): "
        f"x {-w / 2:.3f}..{w / 2:.3f}  y {-d / 2:.3f}..{d / 2:.3f}  z 0..{h:.3f}",
        f"at fit: {fit}, size: {size:g}: {w * k:.2f} wide, {d * k:.2f} deep, {h * k:.2f} high (tiles)",
        "paste into the spec's parts (add on/at, and orient if it faces the wrong way):",
        "  " + spec_line(part, file, fit, size, paint),
    ])


def work_dir(out):
    out = Path(out)
    base = out.parent.parent if out.parent.name == "meshes" else out.parent
    return base / "build" / "meshes"


# -- command -----------------------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image", help="a picture of the part, or a mesh to clean again")
    p.add_argument("--out", required=True, help="the mesh to write: .glb (default for specs), .obj, .ply or .stl")
    p.add_argument("--id", help="the part id in the printed line (default: the file name)")
    p.add_argument("--crop", type=parse_crop, help="X0,Y0,X1,Y1: take the part from this region (pixels)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--resolution", type=int, default=256, help="octree resolution of the decode (256-384)")
    p.add_argument("--steps", type=int, default=20, help="sampling steps")
    p.add_argument("--faces", type=int, default=40000, help="face budget (40000 is about 1 MB of GLB)")
    p.add_argument("--keep", type=float, default=0.02, help="pieces smaller than this share of the largest go")
    p.add_argument("--rebuild", type=int, default=0, help="remake the surface from this many voxels across (0: off)")
    p.add_argument("--smooth", type=int, default=0, help="Taubin smoothing passes")
    p.add_argument("--fit", choices=("width", "height"), default="width", help="for the printed line")
    p.add_argument("--size", type=float, default=1.0, help="for the printed line, in tiles")
    p.add_argument("--paint", default="@metal", help="for the printed line")
    p.add_argument("--spec", help="the spec the line is for (default: the folder above meshes/)")
    p.add_argument("--comfy", default=os.environ.get("FA_COMFY_URL") or DEFAULT_COMFY,
                   help="ComfyUI's URL (FA_COMFY_URL; default %(default)s)")
    p.add_argument("--ckpt", default=CKPT, help="the Hunyuan3D-2 checkpoint")
    p.add_argument("--timeout", type=float, default=1200, help="seconds to wait for ComfyUI")
    p.add_argument("--segment-model", help="isnet-general-use.onnx for the cut-out (see tools/concept.py)")
    p.add_argument("--fill", type=float, default=0.85, help="share of the square the part's longer side fills")
    p.add_argument("--harden", action="store_true",
                   help="drop the half-kept haze of a weak cut-out (less debris, but may lose shape)")
    p.add_argument("--work", help="folder for the prepared picture and the raw GLB (default: build/meshes/ by the spec)")
    return p


def main(argv=None, poll=5.0):
    a = parser().parse_args(argv)
    out = Path(a.out)
    ext = out.suffix.lower()
    if ext not in MESH_OUTPUTS:
        print(f"--out must end in {', '.join(sorted(MESH_OUTPUTS))}", file=sys.stderr)
        return 2
    try:
        import trimesh  # noqa: F401
    except ImportError as e:
        print(f"{e}: pip install -r requirements-mesh.txt", file=sys.stderr)
        return 2
    import creature_mesh as cm
    src = Path(a.image)
    if not src.is_file():
        print(f"no such file: {src}", file=sys.stderr)
        return 2
    part = a.id or out.stem
    t0 = time.monotonic()
    times = []
    if src.suffix.lower() in MESH_INPUTS:
        raw = src
    else:
        comfy = Comfy(a.comfy, poll=poll)
        try:
            comfy.check(a.ckpt)
        except ComfyError as e:
            print(e, file=sys.stderr)
            return 2
        work = Path(a.work) if a.work else work_dir(out)
        work.mkdir(parents=True, exist_ok=True)
        t = time.monotonic()
        try:
            pic, how = prepare(Image.open(src), a.crop, a.fill, model=a.segment_model, hard=a.harden)
        except ValueError as e:                  # nothing left after the cut-out
            print(f"{src}: {e}", file=sys.stderr)
            return 2
        inp = work / f"{out.stem}-input.png"
        pic.save(inp)
        times.append(("cut-out", time.monotonic() - t))
        say(f"cut out by {how}: {inp}")
        if not how.startswith(("isnet", "alpha")):
            say("  check the picture: without the segmentation model the cut-out only works on plain backgrounds")
        t = time.monotonic()
        try:
            name = comfy.upload(inp.read_bytes(), f"fa_mesh_{out.stem}.png")
            say(f"Hunyuan3D-2 at {a.comfy}: seed {a.seed}, octree {a.resolution}")
            glb = comfy.generate(graph(name, a.seed, a.resolution, a.ckpt, a.steps, prefix=f"mesh/fa_{out.stem}"),
                                 a.timeout)
        except (ComfyError, OSError) as e:
            print(e, file=sys.stderr)
            return 2
        raw = work / f"{out.stem}-raw.glb"
        raw.write_bytes(glb)
        times.append(("ComfyUI", time.monotonic() - t))
        say(f"raw mesh: {raw}")
    t = time.monotonic()
    m = cm.load(str(raw))
    n0 = len(m.faces)
    m, dropped = clean(m, a.keep, a.rebuild, a.smooth, a.faces)
    m = unit(to_kit(m, raw.suffix.lower()))
    write(m, out)
    times.append(("clean and write", time.monotonic() - t))
    say(f"cleaned: {n0} -> {len(m.faces)} faces")
    say(report(m, out, spec_file(out, a.spec), part, a.fit, a.size, a.paint, dropped))
    say("timings: " + ", ".join(f"{k} {v:.1f} s" for k, v in times) + f"; total {time.monotonic() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
