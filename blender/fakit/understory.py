"""Low vegetation for wet ledges. Fronds move around fixed roots."""
from math import cos, sin, pi, tau
import random

import bpy

from .living import motion, pigment
from .wetlands import mesh, mottled


def fern(b, p):
    rng = random.Random(p.get("seed", 1))
    size = p.get("radius", .37)
    count = p.get("fronds", 10)
    shape = p.get("leaf", "divided")
    if shape not in {"strap", "divided"}:
        raise ValueError("leaf must be strap or divided")
    if size <= 0 or count < 3:
        raise ValueError("fern needs a positive radius and at least three fronds")
    colors = [pigment("FA_Bracken"+str(i), rgb, .57) for i, rgb in enumerate([
        (.015,.039,.008), (.047,.095,.008), (.097,.177,.022),
        (.196,.275,.044), (.31,.355,.078), (.194,.105,.02)])]
    b.lump("crown", (.61*size,.57*size,.22*size), (0,0,.02), colors[0])
    motions = []
    for i in range(count):
        pivot = b.empty("rhizome")
        angle = i*2.4+rng.uniform(-.23,.23)
        phase = rng.uniform(-.85,.85)+angle*.19
        radial = size*rng.uniform(.76,1.05)
        lift = rng.uniform(.29,.86)
        if i % 4 == 1:
            radial *= .64
            lift += .53
        dx,dy = cos(angle), sin(angle)

        def spine(t):
            r = radial*t**1.29
            return (r*dx,r*dy,.03+size*(lift*t+.42*sin(pi*t)-.29*t*t))

        b.curve("rachis",[spine(k/10) for k in range(11)],size*.012,colors[2],pivot)
        verts, faces, tints = [], [], []
        # A raised midrib and folded lamina keep a clear profile at 32 px/tile.
        if shape == "strap":
            shade = rng.choice([1,1,2,2,3])
            for j in range(11):
                t = j/10
                x,y,z = spine(t)
                half = size*(.008+.123*sin(pi*t)**.74)
                for side in (-1,0,1):
                    verts.append((x-side*half*dy,y+side*half*dx,z-abs(side)*.54*half))
                if j:
                    first = (j-1)*3
                    for k in range(2):
                        a = first+k
                        faces.append((a,a+3,a+4,a+1))
                        tints.append(min(4, shade+k-int(j<4)))
        for j in range(9 if shape == "divided" else 0):
            for side in (-1,1):
                t = .13+j*.098+side*.013
                base = spine(t)
                tip = spine(t+.105)
                span = size*(.057+.142*sin(pi*t))*(1-.36*t)
                shade = rng.choice([1,1,2]) + int(t>.55)
                if i == 0 and j < 3:
                    shade = 5
                start = len(verts)
                for u,v,h in [(0,0,0),(.38,-1,0),(.56,0,.047),(.38,1,0),(1,0,-.014)]:
                    f = size*v*.067
                    w = side*u*span
                    verts.append((base[0]+u*(tip[0]-base[0])-dy*w+dx*f,
                                  base[1]+u*(tip[1]-base[1])+dx*w+dy*f,
                                  base[2]+u*(tip[2]-base[2])+size*h))
                for k,tri in enumerate([(0,1,2),(0,2,3),(1,4,2),(2,4,3)]):
                    face = tuple(start+v for v in tri)
                    faces.append(face if side == 1 else face[::-1])
                    tints.append(min(5,shade+k%2))
        leaves = mesh(b,"pinnae",verts,faces,colors[0],pivot)
        if not b.blockout:
            for color in colors[1:]:
                leaves.data.materials.append(bpy.data.materials[color])
            leaves.data.polygons.foreach_set("material_index", tints)

        def breeze(t,phase=phase):
            a = tau*t+phase
            return (0,0,0), (.042*cos(a),.082*sin(a)+.013*sin(2*a),.017*sin(a))
        motions.append(motion(pivot,breeze))
    return {"motions": motions}


def moss(b, p):
    """Broken mats along a joint, thickest around a seeded damp centre."""
    rng = random.Random(p.get("seed",1))
    w,d = p["size"]
    if min(w,d) <= 0:
        raise ValueError("moss needs positive width and depth")
    mat = mottled("FA_Cushion",[(.015,.032,.006),(.083,.114,.013),(.232,.233,.042)],25,.94)
    for j in range(max(6,round(w*23))):
        u = rng.uniform(-.5,.5)
        k = (1-.94*abs(u))*rng.uniform(.58,1.24)
        x,y = u*w,rng.uniform(-.27,.27)*d
        b.lump("tuft",(min(w,.26)*k,d*k,.088*k),(x,y,.022*k),mat,seed=j)
