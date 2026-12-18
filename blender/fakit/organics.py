"""Rotary process equipment and loose organic solids. All distances in metres."""
import math
from random import Random

import bpy

from .geo import add_solidify, add_bevel
from .living import motion, pigment
from .wetlands import mesh, mottled


def _spin(parent, axis, turns, symmetry):
    return dict(obj=parent, kind="spin", axis=axis, turns=turns, symmetry=symmetry)


def _count(p, key, minimum=1):
    value = p[key]
    if type(value) is not int or value < minimum:
        raise ValueError(f"{key} must be an integer of at least {minimum}")
    return value


def _rust_plate(course):
    """Orange oxide over polished steel. Local coordinates repeat at each lap."""
    name = f"FA_DrumOxide{course}"
    if name in bpy.data.materials:
        return name
    mat = bpy.data.materials[pigment(name, (.38, .106, .024))]
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    shader = nodes.get("Principled BSDF")
    coords = nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def noise(scale, stretch, detail):
        vector = nodes.new("ShaderNodeVectorMath")
        vector.operation = "MULTIPLY"
        link(coords, vector.inputs[0])
        vector.inputs[1].default_value = stretch
        tex = nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Detail"].default_value = detail
        tex.inputs["Roughness"].default_value = .64
        link(vector.outputs[0], tex.inputs["Vector"])
        return tex.outputs["Fac"]

    # Circumferential scuffs break the edges of larger patches of remaining paint.
    patches = noise((2.7, 2.1, 3.2)[course], (.72, 1.24, 1), 4)
    grain = noise(19, (.27, 1.65, .5), 2)
    blend = nodes.new("ShaderNodeMixRGB")
    blend.inputs[0].default_value = .23
    link(patches, blend.inputs[1])
    link(grain, blend.inputs[2])
    surface = blend.outputs[0]

    def ramp(target, stops):
        node = nodes.new("ShaderNodeValToRGB")
        colors = node.color_ramp.elements
        colors[0].position, colors[1].position = stops[0][0], stops[-1][0]
        for position, value in stops[1:-1]:
            colors.new(position)
        for element, (_, value) in zip(colors, stops):
            rgb = value if isinstance(value, tuple) else (value,)*3
            element.color = (*rgb, 1)
        link(surface, node.inputs[0])
        link(node.outputs[0], shader.inputs[target])

    edge = (.552, .526, .563)[course]
    ramp("Base Color", [(.32, (.045,.019,.009)), (.423, (.22,.044,.009)),
                        (.492, (.51,.137,.026)), (edge-.009, (.39,.112,.026)),
                        (edge, (.104,.076,.048)), (edge+.022, (.24,.222,.185)),
                        (.685, (.46,.44,.40))])
    ramp("Metallic", [(.39, .09), (edge-.01, .22), (edge+.015, .8)])
    ramp("Roughness", [(.38, .87), (edge-.01, .59), (edge+.025, .36)])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = .009
    bump.inputs["Strength"].default_value = .32
    link(grain, bump.inputs["Height"])
    link(bump.outputs[0], shader.inputs["Normal"])
    return name


def _strap_section(b, sector, pitch, r, length, y):
    """One repeat of a retaining strap, with its two lips and fasteners."""
    # Build in plate-local coordinates so the finish repeats at the loop seam too.
    for side in (0, -1, 1):
        radius = (1.083 if side else 1.073)*r
        centre = y + side*.46*.051*length
        half = (.012 if side else .051)*length/2
        verts, faces = [], []
        for k in range(11):
            angle = pitch*(k/10-.5)
            for edge in (-1, 1):
                verts.append((radius*math.sin(angle), centre+edge*half, radius*math.cos(angle)))
            if k:
                v = 2*k
                faces.append((v-2,v,v+1,v-1))
        strip = mesh(b, "strap_lip" if side else "strap", verts, faces,
                     "steel" if side else "pipe_flange", sector)
        add_solidify(strip, (.034 if side else .067)*r)
        if not b.blockout:
            add_bevel(strip, .004*r)
    for angle in (0, pitch*.409):
        bolt = b.cyl("strap_bolt", .037*r, .045*r,
                     (1.073*r*math.sin(angle), y, 1.073*r*math.cos(angle)),
                     "pipe", verts=6, smooth=False, parent=sector)
        bolt.rotation_euler.y = angle


