"""Planted industrial structures, open-channel water and aeration effects."""
import math
import random
from math import cos, sin, tau

import bpy

from . import water as physical
from .hydraulics import reach, SURFACE
from .living import motion, pigment


def mesh(b, name, verts, faces, paint, parent=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    for poly in data.polygons:
        poly.use_smooth = True
    return b.add(name, data, paint, parent=parent)


def mottled(name, colors, scale, roughness, moving=False):
    """Object-space aggregate, or animated 4D noise on the moving water."""
    mat = bpy.data.materials.get(pigment(name, colors[1], roughness))
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    if nodes.get("Aggregate"):
        return name
    noise = nodes.new("ShaderNodeTexNoise")
    noise.name = "Aggregate"
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4
    noise.inputs["Roughness"].default_value = .65
    xyz = nodes.new("ShaderNodeTexCoord")
    links.new(xyz.outputs["Object"], noise.inputs["Vector"])
    if moving:
        noise.noise_dimensions = '4D'
        phase = noise.inputs["W"]
        loop = bpy.context.scene.frame_end
        for frame in range(loop+1):
            phase.default_value = .39*sin(tau*frame/loop)
            phase.keyframe_insert("default_value", frame=frame+1)
    ramp = nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els.new(.5)
    for el, pos, rgb in zip(els, (.32, .51, .68), colors):
        el.position, el.color = pos, (*rgb, 1)
    bsdf = nodes.get("Principled BSDF")
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .32
    bump.inputs["Distance"].default_value = .05 if moving else .024
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return name


def tapered_casting(b, size, inset, corner, paint):
    """Chamfer a slab with independently recessed rear corners."""
    w, d, h = size
    west, east = inset
    ring = [(-w/2,-d/2),(w/2,-d/2),(w/2-east,d/2),(-w/2+west,d/2)]
    outline = []
    for i,(x,y) in enumerate(ring):
        for neighbor in (i-1,(i+1)%4):
            a,c = ring[neighbor]
            t = corner / math.hypot(a-x,c-y)
            outline.append((x+(a-x)*t,y+(c-y)*t))
    verts = [(x,y,z) for z in (0,h) for x,y in outline]
    n = len(outline)
    faces = [(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)]
    faces += [tuple(reversed(range(n))),tuple(range(n,2*n))]
    data = bpy.data.meshes.new("casting")
    data.from_pydata(verts, [], faces)
    data.update()
    slab = b.add("casting", data, paint, bevel=.032)
    slab["fa_vertex_bounds"] = True
    return slab


def chip_casting(slab, chips, seed):
    """Bake faceted cuts in slab coordinates before beveling. Keep the attachment planes."""
    import bmesh

    def volume(data):
        bm = bmesh.new()
        bm.from_mesh(data)
        # An entirely buried cutter leaves an invisible second shell. Also reject
        # disconnected fragments that would float beside the damaged casting.
        seen = set()
        pending = [next(iter(bm.verts))] if bm.verts else []
        while pending:
            vertex = pending.pop()
            if vertex not in seen:
                seen.add(vertex)
                pending.extend(e.other_vert(vertex) for e in vertex.link_edges)
        solid = len(seen) == len(bm.verts) and all(e.is_manifold for e in bm.edges)
        value = bm.calc_volume() if solid and seen else 0
        bm.free()
        return value

    # Evaluate only the cut on an isolated copy, independent of assembly transforms.
    objects = bpy.context.scene.collection.objects
    work = bpy.data.objects.new("casting blank", slab.data)
    objects.link(work)
    cutter = bpy.data.objects.new("chip tool", bpy.data.meshes.new("chip"))
    objects.link(cutter)
    cut = work.modifiers.new("break", 'BOOLEAN')
    cut.operation, cut.solver, cut.object = 'DIFFERENCE', 'EXACT', cutter
    try:
        for i, chip in enumerate(chips):
            x, y, z = chip["at"]
            a, b, c = chip["radii"]
            if min(a, b, c) <= 0 or not all(map(math.isfinite, (x, y, z, a, b, c))):
                raise ValueError("chips need finite locations and positive radii")
            rng = random.Random(chip.get("seed", seed + i))
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1)
            for v in bm.verts:
                u, t, s = v.co * rng.uniform(.74, 1.16)
                v.co = (a*(u+.25*s), b*t, c*(s-.22*u))
            bm.to_mesh(cutter.data)
            bm.free()
            cutter.location = (x-slab.location.x, y-slab.location.y, z-slab.location.z)
            graph = bpy.context.evaluated_depsgraph_get()
            result = bpy.data.meshes.new_from_object(work.evaluated_get(graph))
            # The cutter has no finish of its own. Keep a single valid wear target.
            result.materials.clear()
            result.materials.append(slab.active_material)
            if not 0 < volume(result) < volume(work.data) - 1e-8:
                bpy.data.meshes.remove(result)
                raise ValueError("chips must remove material and leave a solid casting")
            old = work.data
            work.data = result
            if not old.users:
                bpy.data.meshes.remove(old)
        old = slab.data
        slab.data = work.data
        if not old.users:
            bpy.data.meshes.remove(old)
    finally:
        for obj in (work, cutter):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if not data.users:
                bpy.data.meshes.remove(data)


