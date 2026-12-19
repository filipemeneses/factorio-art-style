"""Design, render and review a building with a local Gemma 4 vision model."""
import argparse
import base64
import http.client
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image
import yaml

ROOT = Path(__file__).resolve().parents[1]
PEERS = ("assembling-machine-2", "chemical-plant", "oil-refinery", "electric-furnace", "centrifuge")
PARTS = {"plinth", "housing", "tank", "hopper", "chimney", "pressure_vessel", "pipe",
         "lamp", "fan", "gears", "ladder", "cylinder", "worklight", "steam"}


def picture(path, frame=0):
    with Image.open(path) as im:
        im.seek(frame)
        im.thumbnail((640, 640))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": url}}


def ask(args, prompt, images=()):
    content = [{"type": "text", "text": prompt}]
    content.extend(images)
    body = {"model": args.model, "messages": [{"role": "user", "content": content}],
            "temperature": 0.35, "max_tokens": 4096, "stream": True}
    headers = {"Content-Type": "application/json"}
    if os.getenv("LM_API_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["LM_API_TOKEN"]
    conn = http.client.HTTPConnection("127.0.0.1", args.port, timeout=1800)
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(body), headers)
        response = conn.getresponse()
        if response.status != 200:
            data = response.read().decode()
            raise RuntimeError(f"LM Studio HTTP {response.status}: {data[:800]}")
        chunks = []
        for line in response:
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if payload == b"[DONE]":
                break
            event = json.loads(payload)
            if "error" in event:
                raise RuntimeError(f"LM Studio: {event['error']}")
            for choice in event.get("choices", []):
                if choice.get("finish_reason") == "length":
                    raise RuntimeError("Gemma hit the response limit. Try disabling thinking in LM Studio "
                                       "or loading a larger context. Saved files are preserved.")
                chunk = choice.get("delta", {}).get("content")
                if chunk:
                    chunks.append(chunk)
                    if len(chunks) % 200 == 0:
                        print(f"Received {len(chunks)} chunks from Gemma", flush=True)
        if not chunks:
            raise RuntimeError("LM Studio returned no text. Check the model and context length.")
        return "".join(chunks).strip()
    except OSError as exc:
        raise RuntimeError(f"Check LM Studio server on port {args.port}: {exc}") from exc
    finally:
        conn.close()


def instructions(args):
    docs = (ROOT / "docs/SPEC.md").read_text(encoding="utf-8")
    peers = json.loads((ROOT / "docs/peers.json").read_text(encoding="utf-8"))["peers"]
    reference = []
    for name in PEERS:
        metrics = peers[name]["metrics"]
        reference.append(f"{name} {metrics['value_mean']:.2f}/{metrics['chroma']:.1f}")
    rows = [" ".join(line.split("|")[1:3]).replace("`", "") for line in docs.splitlines() if line.startswith("| `")
            and line.split("`")[1] in PARTS]
    return f"""Design an original Factorio building. Brief: {args.brief}
Return only one JSON object. Required shape (replace example values):
{{"tiles":[3,3],"keywords":["heavy","worn","hot"],"peer":"assembling-machine-2",
"palette":{{"paint":"green","light":"cream","accent":"red","frame":"iron"}},
"parts":[{{"id":"body","type":"housing","at":[0,0],"size":[2.6,3.6,1.2],"mask":true}},
{{"id":"rotor","type":"fan","on":"body.top","radius":0.6,"turns":1}},
{{"id":"light","type":"lamp","on":"body.south","at":[0.8,0.7]}}]}}
Choose a comparison peer by name. Vanilla mean brightness/chroma: {', '.join(reference)}.
Use 2 to 7 whole tiles per axis. South-facing, layout tiles, loop 32. Centre at [0,0].
Ground at [east,north] in tiles. Sizes, heights and mounted offsets in metres.
1 tile = 1 metre east and 1.41 metres north. Mount only on earlier IDs using
ID.top or ID.south (wall offsets [right,height]). Pipe path is a list of [east,north,height].
Fill footprint with distinct, connected masses. Make function legible, avoid overlaps.
Use 8-18 parts, a tinted housing, visible motion (roof fan or south gears), status lamp,
pipes and secondary details. Use only these materials: green blue red cream iron steel
copper brass pipe concrete hazard. Use only these part types and documented parameters:
""" + "\n".join(rows)


def bounded(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"extends", "file", "mesh", "path_file", "playback", "include"}:
                raise ValueError(f"Unsupported key {key}")
            bounded(item)
    elif isinstance(value, list):
        for item in value:
            bounded(item)
    elif isinstance(value, (float, int)):
        if not math.isfinite(value) or abs(value) > 360:
            raise ValueError("Numeric value outside design limits")


def design(raw, name):
    obj = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I))
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    tiles, parts = obj.get("tiles"), obj.get("parts")
    if not isinstance(tiles, list) or len(tiles) != 2 or not all(type(t) is int and 2 <= t <= 7 for t in tiles):
        raise ValueError("Expected tiles [width, depth] from 2 to 7")
    if not isinstance(parts, list) or not 1 <= len(parts) <= 32:
        raise ValueError("Expected a list of up to 32 parts")
    ids = set()
    for p in parts:
        if not isinstance(p, dict) or not isinstance(p.get("type"), str) or p["type"] not in PARTS:
            raise ValueError(f"Unsupported part {p}")
        key = p.get("id")
        if not isinstance(key, str) or not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]*", key) or key in ids:
            raise ValueError(f"Invalid or duplicate part ID {key}")
        mount = p.get("on", "ground")
        if mount != "ground" and str(mount).split(".")[0] not in ids:
            raise ValueError(f"Unknown or forward mount {mount}")
        ids.add(key)
    if not {"fan", "gears"} & {p["type"] for p in parts}:
        raise ValueError("Include a moving fan or gears")
    if obj.get("peer") not in PEERS or not isinstance(obj.get("palette"), dict):
        raise ValueError("Use a listed peer and a palette object")
    bounded(obj)
    spec = dict(name=name, kind="building", tiles=tiles, layout="tiles", loop=32,
                keywords=obj.get("keywords", []), palette=obj["palette"], parts=parts)
    return spec, obj["peer"]


