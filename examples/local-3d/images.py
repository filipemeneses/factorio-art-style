"""Flux 2 klein 4B text-to-image through a running ComfyUI (port 8199): several seeds, one batch each.
usage: images.py PROMPT.txt TAG SEED [SEED ...]  -> ComfyUI output/fa_TAG_sSEED_*.png"""
import json, sys, time, urllib.request
prompt = open(sys.argv[1]).read().strip(); tag = sys.argv[2]; seeds = [int(s) for s in sys.argv[3:]]
W = H = 1024; api = "http://localhost:8199"
def graph(seed):
    return {
     "1":{"class_type":"UNETLoader","inputs":{"unet_name":"flux-2-klein-4b-fp8.safetensors","weight_dtype":"default"}},
     "2":{"class_type":"CLIPLoader","inputs":{"clip_name":"qwen_3_4b.safetensors","type":"flux2","device":"default"}},
     "3":{"class_type":"VAELoader","inputs":{"vae_name":"flux2-vae.safetensors"}},
     "4":{"class_type":"CLIPTextEncode","inputs":{"text":prompt,"clip":["2",0]}},
     "5":{"class_type":"EmptyFlux2LatentImage","inputs":{"width":W,"height":H,"batch_size":1}},
     "6":{"class_type":"Flux2Scheduler","inputs":{"steps":4,"width":W,"height":H}},
     "7":{"class_type":"KSamplerSelect","inputs":{"sampler_name":"euler"}},
     "8":{"class_type":"RandomNoise","inputs":{"noise_seed":seed}},
     "9":{"class_type":"CFGGuider","inputs":{"model":["1",0],"positive":["4",0],"negative":["4",0],"cfg":1.0}},
     "10":{"class_type":"SamplerCustomAdvanced","inputs":{"noise":["8",0],"guider":["9",0],"sampler":["7",0],"sigmas":["6",0],"latent_image":["5",0]}},
     "11":{"class_type":"VAEDecode","inputs":{"samples":["10",0],"vae":["3",0]}},
     "12":{"class_type":"SaveImage","inputs":{"images":["11",0],"filename_prefix":f"fa_{tag}_s{seed}"}}}
for s in seeds:
    pid = json.load(urllib.request.urlopen(urllib.request.Request(api+"/prompt", json.dumps({"prompt":graph(s)}).encode(), {"Content-Type":"application/json"})))["prompt_id"]
    while True:
        h = json.load(urllib.request.urlopen(f"{api}/history/{pid}"))
        if pid in h and h[pid].get("status",{}).get("completed") is not None:
            print(s, h[pid]["status"]["status_str"]); break
        time.sleep(2)