def terrace(b, p):
    """Cast-in-place concrete with formwork joints, tie holes and seepage."""
    w, d, h = p["size"]
    west, east = p.get("rear_inset", (0,0))
    corner = min(w/4, d/4, p.get("corner", .16))
    if min(west,east) < 0 or west+east >= w-2*corner or ((west or east) and corner <= 0):
        raise ValueError("rear_inset needs nonnegative setbacks and room for both chamfers")
    rng = random.Random(p.get("seed", 14))
    paint = p.get("paint", "concrete")
    simple = p.get("plain_cast", False)
    if p.get("finish") == "limestone" and paint == "concrete":
        paint = mottled("FA_Limestone", [(.118,.107,.072),(.331,.303,.236),(.48,.455,.371)], 6, .83)
        courses = 1 if simple else max(1, round(d/.74))
        for i in range(1, courses):
            y = d*(i/courses-.5)
            t = (y+d/2)/d
            b.box("bed joint",(w-.19-t*(west+east),.012,.008),
                  ((west-east)*t/2,y,h),"steel",bevel=0)
    if west or east:
        slab = tapered_casting(b, (w,d,h), (west,east), corner, paint)
    else:
        slab = b.rbox("casting", (w, d, h), (0, 0, h/2), paint, corner, bevel=.032, seg=1)
    if p.get("chips"):
        chip_casting(slab, p["chips"], p.get("seed", 14))
    if simple:
        return {"body": ((-w/2,-d/2,0), (w/2,d/2,h))}
    stain = mottled("FA_Seep", [(.026,.032,.014), (.078,.082,.044), (.20,.175,.115)], 8, .82)
    count = max(1, round(w/.81))
    for i in range(count):
        x = (i+.5)*w/count-w/2
        if i:
            b.box("joint", (.016, .013, h-.05), (x-w/count/2,-d/2,h/2), "iron", bevel=0)
            if p.get("finish") == "limestone":
                dx = west-(west+east)*i/count
                b.box("form seam",(.014,math.hypot(d,dx)-.15,.008),
                      (x-w/count/2+dx/2,0,h),"steel",rot=(0,0,-math.atan2(dx,d)),bevel=0)
        for z in ([.13, h-.13] if h > .5 else [h*.52]):
            for dx in (-.17,.17):
                if abs(x+dx) < w/2-corner:
                    b.cyl("tie", .025, .012, (x+dx,-d/2,z), "steel", axis="y", verts=10)
        if p.get("wet", True):
            for j in range(5):
                length = rng.uniform(.12,.94)*h
                sx = x + rng.uniform(-.12,.12)
                if abs(sx) < w/2-corner:
                    b.lump("leach", (rng.uniform(.028,.12),.018,length),
                           (sx,-d/2-.004,h-length*.55), stain, seed=rng.randrange(5000))
    return {"body": ((-w/2,-d/2,0), (w/2,d/2,h))}