def run(folder, label, tool, *args):
    log = folder / (label + ".log")
    print(f"{label} -> {log}", flush=True)
    with log.open("wb") as out:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / tool), *args],
                                cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if result.returncode:
        tail = log.read_text(encoding="utf-8", errors="replace")[-1500:]
        if tool != "kit.py" or "not found" in tail:
            raise RuntimeError(f"{label} failed. See {log}\n{tail}")
        raise ValueError(f"{label} failed:\n{tail}")


def review(args, folder, stage, focus, images):
    print(f"Gemma reviewing {stage}", flush=True)
    prompt = f"""Review this Factorio building for the brief: {args.brief}
Stage: {stage}. {focus}
Begin with PASS if usable or REVISE for a clear actionable defect. Explain the evidence
and any important changes in under 100 words. No markdown."""
    result = ask(args, prompt, images)
    (folder / f"{stage}.txt").write_text(result, encoding="utf-8")
    print(result, flush=True)
    if re.match(r"^\W*REVISE\b", result, re.I):
        raise ValueError(f"{stage} review: {result}")
    if not re.match(r"^\W*PASS\b", result, re.I):
        raise RuntimeError(f"Unclear {stage} verdict. See {folder}")


def pipeline(args, folder, spec, peer):
    if args.until == "spec":
        return
    look = folder / "build" / f"{args.name}-look.png"
    for stage, flags, focus in [
        ("blockout", ["--blockout"], "Grey model only. Check silhouette, balance and functional layout."),
        ("look", [], "Check materials, contrast, visual hierarchy and readability at game scale."),
    ]:
        run(folder, stage, "kit.py", "look", spec, *flags)
        saved = folder / f"{stage}.png"
        saved.write_bytes(look.read_bytes())
        review(args, folder, stage, focus, [picture(saved)])
        if args.until == stage:
            return

    mod = folder / args.name
    run(folder, "pack", "kit.py", "all", spec, "--mod", mod)
    if args.until == "mod":
        return
    game, score = folder / "ingame", folder / "score"
    run(folder, "lint", "lint.py", mod, "--out", folder / "lint")
    run(folder, "game", "ingame_shot.py", mod, "--compare", peer, "--out", game)
    run(folder, "score", "score.py", spec, "--mod", mod, "--out", score)
    report = (game / "report.md").read_text(encoding="utf-8")
    if not re.search(r"\| subject \| [^|]+ \| working \|", report):
        raise RuntimeError(f"Subject not working. Check {game / 'report.md'}")
    with Image.open(game / "anim.gif") as anim:
        frame = anim.n_frames // 3
    review(args, folder, "game", f"Day, night and animation sample beside {peer}. "
           f"Check placement, detail, shadows and light.\n{report[:1500]}",
           [picture(game / "day.png"), picture(game / "night.png"), picture(game / "anim.gif", frame)])
    card = (score / "scorecard.md").read_text(encoding="utf-8")
    lint = (folder / "lint/lint.md").read_text(encoding="utf-8")
    review(args, folder, "audit", "Sprite and diagnostic overlays. Explain remaining flags."
           f"\n{card[:2600]}\n{lint[:600]}",
           [picture(score / f"{args.name}-scored.png"), picture(score / "where.png")])


def create(args):
    base = ROOT / "examples" / args.name
    base.mkdir(parents=True, exist_ok=False)
    (base / "brief.txt").write_text(args.brief, encoding="utf-8")
    prompt = instructions(args)
    feedback = ""
    for n in range(1, args.attempts + 1):
        folder = base / f"attempt-{n}"
        folder.mkdir()
        print(f"Designing {folder} using {args.model}", flush=True)
        raw = ""
        try:
            raw = ask(args, prompt + feedback)
            (folder / "response.txt").write_text(raw, encoding="utf-8")
            obj, peer = design(raw, args.name)
            spec = folder / f"{args.name}.yaml"
            spec.write_text(yaml.safe_dump(obj, sort_keys=False), encoding="utf-8")
            pipeline(args, folder, spec, peer)
            print(f"Completed through {args.until}: {spec}")
            return
        except ValueError as exc:
            print(f"Attempt {n}: {exc}", flush=True)
            (folder / "issue.txt").write_text(str(exc), encoding="utf-8")
            feedback = f"\nPrevious design: {raw[:2500]}\nFix: {str(exc)[-800:]}\nReturn complete JSON."
    raise RuntimeError(f"No accepted result after {args.attempts} attempts. See {base}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="new lowercase slug, e.g. fa-ore-dryer")
    parser.add_argument("brief")
    parser.add_argument("--model", default="google/gemma-4-12b")
    parser.add_argument("--port", type=int, default=1234)
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--until", choices=["spec", "blockout", "look", "mod", "audit"], default="audit")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9]+)*", args.name) or args.attempts < 1:
        parser.error("Use a lowercase slug and at least one attempt")
    if "gemma-4" not in args.model.lower():
        parser.error("Choose a Gemma 4 model identifier")
    try:
        create(args)
    except (RuntimeError, OSError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
