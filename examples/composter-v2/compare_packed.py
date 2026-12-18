"""Compare delivered sprite sheets with the kit's preview lighting, without a display."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from baseline import HERE, SOURCE
from package_mod import MOD

sys.path.insert(0, str(HERE.parents[1] / "tools"))
from spritesheet import composite, save_gif

OUT = HERE / "preview"
KINDS = dict(base="main", mask="mask", anim="main", shadow="shadow", working="main", vapor="main", glow="glow")
SIZE = (576, 704)
CENTER = (352, 288)


def read(mod):
    layers = {}
    folder = mod / "graphics/entity/fa-composter"
    for key in KINDS:
        file = folder / ("fa-composter-" + key + ".png")
        if key == "working" and mod == SOURCE:
            continue
        meta = file.with_suffix(".lua").read_text()
        w,h = (int(re.search(k+r"\s*=\s*(\d+)",meta)[1]) for k in ("width","height"))
        x,y = map(float,re.search(r"by_pixel\(\s*([-.\d]+),\s*([-.\d]+)",meta).groups())
        left,top = round(CENTER[0]+2*x-w/2), round(CENTER[1]+2*y-h/2)
        with Image.open(file) as sheet:
            pixels = np.asarray(sheet.convert("RGBA"))
        layers[key] = (left,top,w,h,pixels)
    return layers


def frame(layers, tick, night=False, idle=False):
    frames = {}
    for name,(x,y,w,h,sheet) in layers.items():
        if idle and name in ("working","vapor","glow"):
            continue
        index = (tick//2 if name=="anim" else tick) if not idle else 0
        count = (sheet.shape[1]//w)*(sheet.shape[0]//h)
        row,col = divmod(index%count,sheet.shape[1]//w)
        canvas = np.zeros((*SIZE,4),np.float32)
        canvas[y:y+h,x:x+w] = sheet[row*h:(row+1)*h,col*w:(col+1)*w]/255
        frames[name] = [canvas]
    rgb = composite(frames,list(frames),KINDS,0,SIZE,night)
    return Image.fromarray((rgb*255).astype(np.uint8)).crop((164,32,580,464))


def pair(images):
    result = Image.new("RGB",(832,432))
    for i,im in enumerate(images):
        result.paste(im,(416*i,0))
    return result


if __name__ == "__main__":
    old,new = read(SOURCE),read(MOD)
    sequence = [pair([frame(old,t),frame(new,t)]) for t in range(48)]
    save_gif(OUT/"comparison.gif",sequence,67)
    sequence[0].save(OUT/"day.png")
    sequence[0].resize((416,216),Image.Resampling.LANCZOS).save(OUT/"gameplay.png")
    pair([frame(old,0,True),frame(new,0,True)]).save(OUT/"night.png")
    pair([frame(new,0),frame(new,0,idle=True)]).save(OUT/"states.png")
    # Verify the actual moving pixels over the full two-speed cycle.
    boxes = dict(knives=(-104,-133,-54,-110), seam=(1,-72,40,-36), spokes=(-89,12,-64,43),
                 outlet=(52,45,85,73), steam=(23,-212,55,-184))
    rgb = np.stack([np.asarray(im)[:,416:] for im in sequence])
    diff = np.ptp(rgb,axis=0).max(axis=2)
    changed = {key:float((diff[256+t:256+b,188+l:188+r]>8).mean()) for key,(l,t,r,b) in boxes.items()}
    assert min(changed.values()) > .01, changed
    assert np.array_equal(rgb[0],np.asarray(frame(new,48)))
    print(changed)
    (OUT/"motion.json").write_text(json.dumps(changed,indent=2))