def solar(b, p):
    """Tilted cell array with an exposed back brace."""
    w, d = p["size"]
    cells = pigment("FA_Silicon", (.028,.061,.124), .24)
    rack = b.empty("rack", (0,0,d*.27))
    rack.rotation_euler.x = .43
    b.box("rim", (w,d,.07), mat="bare_steel", parent=rack)
    for i in range(6):
        for j in range(4):
            b.box("cell", ((w-.06)/6-.012,(d-.06)/4-.012,.016),
                  ((i-2.5)*(w-.06)/6,(j-1.5)*(d-.06)/4,.04), cells, parent=rack, bevel=.002)
    for side in (-1,1):
        b.box("brace", (.05,.06,d*.38), (side*w*.33,d*.28,d*.19), "steel")


def garden(b, p):
    """Folded leaf blades on arched fronds and rooted, trailing stems."""
    rng = random.Random(p.get("seed", 1))
    width, drop = p["width"], p.get("drop", .7)
    greens = [pigment(f"FA_Frond{i}", rgb) for i,rgb in enumerate(
        [(.026,.054,.009),(.064,.11,.014),(.151,.201,.037),(.25,.29,.065),(.21,.127,.026)])]
    moss = mottled("FA_Lichen", [(.022,.03,.007),(.082,.104,.016),(.218,.218,.063)], 15, .91)
    motions = []
    count = max(2,round(width*5))
    for i in range(count):
        x = ((i+.5)/count-.5)*width
        root = b.empty("stem")
        phase = x*2 + rng.uniform(-.5,.5)
        b.lump("moss", (.36, .26, .12), (x,.055,.014), moss, seed=i)
        verts, faces, indices = [], [], []

        def leaf(start, angle, radius, height, breadth):
            idx = len(verts)
            x0,y0,z0 = start
            for u,v in ((0,0),(.44,-1),(.49,0),(.44,1),(1,0)):
                verts.append((x0+radius*u*cos(angle)-v*breadth*sin(angle),
                              y0+radius*u*sin(angle)+v*breadth*cos(angle),
                              z0+height*u+.041*sin(math.pi*u)-abs(v)*.025))
            tint = rng.choice([0,1,1,2,2,2,3,4])
            for tri in ((0,1,2),(0,2,3),(1,4,2),(2,4,3)):
                faces.append(tuple(idx+j for j in tri))
                indices.append(tint)

        if drop and i%3 != 1:
            length = drop*rng.uniform(.55,1)
            stem = [(.042*sin(j*.9+phase),-.072-.036*sin(j*.57),-.074*j)
                    for j in range(1+round(length/.074))]
            b.curve("runner", [(0,0,.02)]+stem, .012, greens[1], root)
            for j,pt in enumerate(stem):
                leaf(pt, -.37 if j%2 else 3.5, rng.uniform(.055,.14), -.106, .055)
        for j in range(7 if i%3 == 1 else 3):
            angle = rng.uniform(0,tau)
            length = rng.uniform(.14,.34) * p.get("size", 1)
            if i%3 != 1:
                leaf((0,0,.04), angle, length*.58, length*.48, .05)
                continue
            frond = [(length*u*cos(angle),length*u*sin(angle),.03+length*(1.65*u-1.36*u*u))
                     for u in (0,.2,.4,.6,.8,1)]
            b.curve("rib", frond, .009, greens[2], root)
            for k,pt in enumerate(frond[1:]):
                for sign in (-1,1):
                    leaf(pt,angle+sign*.97,(.115-.014*k),.018,.023)
        o = mesh(b,"leaves",verts,faces,greens[0],root)
        if not b.blockout:
            for color in greens[1:]:
                o.data.materials.append(bpy.data.materials[color])
            o.data.polygons.foreach_set("material_index", indices)

        def wind(t, x=x, phase=phase):
            a = tau*t+phase
            return (x,0,0), (.054*cos(a), .075*sin(a)+.017*sin(2*a), .106*sin(a))

        motions.append(motion(root,wind))
    return {"motions": motions}


