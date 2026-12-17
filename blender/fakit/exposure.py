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
}


def apply_wear(builder, zones):
    """Clone only targeted finishes. Equal zones on repeated pieces share one shader."""
    cache = {}
    matched = set()
    for obj in builder.objects:
        if obj.type not in {"MESH", "CURVE"}:
            continue
        label = obj.name.split("/", 1)[-1].split(".")[0]
        indices = tuple(i for i,z in enumerate(zones) if label == z["target"])
        if not indices:
            continue
        matched.update(indices)
        for slot in obj.material_slots:
            base = slot.material
            key = (base, indices)
            if key not in cache:
                if base.name.startswith(("FA_Lamp", "FA_Mask")):
                    raise ValueError("wear requires a non-emissive surface without a tint mask")
                mat = base.copy()
                mat.name = f"Wear/{builder.part_id}/{label}/{base.name}"
                for i in indices:
                    add_zone(mat, builder.root, zones[i], i)
                cache[key] = mat
            slot.link = 'OBJECT'
            slot.material = cache[key]
    for i, zone in enumerate(zones):
        if i not in matched:
            raise ValueError(f"no surface named {zone['target']!r} for wear")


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
    # Stretch noise vertically for rain streaks. Other deposits follow the part.
    grain = operation("MULTIPLY", delta, (3,3,.48) if kind == "runoff" else (1,1,1),
                      400, -240, True)
    noise = node("TexNoise", 600, -240)
    connect(grain, noise.inputs["Vector"])
    noise.inputs["Scale"].default_value = 7.5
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
    for j,(name,value) in enumerate([("Base Color", ramp.outputs[0]), ("Roughness", roughness),
                                      ("Metallic", metallic)]):
        socket = bsdf.inputs[name]
        mix = node("MixRGB", 1440, -225*j)
        connect(fade.outputs[0], mix.inputs[0])
        if socket.is_linked:
            connect(socket.links[0].from_socket, mix.inputs[1])
        else:
            default = socket.default_value
            connect(default if j == 0 else (default,)*3+(1,), mix.inputs[1])
        connect(value if j == 0 else (value,)*3+(1,), mix.inputs[2])
        connect(mix.outputs[0], socket)
