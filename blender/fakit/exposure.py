"""Localized deposits and contact wear in part coordinates."""
import math

# Linear RGB at the feathered boundary and core, roughness and metallic.
FINISH = {
    "scale": ((.101,.112,.079), (.391,.368,.272), .88, 0),
    "oxide": ((.105,.034,.012), (.327,.086,.021), .84, .04),
    "patina": ((.025,.068,.048), (.056,.189,.132), .73, .14),
    "moss": ((.041,.049,.012), (.143,.173,.033), .94, 0),
    "runoff": ((.067,.062,.037), (.023,.031,.016), .43, 0),
    "polish": ((.245,.183,.099), (.53,.467,.349), .25, .81),
    "buff": ((.42,.31,.19), (.94,.82,.60), .19, .64),
    "tarnish": ((.084,.054,.031), (.22,.136,.075), .68, .31),
    # Grime is a multiplier, so the substrate remains visible below the film.
    "grime": ((.42,.36,.29), (.074,.061,.048), .68, .08),
    "rust_bleed": ((.063,.022,.009), (.35,.078,.015), .74, .08),
    "pitting": ((.22,.068,.014), (.033,.013,.007), .85, .10),
    "spall": ((.49,.412,.286), (.071,.061,.047), .94, 0),
    "fracture": ((.072,.058,.046), (.019,.016,.013), .91, 0),
}