def rotary_drum(b, p):
    """Rotating plates and retaining straps inside stationary bearing hoops."""
    r, length = p["radius"], p["length"]
    n = _count(p, "sectors", 4)
    teeth = _count(p, "teeth", 2*n)
    if min(r, length) <= 0 or teeth % n:
        raise ValueError("drum dimensions must be positive and teeth must be divisible by sectors")
    pivot = b.empty("shell", (0, 0, r))
    b.cyl("liner", .99*r, length, (0, 0, r), "steel", axis="y", verts=64)
    # Sector-local coordinates keep corrosion attached to the metal across the loop seam.
    if p.get("finish", "steel") == "steel":
        finish = mottled("FA_WeatheredDrum", [(.073,.037,.021),(.23,.192,.154),(.37,.36,.32)], 3.3, .54)
        bpy.data.materials[finish].node_tree.nodes.get("Principled BSDF").inputs["Metallic"].default_value = .54
        plates = [finish]*3
    elif p["finish"] == "rust_orange":
        plates = [_rust_plate(j) for j in range(3)]
    else:
        raise ValueError("rotary_drum finish must be steel or rust_orange")
    pitch = math.tau/n
    for i in range(n):
        sector = b.empty("sector", parent=pivot)
        sector.rotation_euler.y = pitch*i
        for j in range(3):
            y = (j-1)*length/3
            # The raised edge of each sheet laps over its neighbour.
            verts, faces = [], []
            for k in range(11):
                a = (k/10-.5)*pitch*1.016
                radius = r*(1 + .019*k/10)
                for side in (-1,1):
                    verts.append((radius*math.sin(a), y+side*length/6, radius*math.cos(a)))
                if k:
                    v = 2*k
                    faces.append((v-2,v,v+1,v-1))
            plate = mesh(b, "plate", verts, faces, plates[j], sector)
            add_solidify(plate, .021*r)
            if not b.blockout:
                add_bevel(plate, .006*r)
            for offset in (-.079,0,.079):
                a = pitch*.409
                fastener = b.cyl("rivet", .036*r, .047*r,
                                 (1.026*r*math.sin(a),y+offset*length,1.026*r*math.cos(a)),
                                 "pipe_flange", verts=8, parent=sector)
                fastener.rotation_euler.y = a
        if p.get("rotating_straps", True):
            for sign in (-1, 1):
                _strap_section(b, sector, pitch, r, length, sign*length/6)
    bearings = [(.458*length,1.105,.086,p["paint"])]
    if not p.get("rotating_straps", True):
        bearings.insert(0, (length/6,1.073,.051,"pipe_flange"))
    for sign in (-1,1):
        for y, radius, width, paint in bearings:
            b.ring("hoop",radius*r,.067*r,width*length,(0,sign*y,r),paint,axis="y",verts=64)
            for side in (-1,1):
                b.ring("lip",(radius+.01)*r,.034*r,.012*length,
                       (0,sign*y+side*.46*width*length,r),"steel",axis="y",verts=64)
            for k in range(16):
                angle = k*math.tau/16
                bolt = b.cyl("bolt", .037*r, .045*r,
                             (radius*r*math.sin(angle),sign*y,r+radius*r*math.cos(angle)),
                             "pipe", verts=6, smooth=False)
                bolt.rotation_euler.y = angle
    y = -length*.5-.068*r
    b.cyl("end",.93*r,.06*r,(0,-length*.5,r),"rubber",axis="y")
    b.ring("race",.956*r,.087*r,.15*r,(0,y,0),"steel",axis="y",parent=pivot)
    for k in range(teeth):
        angle = k*math.tau/teeth
        b.box("tooth",(2.94*r/teeth,.14*r,.091*r),
              (.98*r*math.sin(angle),y,.98*r*math.cos(angle)),
              "pipe_flange",rot=(0,angle,0),bevel=.009*r,parent=pivot)
    return {"motions":[_spin(pivot,"y",p["turns"],n)],
            "body":((-1.14*r,y-.08*r,0),(1.14*r,.51*length,2.14*r))}


