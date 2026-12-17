"""Weathered municipal infrastructure and growth on exposed ledges."""
from math import cos, sin, tau, pi
import random

import bpy

from .living import pigment, motion
from .wetlands import mesh, mottled


def worklight(b, p):
    """Guarded service lamp on a short arm. Bake spill separately from daylight."""
    h = p.get("height", .44)
    reach = p.get("reach", .18)
    power = p.get("watts", 1.2)
    if h < .24 or reach < .1 or power <= 0:
        raise ValueError("worklight needs height >= .24, reach >= .1 and positive watts")
    rgb = {"amber": (1,.385,.094), "warm": (1,.634,.31), "cool": (.21,.65,1)}.get(p.get("color","amber"))
    if rgb is None:
        raise ValueError("worklight color must be amber, warm or cool")
    b.cyl("shoe", .09, .06, (0,0,.03), "iron", verts=8)
    b.curve("arm", [(0,0,0),(0,0,h-.07),(0,-.055,h),(0,-reach,h)], .027, "iron")
    b.cyl("shade", .126,.071,(0,-reach,h-.04),"steel",r2=.069)
    b.cyl("diffuser",.074,.108,(0,-reach,h-.126),"cream")
    b.torus("guard",.078,.011,(0,-reach,h-.176),"brass")
    for i in range(4):
        a = tau*i/4
        b.cyl("wire",.009,.11,(.079*cos(a),-reach+.079*sin(a),h-.126),"iron",verts=6)
    lamp = bpy.data.lights.new(b.part_id, 'POINT')
    lamp.energy, lamp.color, lamp.shadow_soft_size = power, rgb, .115
    light = b.add("spill",lamp,loc=(0,-reach-.065,h-.218))
    return {"lights": [light]}


def pressure_vessel(b, p):
    """Turn a dished-head vessel and run clamping ribs along its shoulders."""
    r, h = p["radius"], p["height"]
    if min(r, h) <= 0:
        raise ValueError("pressure vessel needs positive dimensions")
    profile = [(.57, 0), (.57, .08), (.8, .13), (.94, .20), (1, .31),
               (1, .59), (.98, .67), (.90, .74), (.75, .81), (.44, .89), (.40, .94)]
    n = 48
    verts = [(r*u*cos(i*tau/n), r*u*sin(i*tau/n), h*z)
             for u, z in profile for i in range(n)]
    faces = [(k+i, k+(i+1)%n, k+n+(i+1)%n, k+n+i)
             for k in range(0, len(verts)-n, n) for i in range(n)]
    mesh(b, "shell", verts, faces, p.get("paint", "pipe"))
    for i in range(8):
        a = tau*(i+.5)/8
        pts = [((r*u+.012)*cos(a), (r*u+.012)*sin(a), h*z) for u,z in profile[1:]]
        b.curve("clamp", pts, .031, "iron")
        for u,z in ((1,.34),(.46,.9)):
            b.cyl("nut", .041, .069, (r*u*cos(a),r*u*sin(a),h*z), "bare_steel", verts=6)
    for u,z,t in ((.78,.049,.094),(1.046,.32,.07),(1.03,.613,.038),(.52,.917,.073),(.46,.973,.054)):
        b.cyl("band", r*u, h*t, (0,0,h*z), "iron" if z != .613 else "copper", verts=n)
        b.torus("bead", r*u, .015, (0,0,h*(z+t*.44)), "steel")
    b.cyl("neck", .35*r, h, (0,0,h/2), "steel")
    for i in range(12):
        a = tau*i/12
        b.cyl("stud", .023, .038, (.405*r*cos(a),.405*r*sin(a),h), "bare_steel", verts=6)
    # Recessed inspection port, with a pointer against an enamel dial.
    s = r*.25
    z = h*.49
    b.cyl("boss", s*1.26, .17, (0,-r,z), "steel", axis="y")
    b.cyl("enamel", s, .037, (0,-r-.09,z), "cream", axis="y")
    b.torus("rim", s, .028, (0,-r-.115,z), "brass", axis="y")
    b.box("needle", (.021,.02,s), (.026,-r-.12,z+s*.3), "red", rot=(0,.51,0))
    return {"body": ((-r,-r,0),(r,r,h))}