def wave_mesh(b, name, nx, ny, point, paint, parent):
    """Bake periodic surface samples as relative shape keys for editable Blender playback."""
    def sample(t):
        return [point(i/nx,j/ny,t) for j in range(ny+1) for i in range(nx+1)]

    quads = [(k,k+1,k+nx+2,k+nx+1) for j in range(ny) for i in range(nx)
             for k in [j*(nx+1)+i]]
    obj = mesh(b,name,sample(0),quads,paint,parent)
    if b.blockout:
        return obj
    obj.shape_key_add(name="Rest")
    loop = bpy.context.scene.frame_end
    for f in range(1,loop):
        key = obj.shape_key_add(name=f"Wave {f}",from_mix=False)
        key.data.foreach_set("co",[v for xyz in sample(f/loop) for v in xyz])
        for frame,amount in ((f,0),(f+1,1),(f+2,0)):
            key.value = amount
            key.keyframe_insert("value",frame=frame)
    obj.data.shape_keys.name = b.part_id + " waves"
    return obj


def still(t):
    return (0,0,0), (0,0,0)


def cistern(b,p):
    if p.get("surface") == "physical":
        return physical.cistern(b, p)
    w,d = p["size"]
    if min(w,d) < .52:
        raise ValueError("cistern needs at least .52 m across both axes")
    wet = mottled("FA_Tidemark", [(.018,.023,.008),(.062,.073,.034),(.16,.14,.087)], 8, .75)
    b.rbox("bed",(w,d,.105),(0,0,.0525),wet,.12)
    for s in (-1,1):
        for a,c,x,y in [(w,.12,0,s*(d-.12)/2),(.12,d-.24,s*(w-.12)/2,0)]:
            b.box("lining",(a,c,.17),(x,y,.14),wet)
            b.box("coping",(a,c,.065),(x,y,.238),"concrete")
    colors = ([(.012,.029,.012),(.05,.087,.022),(.126,.143,.047)] if p.get("raw") else
              [(.008,.046,.042),(.016,.09,.069),(.054,.177,.122)])
    paint = mottled("FA_Raw" if p.get("raw") else "FA_Filtered",colors,4.7,.125,True)
    if p.get("surface") == "glints":
        # Let wave normals carry the highlights. A tighter value range keeps the
        # underlying pool quiet, even with moving sun glints on its surface.
        tones = ([(.028,.048,.011),(.065,.116,.029),(.104,.164,.051)] if p.get("raw") else
                 [(.011,.052,.047),(.019,.097,.083),(.037,.138,.122)])
        paint = mottled("FA_RippleRaw" if p.get("raw") else "FA_RippleClear",tones,6,.21,True)
    root = b.empty("water")

    def point(u,v,t):
        x,y = (u-.5)*(w-.19),(v-.5)*(d-.19)
        z = .011*sin(10*x+15*y+tau*t)+.007*cos(23*y-6*x-2*tau*t)+.004*sin(36*y+8*x+tau*t)
        return x,y,SURFACE+z

    wave_mesh(b,"wavelets",round(w*22),round(d*22),point,paint,root)
    motions = [motion(root,still)]
    if p.get("surface") == "glints":
        rng = random.Random(p.get("seed", 17))
        for i in range(round(w*d*12)):
            x0 = rng.uniform(-1,1)*(w/2-.24)
            y0 = rng.uniform(-1,1)*(d/2-.23)
            phase = rng.random()
            size = rng.uniform(.041,.137)
            fleck = b.lump("reflection",(size,.024,.015),seed=i,
                           mat=pigment("FA_Sky",(.25,.32,.274),.28))

            def glint(t,x=x0,y=y0,phase=phase):
                a = tau*(t+phase)
                return (x+.032*sin(a),y+.055*cos(a),SURFACE+.024*sin(2*a)-.009),(0,0,.17*sin(a))

            motions.append(motion(fleck,glint))
    return {"body": ((-w/2,-d/2,0),(w/2,d/2,.27)), "motions": motions}