def burnish_metal(mat, amount):
    """Keep the metal's texture under a tighter specular lobe and a clear coat."""
    alloy = "steel"
    hammer = 0
    if isinstance(amount, dict):
        alloy = amount.get("alloy")
        hammer = amount.get("hammer", 0)
        if not 0 <= hammer <= 1:
            raise ValueError("burnish hammer must be in [0,1]")
        amount = amount.get("strength", 0)
        if alloy not in ("steel", "bronze", "copper", "nickel"):
            raise ValueError("burnish alloy must be steel, bronze, copper or nickel")
    base, tint = {
        "steel": ((.65,.59,.49), (1,1,1)),
        "bronze": ((.88,.38,.112), (1,.65,.36)),
        "copper": ((.91,.23,.071), (1,.48,.26)),
        "nickel": ((.79,.62,.41), (1,.85,.64)),
    }[alloy]
    if not 0 < amount <= 1:
        raise ValueError("burnish strength must be in (0,1]")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    # Abrasion exposes lighter metal. Keep the underlying colour variation, and
    # apply the local oxide masks afterwards so grime interrupts the highlights.
    color = shader.inputs["Base Color"]
    bare = nodes.new("ShaderNodeMixRGB")
    bare.label = "Exposed alloy"
    bare.blend_type = 'SCREEN'
    bare.location = (245, -890)
    bare.inputs[0].default_value = .34*amount
    bare.inputs[2].default_value = (*base,1)
    if color.is_linked:
        links.new(color.links[0].from_socket, bare.inputs[1])
    else:
        bare.inputs[1].default_value = color.default_value
    links.new(bare.outputs[0], color)
    for i, (name, target) in enumerate([("Roughness", .26), ("Metallic", .69)]):
        socket = shader.inputs[name]
        mix = nodes.new("ShaderNodeMath")
        mix.operation = "MULTIPLY_ADD"
        mix.label = "Burnished " + name
        mix.location = (490, -900-210*i)
        if socket.is_linked:
            links.new(socket.links[0].from_socket, mix.inputs[0])
        else:
            mix.inputs[0].default_value = socket.default_value
        mix.inputs[1].default_value = 1-amount
        mix.inputs[2].default_value = amount*target
        links.new(mix.outputs[0], socket)
    shader.inputs["Coat Weight"].default_value = .82*amount
    shader.inputs["Coat Roughness"].default_value = .23
    shader.inputs["Coat IOR"].default_value = 1.7
    if alloy != "steel":
        shader.inputs["Coat Tint"].default_value = (*tint,1)
        shader.inputs["Specular Tint"].default_value = (*tint,1)
    if hammer:
        # Broad shallow dents bend reflections across the tube. Retain the
        # existing fine grain and perturb the metal and coating together.
        coords = nodes.new("ShaderNodeTexCoord")
        coords.location = (-720,-1480)
        dents = nodes.new("ShaderNodeTexNoise")
        dents.location = (-480,-1480)
        dents.inputs["Scale"].default_value = 4.5
        dents.inputs["Detail"].default_value = 1.5
        dents.inputs["Roughness"].default_value = .42
        links.new(coords.outputs["Object"], dents.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.label = "Hammered finish"
        bump.location = (-180,-1480)
        bump.inputs["Strength"].default_value = hammer
        bump.inputs["Distance"].default_value = .048
        links.new(dents.outputs["Fac"], bump.inputs["Height"])
        normal = shader.inputs["Normal"]
        if normal.is_linked:
            links.new(normal.links[0].from_socket, bump.inputs["Normal"])
        links.new(bump.outputs["Normal"], normal)
    if shader.inputs["Normal"].is_linked:
        links.new(shader.inputs["Normal"].links[0].from_socket, shader.inputs["Coat Normal"])


def apply_wear(builder, zones, burnish=None):
    """Clone only targeted finishes. Equal zones on repeated pieces share one shader."""
    cache = {}
    burnish = burnish or {}
    surfaces = set()
    matched = set()
    for obj in builder.objects:
        if obj.type not in {"MESH", "CURVE"}:
            continue
        label = obj.name.split("/", 1)[-1].split(".")[0]
        indices = tuple(i for i,z in enumerate(zones) if label == z["target"])
        if not indices and label not in burnish:
            continue
        surfaces.add(label)
        matched.update(indices)
        for slot in obj.material_slots:
            base = slot.material
            key = (base, indices, label)
            if key not in cache:
                if base.name.startswith(("FA_Lamp", "FA_Mask")):
                    raise ValueError("wear requires a non-emissive surface without a tint mask")
                mat = base.copy()
                mat.name = f"Wear/{builder.part_id}/{label}/{base.name}"
                if label in burnish:
                    burnish_metal(mat, burnish[label])
                for i in indices:
                    add_zone(mat, builder.root, zones[i], i)
                cache[key] = mat
            slot.link = 'OBJECT'
            slot.material = cache[key]
    for i, zone in enumerate(zones):
        if i not in matched:
            raise ValueError(f"no surface named {zone['target']!r} for wear")
    if burnish.keys() - surfaces:
        raise ValueError(f"unknown burnish targets: {sorted(burnish.keys() - surfaces)}")


def add_zone(mat, root, zone, index):
    kind = zone["kind"]
    edge, core, roughness, metallic = FINISH[kind]
    radii, center = zone["radii"], zone["at"]
    strength = float(zone.get("strength", .86))
    if (len(radii) != 3 or len(center) != 3 or not 0 < strength <= 1 or
            not all(math.isfinite(v) and v > 0 for v in radii)):
        raise ValueError("wear needs XYZ centre, positive XYZ radii and strength in (0,1]")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    frame = nodes.new("NodeFrame")
    frame.label = kind + " on " + zone["target"]
    frame.location = (-1100, -1300-index*1050)

    def node(suffix, x, y=0):
        n = nodes.new("ShaderNode"+suffix)
        n.parent = frame
        n.location = (x,y)
        return n

    def connect(value, socket):
        if hasattr(value, "is_output"):
            links.new(value, socket)
        else:
            socket.default_value = value

    def operation(op, a, b, x, y=0, vector=False):
        n = node("VectorMath" if vector else "Math", x, y)
        n.operation = op
        connect(a, n.inputs[0])
        connect(b, n.inputs[1])
        return n.outputs[0]

    coord = node("TexCoord", 0)
    coord.object = root
    delta = operation("SUBTRACT", coord.outputs["Object"], center, 200, vector=True)
    uvw = operation("DIVIDE", delta, radii, 400, vector=True)
    length = node("VectorMath", 600)
    length.operation = 'LENGTH'
    connect(uvw, length.inputs[0])
    stretch = {"runoff": (3,3,.48), "rust_bleed": (3.2,3.2,.31)}
    grain = operation("MULTIPLY", delta, stretch.get(kind, (1,1,1)), 400, -240, True)
    noise = node("TexNoise", 600, -240)
    connect(grain, noise.inputs["Vector"])
    noise.inputs["Scale"].default_value = {"grime": 4, "pitting": 14, "spall": 10}.get(kind, 7.5)
    noise.inputs["Detail"].default_value = 5
    noise.inputs["Roughness"].default_value = .71
    broken = operation("MULTIPLY", noise.outputs["Fac"], 2.45, 800, -240)
    field = operation("SUBTRACT", broken, length.outputs["Value"], 990)
    fade = node("MapRange", 1180)
    connect(field, fade.inputs[0])
    fade.inputs["From Min"].default_value = .21
    fade.inputs["From Max"].default_value = .77
    fade.inputs["To Max"].default_value = strength
    ramp = node("ValToRGB", 1120, -340)
    connect(noise.outputs["Fac"], ramp.inputs[0])
    for stop, pos, rgb in zip(ramp.color_ramp.elements, (.36,.67), (edge,core)):
        stop.position, stop.color = pos, (*rgb,1)
    mask = fade.outputs[0]
    if kind in ("pitting", "spall", "fracture"):
        # Chip boundaries need to remain legible on a small sprite. Gate the
        # relief with the same local mask as the colour, including at the fringe.
        cut = node("MapRange", 1450, -760)
        cut.interpolation_type = 'SMOOTHSTEP'
        if kind == "fracture":
            cells = node("TexVoronoi", 860, -780)
            cells.feature = 'DISTANCE_TO_EDGE'
            cells.inputs["Scale"].default_value = 2.8
            # Break up straight Voronoi borders without moving the damage zone.
            warp = operation("MULTIPLY", noise.outputs["Color"], (.075,)*3, 580, -810, True)
            connect(operation("ADD", delta, warp, 720, -810, True), cells.inputs["Vector"])
            connect(cells.outputs["Distance"], cut.inputs[0])
            cut.inputs["From Max"].default_value = .05
            cut.inputs["To Min"].default_value = 1
            cut.inputs["To Max"].default_value = 0
        else:
            connect(noise.outputs["Fac"], cut.inputs[0])
            cut.inputs["From Min"].default_value = .47 if kind == "pitting" else .39
            cut.inputs["From Max"].default_value = .56
        mask = operation("MULTIPLY", mask, cut.outputs[0], 1660, -760)
        bump = node("Bump", 1860, -760)
        bump.invert = True
        bump.inputs["Strength"].default_value = .68
        bump.inputs["Distance"].default_value = .035 if kind == "spall" else .015
        connect(mask, bump.inputs["Height"])
        normal = bsdf.inputs["Normal"]
        if normal.is_linked:
            connect(normal.links[0].from_socket, bump.inputs["Normal"])
        connect(bump.outputs["Normal"], normal)
    channels = [("Base Color", ramp.outputs[0]), ("Roughness", roughness), ("Metallic", metallic)]
    coat = bsdf.inputs["Coat Weight"]
    if kind == "buff":
        channels.extend([("Coat Weight", 1.), ("Coat Roughness", .16)])
    elif kind != "polish" and (coat.is_linked or coat.default_value > 0):
        channels.append(("Coat Weight", 0.0))
    for j,(name,value) in enumerate(channels):
        socket = bsdf.inputs[name]
        mix = node("MixRGB", 1440, -225*j)
        if kind == "grime" and name == "Base Color":
            mix.blend_type = 'MULTIPLY'
        connect(mask, mix.inputs[0])
        if socket.is_linked:
            connect(socket.links[0].from_socket, mix.inputs[1])
        else:
            default = socket.default_value
            connect(default if j == 0 else (default,)*3+(1,), mix.inputs[1])
        connect(value if j == 0 else (value,)*3+(1,), mix.inputs[2])
        connect(mix.outputs[0], socket)
