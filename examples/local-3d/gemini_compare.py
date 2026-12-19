"""Try a Gemini image model on the same prompt the local chain used, then let a Gemini vision model
judge the pictures as sources for single-image 3D reconstruction.
usage: gemini_compare.py PROMPT.txt LOCAL.png OUT.png [IMAGE_MODEL]   (needs GEMINI_API_KEY)"""
import base64, io, json, os, sys, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
from PIL import Image
from paintover import call_gemini
prompt, local, out = open(sys.argv[1]).read().strip(), sys.argv[2], sys.argv[3]
model = sys.argv[4] if len(sys.argv) > 4 else "gemini-3.1-flash-image"
key = os.environ["GEMINI_API_KEY"]
imgs = [("local (Flux 2 klein 4B)", Image.open(local).convert("RGB"))]
try:
    im, usage = call_gemini(model, prompt, [], key, retries=1)
    im.save(out); imgs.append((f"Gemini ({model})", im)); print("generated", out, im.size)
except Exception as e:
    print("image generation failed:", str(e)[:300])
def judge(model="gemini-3.5-flash"):
    parts = [{"text": "These are candidate pictures of the same object, meant as the single input to an image-to-3D reconstruction model "
              "whose mesh will be used as a game prop. Rate each 1-10 as a 3D source (clear silhouette, no occlusion, no background clutter, "
              "readable chunky forms, consistent perspective) and say which wins and why, in 6 lines or fewer."}]
    for name, im in imgs:
        buf = io.BytesIO(); im.resize((768, 768)).save(buf, "PNG")
        parts += [{"text": f"Picture: {name}"}, {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}}]
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        json.dumps({"contents": [{"role": "user", "parts": parts}]}).encode(), {"x-goog-api-key": key, "Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=120))
    return " ".join(p.get("text", "") for c in r["candidates"] for p in c["content"]["parts"])
try:
    print(judge())
except Exception as e:
    print("vision call failed:", str(e)[:300])