def cascade(b,p):
    """Corrugated falling sheet, parabolic profile, aeration and moving impact foam."""
    if p.get("surface") == "physical":
        return physical.cascade(b, p)
    h,w = p["height"],p["width"]
    if min(h,w) <= 0:
        raise ValueError("cascade needs positive width and height")
    r = reach(h)
    b.box("sluice",(w+.18,.28,.23),(0,.2,h+.042),"steel")
    b.box("sill",(w+.13,.31,.064),(0,.14,h-.05),"copper")
    for side in (-1,1):
        b.box("cheek",(.065,.32,.14),(side*(w+.06)/2,.14,h),"iron")
    water = mottled("FA_Aerated",[(.018,.088,.074),(.102,.256,.202),(.34,.51,.42)],8,.16,True)
    foam = pigment("FA_Bubbles",(.65,.74,.61),.31)
    if p.get("surface") == "glints":
        water = mottled("FA_Spill",[(.053,.138,.112),(.109,.245,.204),(.205,.345,.308)],10,.19,True)
    root = b.empty("flow")

    def sheet(u,v,t):
        # v runs from the pool up to the lip. Corrugations advect downstream.
        s = 1-v
        x = (u-.5)*w*(1-.13*sin(math.pi*s))
        a = tau*(s-2*t)
        y = -r*s + s*(.033*sin(23*u+a)+.014*cos(55*u-2*a)) + .009*cos(11*u+a)
        return x,y,h*(1-s*s)+.012*cos(39*u+a)

    wave_mesh(b,"veil",max(16,round(w*32)),26,sheet,water,root)
    rng = random.Random(12)
    motions = [motion(root,still)]
    for j in range(max(9,round(36*w))):
        x = rng.uniform(-.5,.5)*w
        phase = rng.random()
        size = rng.uniform(.038,.13)
        bead = b.lump("foam",(size*1.35,size,.065),mat=foam if j%3 else water,seed=j)

        def churn(t,x=x,phase=phase):
            a = tau*(t*2+phase)
            return (x+.047*sin(a),-r+.09*cos(a),.025+.045*sin(2*a)), (0,a,0)

        motions.append(motion(bead,churn))
    if p.get("surface") == "glints":
        for j in range(22):
            x0 = rng.uniform(-.48,.48)*w
            phase = rng.random()
            grain = b.lump("spray",(.027,.029,.062),mat=foam,seed=j)

            def spray(t,x=x0,phase=phase):
                u = (2*t+phase)%1
                return (x+.047*u,-r+.04-.17*u,.52*u*(1-u)-.032),(.9-1.8*u,0,0)

            motions.append(motion(grain,spray))
    for j in range(4):
        crest = b.empty("wake")
        for k in range(10):
            x = rng.uniform(-.43,.43)*w
            b.lump("glint",(.13,.024,.016),(x,.18*(x/w)**2,0),water if k%4 else foam,seed=k,parent=crest)

        def wake(t,phase=j/4):
            u = (2*t+phase)%1
            return (0,-r-.05-.5*u,.036*sin(math.pi*u)-.019), (0,0,0)

        motions.append(motion(crest,wake))
    return {"motions": motions}


