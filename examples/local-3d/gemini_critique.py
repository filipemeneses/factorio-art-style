"""Ask a Gemini vision model how faithfully a kit render keeps the source pictures it came from.
usage: gemini_critique.py RENDER.png SOURCE.png [SOURCE.png ...]   (needs GEMINI_API_KEY)"""
import base64, io, json, os, sys, urllib.request
from PIL import Image
key = os.environ["GEMINI_API_KEY"]; render, sources = sys.argv[1], sys.argv[2:]
def part(path, label):
    buf = io.BytesIO(); Image.open(path).convert("RGB").resize((640, int(640 * Image.open(path).height / Image.open(path).width))).save(buf, "PNG")
    return [{"text": label}, {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}}]
parts = [{"text": "A game-art pipeline made a 3D prop from the SOURCE pictures and rendered it in an isometric game style (the RENDER). "
          "In at most 8 lines: what did the render keep, what did it lose or distort (shape, proportions, colour, material), "
          "and the two changes that would help most."}]
for i, s in enumerate(sources): parts += part(s, f"SOURCE {i+1}")
parts += part(render, "RENDER")
req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",
    json.dumps({"contents": [{"role": "user", "parts": parts}]}).encode(), {"x-goog-api-key": key, "Content-Type": "application/json"})
r = json.load(urllib.request.urlopen(req, timeout=120))
print(" ".join(p.get("text", "") for c in r["candidates"] for p in c["content"]["parts"]))