def handwheel(b,p):
    r = p.get("radius", .18)
    h = p.get("height", .28)
    b.cyl("valve", r*.48, h*.5, (0,0,h*.25), "iron", verts=8)
    b.cyl("stem", .033, h, (0,0,h/2), "brass")
    shade = p.get("paint", "red")
    b.torus("wheel", r, .024, (0,0,h), shade)
    for a in (0, pi/2):
        b.box("spoke", (2*r,.029,.032), (0,0,h), shade, rot=(0,0,a))
    b.cyl("nut", .046, .06, (0,0,h), "bare_steel", verts=6)


def catwalk(b, p):
    """Draining bar grate, toe plates and wraparound rails."""
    w,d = p["size"]
    if min(w,d) < .4:
        raise ValueError("catwalk must be at least .4 m across")
    for s in (-1,1):
        b.box("rim", (w,.065,.12), (0,s*(d-.065)/2,.06), "iron")
        b.box("joist", (.07,d,.127), (s*(w-.07)/2,0,.06), "steel")
    n = round(w/.072)
    for i in range(n):
        b.box("slat", (.031,d-.08,.049), ((i+.5)*w/n-w/2,0,.09), "iron", bevel=.004)
    for i in range(6):
        b.box("cross", (w-.07,.045,.055), (0,(i+.5)*d/6-d/2,.044), "steel")
    for edge in p.get("rails", ["south","east"]):
        dx,dy = {"south": (0,-1), "east": (1,0), "north": (0,1), "west": (-1,0)}[edge]
        length = (w if dy else d)-.08
        n = max(2,round(length/.46))
        x,y = dx*(w/2-.04),dy*(d/2-.04)
        for i in range(n+1):
            t = length*(i/n-.5)
            b.cyl("post", .017,.49,(x+dy*t,y+dx*t,.345),"iron",verts=10)
        for z in (.32,.58):
            b.aligned_cyl("rail", .019,length,(x,y,z),(dy,dx,0),"copper",verts=12)
    return {"body": ((-w/2,-d/2,0),(w/2,d/2,.12))}


def sight_pipe(b,p):
    """A straight run with a glass strip and two bolted flanges. Axis is local Y."""
    r, length = p.get("radius", .21), p.get("length", 1)
    if length < .5 or r <= 0:
        raise ValueError("sight pipe needs positive radius and length >= .5")
    b.cyl("shell",r,length,(0,0,r),p.get("paint","pipe"),axis="y",verts=40)
    color = p.get("fluid","clear")
    rgb = {"clear": (.046,.181,.212), "raw": (.082,.156,.026), "oil": (.42,.195,.018)}[color]
    glass = pigment("FA_Sight_"+color,rgb,.105)
    b.rbox("rim",(1.24*r,length-.32,.06),(0,0,r*1.94),"steel",.05)
    b.rbox("glass",(.97*r,length-.37,.065),(0,0,r*2.01),glass,.044)
    b.box("glint",(.018,length-.46,.009),(-.29*r,0,r*2.01+.034),"bare_steel",bevel=.004)
    for s in (-1,1):
        y = s*(length/2-.078)
        b.cyl("flange", r*1.34,.1,(0,y,r),"pipe_flange",axis="y")
        b.torus("seal",r*1.21,.022,(0,y-.041,r),"iron",axis="y")
        for j in range(10):
            a = j*tau/10
            b.cyl("bolt",.023,.14,(r*1.15*cos(a),y,r+r*1.15*sin(a)),"bare_steel",axis="y",verts=6)


