import json, urllib.request, sys
brief = sys.argv[1]
sys_p = ("You write image prompts for a text-to-image model whose output will be fed to a single-image 3D reconstruction model. "
 "Reply with ONE prompt, max 70 words, no preamble. Always: a single isolated object, three-quarter view from slightly above, "
 "centered, entire object in frame, plain flat light grey background, soft even lighting, no cast shadow, no text, no people. "
 "Style: weathered riveted industrial machinery in steel and rust, chunky readable shapes, like a retro factory-game prop.")
body = {"model":"gemma4:12b","stream":False,"keep_alive":0,"think":False,
 "messages":[{"role":"system","content":sys_p},{"role":"user","content":brief}],"options":{"temperature":0.7,"num_predict":200}}
r = urllib.request.urlopen(urllib.request.Request("http://localhost:11434/api/chat", json.dumps(body).encode(), {"Content-Type":"application/json"}), timeout=300)
print(json.load(r)["message"]["content"].strip())
