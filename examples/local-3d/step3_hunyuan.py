import json, urllib.request, sys, time
img = sys.argv[1]; tag = sys.argv[2]; res = int(sys.argv[3]) if len(sys.argv)>3 else 256; seed=int(sys.argv[4]) if len(sys.argv)>4 else 1
g = {
 "1":{"class_type":"ImageOnlyCheckpointLoader","inputs":{"ckpt_name":"hunyuan3d-dit-v2_fp16.safetensors"}},
 "2":{"class_type":"LoadImage","inputs":{"image":img}},
 "3":{"class_type":"CLIPVisionEncode","inputs":{"clip_vision":["1",1],"image":["2",0],"crop":"none"}},
 "4":{"class_type":"Hunyuan3Dv2Conditioning","inputs":{"clip_vision_output":["3",0]}},
 "5":{"class_type":"ModelSamplingAuraFlow","inputs":{"model":["1",0],"shift":1.0}},
 "6":{"class_type":"EmptyLatentHunyuan3Dv2","inputs":{"resolution":3072,"batch_size":1}},
 "7":{"class_type":"KSampler","inputs":{"model":["5",0],"positive":["4",0],"negative":["4",1],"latent_image":["6",0],"seed":seed,"steps":20,"cfg":5.0,"sampler_name":"euler","scheduler":"normal","denoise":1.0}},
 "8":{"class_type":"VAEDecodeHunyuan3D","inputs":{"samples":["7",0],"vae":["1",2],"num_chunks":8000,"octree_resolution":res}},
 "9":{"class_type":"VoxelToMesh","inputs":{"voxel":["8",0],"algorithm":"surface net","threshold":0.6}},
 "10":{"class_type":"SaveGLB","inputs":{"mesh":["9",0],"filename_prefix":f"mesh/fa_{tag}"}},
}
api="http://localhost:8199"
pid=json.load(urllib.request.urlopen(urllib.request.Request(api+"/prompt",json.dumps({"prompt":g}).encode(),{"Content-Type":"application/json"})))["prompt_id"]
t=time.time()
while True:
    h=json.load(urllib.request.urlopen(f"{api}/history/{pid}"))
    if pid in h and h[pid].get("status",{}).get("completed") is not None:
        st=h[pid]["status"]; print(st.get("status_str"), round(time.time()-t),"s")
        if st.get("status_str")!="success": print(json.dumps(st)[-1200:])
        print(json.dumps({k:v for k,v in h[pid]["outputs"].items()})[:400]); break
    time.sleep(4)