def _rattle(b, sticks, amplitude, seed):
    """Rock the feed throat around the fixed drive shaft. Each stick tumbles relative to it."""
    rng = Random(seed)
    cradle = b.empty("shaker")
    # Builder.objects holds geometry. The rotor pivot stays on the motor housing.
    for obj in b.objects:
        if obj.parent == b.root:
            obj.parent = cradle

    def shake(t):
        a = math.tau*t
        return ((amplitude*.45*math.sin(4*a), 0, amplitude*.56*math.sin(3*a)),
                (0, amplitude*.64*math.sin(4*a-.31), 0))

    motions = [motion(cradle, shake)]
    for stick in sticks:
        origin, rest = tuple(stick.location), tuple(stick.rotation_euler)
        phase = rng.random()
        direction = rng.choice((-1, 1))
        lift = amplitude*rng.uniform(1.4, 3.5)

        def toss(t, origin=origin, rest=rest, phase=phase, direction=direction, lift=lift):
            u = (3*t+phase) % 1
            # A short ballistic hop followed by a pause on the grate.
            v = min(1, u/.72)
            hop = 4*v*(1-v)
            sway = math.sin(math.tau*(2*t+phase))
            x,y,z = origin
            rx,ry,rz = rest
            return ((x+lift*.63*sway, y+lift*.4*direction*hop, z+lift*hop),
                    (rx+2*lift*sway, ry+3*lift*direction*hop, rz+3.5*lift*sway))

        motions.append(motion(stick, toss))
    return motions


def chipper(b, p):
    """Open feed throat, rear screen, split timber and a toothed cross shaft."""
    w,d,h = p["size"]
    if min(w,d,h) <= 0:
        raise ValueError("positive chipper dimensions required")
    rng = Random(p["seed"])
    shell = b.rbox("funnel",(.72*w,.74*d,h),(0,0,h/2),p["paint"],corner=.05,
                   top=(w,d),open_top=True)
    add_solidify(shell,.043)
    for s in (-1,1):
        b.box("rim",(w,.068,.075),(0,s*(d-.06)/2,h),"pipe_flange")
        b.box("rim",(.068,d,.075),(s*(w-.06)/2,0,h),"pipe_flange")
    b.box("pit",(.86*w,.88*d,.07),(0,0,.5*h),"rubber")
    for i in range(9):
        b.box("bar",(.03,.47*d,.042),((i-4)*w*.096,.19*d,.69*h),"pipe_flange")
    for i in range(4):
        b.box("cross",(.84*w,.03,.042),(0,(i*.135-.01)*d,.68*h),"steel")
    wood = [pigment("FA_Split%d"%i,c,.89) for i,c in enumerate(
        [(.3,.115,.032),(.52,.297,.105),(.175,.065,.017),(.62,.39,.17)])]
    bark = mottled("FA_RoughBark", [(.041,.016,.007),(.132,.046,.011),(.23,.13,.06)], 17,.93)
    sticks = []
    for i in range(_count(p, "sticks", 0)):
        x,y = rng.uniform(-.28,.28)*w,rng.uniform(.04,.26)*d
        length, width = rng.uniform(.19,.34)*w, rng.uniform(.04,.082)*d
        stick = b.box("splinter",(length,width,.077*h),
              (x,y,(.75+.032*(i%4))*h),rng.choice(wood),
              rot=(rng.uniform(-.4,.4),rng.uniform(-.57,.57),rng.uniform(-1.4,1.4)),bevel=.009)
        sticks.append(stick)
        b.box("bark",(length*.94,width*.34,.083*h),(0,-.43*width,0),bark,
              rot=(0,0,.045),bevel=.008,parent=stick)
    rotor = b.empty("shaft",(0,-.226*d,.786*h))
    radius = min(.14*d,.17*h)
    b.cyl("roller",radius,.86*w,mat="steel",axis="x",parent=rotor)
    for i in range(9):
        x = (i-4)*w*.09
        b.cyl("disk",radius*1.17,.047*w,(x,0,0),"iron",axis="x",parent=rotor)
        for k in range(6):
            a = math.tau*k/6+i*.34
            b.box("blade",(.046*w,.42*radius,.58*radius),
                  (x,-1.24*radius*math.sin(a),1.24*radius*math.cos(a)),
                  "bare_steel",rot=(a+.29,0,0),parent=rotor)
    motions = [_spin(rotor,"x",p["turns"],6)]
    shake = p.get("shake", 0)
    if not 0 <= shake <= .04:
        raise ValueError("chipper shake must be between 0 and .04 metres")
    if shake:
        motions.extend(_rattle(b, sticks, shake, p["seed"]))
    return {"motions":motions, "body":((-w/2,-d/2,0),(w/2,d/2,h))}