def kiosk(b,p):
    """Service housing with alternating galvanized sheets and rusted folds."""
    w,d,h = p["size"]
    b.rbox("body",(w,d,h),(0,0,h/2),p.get("paint","steel"),.054)
    n = max(3,round(w/.077))
    for i in range(n):
        x = (i+.5)*w/n-w/2
        b.box("fold",(w/n+.002,d+.08,.061),(x,0,h+.034),
              "iron" if i%5 in (0,1) else "pipe",rot=(0,.32,0),bevel=.007)
        b.box("rib",(.026,.047,h),(x,-d/2,h/2),"iron" if i%4==1 else "steel")
    for s in (-1,1):
        b.box("skid",(w+.04,.055,.056),(0,s*d/2,.05),"iron")
    b.box("door",(.61*w,.07,.51*h),(0,-d/2-.02,h*.52),"rubber")
    for i in range(4):
        b.box("slat",(.55*w,.052,.04),(0,-d/2-.067,h*(.35+.115*i)),"steel",rot=(.4,0,0))
    if p.get("vent"):
        x, y = .159*w, .1*d
        b.box("curb",(.54*w,.51*d,.137),(x,y,h+.133),"iron")
        b.box("well",(.49*w,.46*d,.028),(x,y,h+.21),"rubber")
        for i in range(8):
            b.box("screen",(.024*w,.44*d,.039),(x+(i-3.5)*w*.06,y,h+.23),
                  "pipe",rot=(0,.36,0),bevel=.005)
    return {"body": ((-w/2,-d/2,0),(w/2,d/2,h+.077))}


def climber(b,p):
    """Carpet on the horizontal surface, connected hanging vines on its lip."""
    rng = random.Random(p.get("seed", 1))
    w = p["width"]
    drop = p.get("drop", .83)
    colors = [pigment("FA_Ivy"+str(i),c) for i,c in enumerate(
        [(.024,.052,.012),(.059,.124,.021),(.132,.197,.037),(.227,.29,.062),(.315,.325,.104)])]
    mat = mottled("FA_Velvet",[(.035,.05,.013),(.107,.134,.032),(.23,.26,.067)],22,.9)
    motions = []
    for i in range(max(1,round(w/.18))):
        n = max(1,round(w/.18))
        x = (i+.5)*w/n-w/2
        phase = rng.random()*1.47+x*1.7
        length = drop*rng.uniform(.28,1)
        root = b.empty("runner")
        verts, faces, tints = [], [], []
        b.lump("pad",(.32,rng.uniform(.17,.34),.083),(x,.067,.024),mat,seed=21+i)
        for j in range(2):
            path = [(0,.03,.036)]
            for k in range(int(length*rng.uniform(.68,1.12)/.063)+1):
                path.append((.052*sin(.73*k+phase)+j*.06-.03,-.046-j*.025,-.061*k))
            b.curve("stem",path,.009,colors[0],root)
            for k,(cx,cy,cz) in enumerate(path[1:]):
                sign = 1 if (k+j)%2 else -1
                size = rng.uniform(.057,.12)
                idx = len(verts)
                for u,v,z in ((0,0,0),(.46,-.6,.1),(.58,0,.37),(.46,.6,.04),(1.22,0,0)):
                    verts.append((cx+sign*size*(u+.52*v),cy-z*size,cz+size*(v-.64*u)))
                shade = rng.choice([0,1,1,2,2,3,4])
                faces.extend([(idx,idx+1,idx+2,idx+3),(idx+1,idx+4,idx+3,idx+2)])
                tints.extend((shade,max(0,shade-1)))
        for k in range(15):
            cx,cy = rng.uniform(-.12,.12),rng.uniform(-.04,.26)
            a = rng.random()*tau
            s = rng.uniform(.037,.087)
            idx = len(verts)
            for u,v in ((-1,0),(0,-.73),(1,0),(0,.73)):
                verts.append((cx+s*(u*cos(a)-v*sin(a)),cy+s*(v*cos(a)+u*sin(a)),
                              .067+.031*u+rng.uniform(-.018,.018)))
            faces.append(tuple(range(idx,idx+4)))
            tints.append(rng.randrange(5))
        o = mesh(b,"ivy",verts,faces,colors[0],root)
        if not b.blockout:
            for color in colors[1:]:
                o.data.materials.append(bpy.data.materials[color])
            o.data.polygons.foreach_set("material_index",tints)

        def breeze(t,x=x,phase=phase):
            return (x,0,0), (.029*cos(tau*t+phase),.072*sin(tau*t+phase),.08*sin(tau*t+phase))

        motions.append(motion(root,breeze))
    return {"motions": motions}
