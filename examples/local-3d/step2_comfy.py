import json, urllib.request, sys, time, random
prompt = open(sys.argv[1]).read().strip(); tag = sys.argv[2]; seed = int(sys.argv[3]) if len(sys.argv)>3 else 7
W=H=1024
g = {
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
 "12":{"class_type":"SaveImage","inputs":{"images":["11",0],"filename_prefix":f"fa_{tag}_img"}},
 "13":{"class_type":"RemBGSession+","inputs":{"model":"isnet-general-use: general purpose","providers":"CPU"}},
 "14":{"class_type":"ImageRemoveBackground+","inputs":{"rembg_session":["13",0],"image":["11",0]}},
 "15":{"class_type":"SaveImage","inputs":{"images":["14",0],"filename_prefix":f"fa_{tag}_cut"}},
 "16":{"class_type":"TripoSRModelLoader","inputs":{"model":"tripoSR.ckpt","chunk_size":8192}},
 "17":{"class_type":"TripoSRSampler","inputs":{"model":["16",0],"reference_image":["11",0],"geometry_resolution":256,"threshold":25.0,"reference_mask":["14",1]}},
 "18":{"class_type":"TripoSRViewer","inputs":{"mesh":["17",0]}},
}
api="http://localhost:8199"
r=json.load(urllib.request.urlopen(urllib.request.Request(api+"/prompt",json.dumps({"prompt":g}).encode(),{"Content-Type":"application/json"})))
pid=r["prompt_id"]; print("queued",pid,flush=True)
t=time.time()
while True:
    h=json.load(urllib.request.urlopen(f"{api}/history/{pid}"))
    if pid in h and h[pid].get("status",{}).get("completed") is not None:
        st=h[pid]["status"]; print(st.get("status_str"), round(time.time()-t),"s"); 
        if st.get("status_str")!="success": print(json.dumps(st)[:1500])
        print(json.dumps({k:v.get("images") or v.get("mesh") for k,v in h[pid]["outputs"].items()}))
        break
    time.sleep(3)