def _earth():
    return [mottled("FA_Humus",[(.021,.009,.005),(.088,.035,.014),(.22,.114,.043)],24,.94),
            pigment("FA_Loam",(.065,.027,.012),.96),pigment("FA_Bark",(.166,.07,.027),.92)]


def mulch_heap(b,p):
    w,d,h = p["size"]
    if min(w,d,h) <= 0:
        raise ValueError("positive heap dimensions required")
    rng, earth = Random(p["seed"]), _earth()

    def level(x,y):
        return h * (.06 + .94*max(0,1-((x-.08)**2+(y-.1)**2)**.7))

    verts, faces = [], []
    for j in range(17):
        for i in range(21):
            x,y = i/10-1,j/8-1
            verts.append((x*w/2,y*d/2,level(x,y)*rng.uniform(.88,1.09)))
            if i*j:
                v = len(verts)-1
                faces.append((v-22,v-21,v,v-1))
    mound = mesh(b,"heap",verts,faces,earth[0])
    add_solidify(mound,.06)
    for i in range(_count(p, "clods", 0)):
        x,y = rng.uniform(-.96,.96),rng.uniform(-.96,.96)
        s = (.036 + .09*rng.random()**1.65)*min(w,d)
        b.lump("clod",(s,s*.88,s*.81),(x*w/2,y*d/2,level(x,y)),rng.choice(earth),seed=i)
    return {}


def granular_fall(b,p):
    """Phase-offset streams accelerate down a short chute. Scale hides the reset."""
    rng, earth = Random(p["seed"]), _earth()
    w,h,reach = p["width"],p["height"],p["reach"]
    cycles = _count(p, "cycles")
    count = _count(p, "count")
    if min(w,h) <= 0 or reach < 0:
        raise ValueError("positive width and height required, with nonnegative reach")
    motions=[]
    for i in range(count):
        x = rng.uniform(-.42,.42)*w
        depth = rng.uniform(.73,1.14)*reach
        phase = (i+rng.random())/count
        size = rng.uniform(.055,.14)*w
        grain = b.lump("grain",(size,size*.88,size*1.18),mat=rng.choice(earth),seed=i)

        def flight(t,x=x,depth=depth,phase=phase):
            u = (phase+t*cycles)%1
            return (x*(.76+.3*u),-depth*u,h*(1-u*u)), (u*5,phase*7,u*3)

        def scale(t,phase=phase):
            u = (phase+t*cycles)%1
            return min(1,10*u,10*(1-u))

        motions.append(motion(grain,flight,scale=scale))
    return {"motions":motions}