def plume(b, height, width, density, wind):
    """A continuous turbulent column. Waves travel upward and disperse at the tip."""
    name = pigment(f"FA_Plume_{density}", (.78,.81,.76))
    tree = bpy.data.materials[name].node_tree
    nodes, link = tree.nodes, tree.links.new
    if not nodes.get("Plume fade"):
        # Feather the silhouette using the angle to the eye, independently of lighting.
        facing = nodes.new("ShaderNodeLayerWeight")
        facing.inputs["Blend"].default_value = .5
        edge = nodes.new("ShaderNodeMath")
        edge.operation = 'SUBTRACT'
        edge.inputs[0].default_value = 1
        link(facing.outputs["Facing"], edge.inputs[1])
        fade = nodes.new("ShaderNodeAttribute")
        fade.name = "Plume fade"
        fade.attribute_name = "opacity"
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 4.5
        noise.inputs["Detail"].default_value = 3
        alpha = fade.outputs["Fac"]
        for source in (edge.outputs[0], edge.outputs[0], noise.outputs["Fac"]):
            mult = nodes.new("ShaderNodeMath")
            mult.operation = 'MULTIPLY'
            link(alpha, mult.inputs[0])
            link(source, mult.inputs[1])
            alpha = mult.outputs[0]
        link(alpha, nodes.get("Principled BSDF").inputs["Alpha"])

    def point(u, v, t):
        a = tau*u
        wave = tau*(1.65*v-t)
        curl = tau*(3.4*v-2*t)
        r = width*(.19+.54*v)*(1+.13*sin(curl+2*a)+.09*sin(3*a-wave))
        x = wind[0]*v*v + width*v*(.23*sin(wave)+.11*cos(curl))
        y = wind[1]*v*v + width*v*.19*cos(wave)
        return (x+r*cos(a), y+r*sin(a), v*height)

    root = b.empty("updraft")
    sides, steps = 24, 40
    obj = wave_mesh(b, "plume", sides, steps, point, name, root)
    obj.visible_shadow = False
    opacity = obj.data.attributes.new("opacity", "FLOAT", "POINT")
    for i, field in enumerate(opacity.data):
        v = (i // (sides+1))/steps
        field.value = density*min(1, v*12)*(1-v**1.3)**1.6
    return {"motions": [motion(root, still)]}


def mist(b,p):
    """Noisy density falloff in the interior of each puff, fading at the boundary."""
    wind_x, wind_y = p.get("wind", [.37,0])
    width = p.get("width", .73)
    density = p.get("density", .72)
    if width <= 0 or not 0 < density <= 2:
        raise ValueError("mist needs positive width and density in (0,2]")
    if p.get("profile", "puffs") == "plume":
        if p["height"] <= 0:
            raise ValueError("plume needs positive height")
        return plume(b, p["height"], width, density, (wind_x,wind_y))
    if p.get("profile", "puffs") != "puffs":
        raise ValueError("mist profile must be plume or puffs")
    suffix = "" if density == .72 else "_" + str(density)
    name = pigment("FA_Aerosol"+suffix,(.80,.825,.764))
    tree = bpy.data.materials[name].node_tree
    if not tree.nodes.get("Density"):
        nodes,link = tree.nodes,tree.links.new
        coord = nodes.new("ShaderNodeTexCoord").outputs["Generated"]
        distance = nodes.new("ShaderNodeVectorMath")
        distance.operation = "DISTANCE"
        link(coord,distance.inputs[0])
        distance.inputs[1].default_value = (.5,.5,.5)
        edge = nodes.new("ShaderNodeMapRange")
        edge.inputs["From Max"].default_value = .61
        edge.inputs["To Min"].default_value = density
        edge.inputs["To Max"].default_value = 0
        link(distance.outputs["Value"],edge.inputs[0])
        noise = nodes.new("ShaderNodeTexNoise")
        noise.name = "Density"
        noise.inputs["Scale"].default_value = 4
        link(coord,noise.inputs[0])
        mult = nodes.new("ShaderNodeMath")
        mult.operation = 'MULTIPLY'
        link(noise.outputs["Fac"],mult.inputs[0])
        link(edge.outputs[0],mult.inputs[1])
        link(mult.outputs[0],nodes.get("Principled BSDF").inputs["Alpha"])
    motions = []
    for j in range(9):
        puff = b.lump("mist",(width,.63*width/.73,.87),mat=name,seed=j)
        puff.visible_shadow = False
        puff.modifiers.new("Diffuse", "SUBSURF").render_levels = 2
        for poly in puff.data.polygons:
            poly.use_smooth = True

        def drift(t,phase=j/9):
            u = (phase+t)%1
            return (wind_x*u*u+.069*sin(13*u),wind_y*u*u+.079*sin(8*u),u*p["height"]), (u,0,4*u)

        def scale(t,phase=j/9):
            u = (phase+t)%1
            return .001+(.53+1.22*u)*sin(math.pi*u)**.67

        motions.append(motion(puff,drift,scale=scale))
    return {"motions": motions}
