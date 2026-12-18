"""Compare delivered sprite sheets with the kit's preview lighting, without a display."""
import json
import sys
import numpy as np
from PIL import Image
from stage import HERE, OLD, NEW

sys.path.insert(0, str(HERE.parent / "composter-v2"))
from compare_packed import read, pair, frame, save_gif

OUT = HERE / "preview"


if __name__ == "__main__":
    old,new = read(OLD),read(NEW)
    sequence = [pair([frame(old,t),frame(new,t)]) for t in range(48)]
    save_gif(OUT/"comparison.gif",sequence,67)
    save_gif(OUT/"working.gif",[f.crop((416,0,832,432)) for f in sequence],67)
    save_gif(OUT/"chipper.gif",[f.crop((435,56,606,222)).resize((342,332), Image.Resampling.NEAREST) for f in sequence],67)
    save_gif(OUT/"straps.gif",[f.crop((536,132,704,275)).resize((504,429), Image.Resampling.NEAREST)
                               for f in sequence[::2]],133)
    sequence[0].save(OUT/"day.png")
    sequence[0].resize((416,216),Image.Resampling.LANCZOS).save(OUT/"gameplay.png")
    pair([frame(old,0,True),frame(new,0,True)]).save(OUT/"night.png")
    pair([frame(new,0),frame(new,0,idle=True)]).save(OUT/"states.png")
    # Verify the actual moving pixels over the full two-speed cycle.
    boxes = dict(front_strap=(-13,-56,-7,-50), rear_strap=(36,-82,42,-76),
                 wood=(-109,-156,-63,-139),rim=(-146,-164,-112,-140),knives=(-104,-133,-54,-110), seam=(1,-72,40,-36), spokes=(-89,12,-64,43),
                 outlet=(52,45,85,73), steam=(23,-212,55,-184))
    rgb = np.stack([np.asarray(im)[:,416:] for im in sequence])
    diff = np.ptp(rgb,axis=0).max(axis=2)
    changed = {key:float((diff[256+t:256+b,188+l:188+r]>8).mean()) for key,(l,t,r,b) in boxes.items()}
    assert min(changed.values()) > .01, changed
    assert np.array_equal(rgb[0],np.asarray(frame(new,48)))
    print(changed)
    (OUT/"motion.json").write_text(json.dumps(changed,indent=2))
