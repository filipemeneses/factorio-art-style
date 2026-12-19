"""Cut the subject out of a generated picture (rembg) and put it on white, the input Hunyuan3D likes.
usage: whiteout.py IN.png OUT.png"""
import sys
from PIL import Image
from rembg import new_session, remove
im = Image.open(sys.argv[1]).convert("RGB")
cut = remove(im, session=new_session("isnet-general-use")).convert("RGBA")
bg = Image.new("RGBA", cut.size, (255, 255, 255, 255)); bg.alpha_composite(cut)
bg.convert("RGB").save(sys.argv[2]); print("alpha coverage", round(sum(1 for a in cut.getchannel("A").getdata() if a > 127) / (cut.width * cut.height), 3))
