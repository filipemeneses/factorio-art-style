"""Writes a small mod around a kit-built entity: info.json, data.lua, locale.

The entity is a deep copy of a vanilla prototype (stats, sounds, remnants...) with the rendered
graphics swapped in. data.lua ends with a stamp of what kit.py wrote: a rebuild replaces it while
it is unedited and keeps it once edited (--force-mod replaces it anyway), so hand edits survive
rebuilds and generated changes still arrive. Used by tools/kit.py (`mod` and `all` commands).
"""
import hashlib
import json
import math
from pathlib import Path

# vanilla prototype copied for each kind unless the spec's prototype.copy says otherwise
DEFAULT_COPY = {
    "building": "assembling-machine/assembling-machine-2",
    "turret": "ammo-turret/gun-turret",
    "vehicle": "car/car",
}

CRAFTING = ("assembling-machine", "furnace")

# The prototype types a building can copy, and so ship as. facings: 4 for a type that always
# turns (a drill's output turns with it), "pipes" for one that turns when it has pipe
# connections, 1 for one with a single picture. fields: the peer's stats `kit.py new` copies into
# the spec's prototype block, written back here. optional_fluid: fluid boxes the default
# `fluid_boxes: none` removes; the others are the machine's job and stay.
TYPES = {
    "assembling-machine": {"facings": "pipes", "fields": ("crafting_categories", "crafting_speed"),
                           "optional_fluid": ("fluid_boxes",)},
    "furnace": {"facings": "pipes", "fields": ("crafting_categories", "crafting_speed"),
                "optional_fluid": ("fluid_boxes",)},
    "mining-drill": {"facings": 4, "fields": ("mining_speed", "resource_searching_radius"),
                     "optional_fluid": ("input_fluid_box",)},
    "storage-tank": {"facings": "pipes", "fields": (), "optional_fluid": ()},
    "lab": {"facings": 1, "fields": ("researching_speed",), "optional_fluid": ()},
    "beacon": {"facings": 1, "fields": ("distribution_effectivity", "supply_area_distance", "module_slots"),
               "optional_fluid": ()},
    "solar-panel": {"facings": 1, "fields": ("production",), "optional_fluid": ()},
    "accumulator": {"facings": 1, "fields": (), "optional_fluid": ()},
    "container": {"facings": 1, "fields": ("inventory_size",), "optional_fluid": ()},
}
# types whose prototype has no frozen picture (heating still applies)
NO_FROZEN_PATCH = ("solar-panel", "accumulator", "container")
# types that show one still picture: the first frame of the render
STILL_TYPES = ("storage-tank", "solar-panel", "container")


def copied(spec):
    """(type, name) of the vanilla prototype the mod copies."""
    proto = spec.get("prototype") or {}
    ptype, _, pname = (proto.get("copy") or DEFAULT_COPY[spec.get("kind", "building")]).partition("/")
    return ptype, pname


def check_prototype(spec, mod=None, force=False):
    """Stop, naming what works, when a building copies a type the mod writer cannot ship, or turns
    a type that has a single picture. Call before rendering: `kit.py all` checks first. A mod whose
    data.lua was written by hand (kit.py keeps it) passes: it sets its own graphics fields."""
    if spec.get("kind", "building") != "building":
        return
    data = Path(mod) / "data.lua" if mod else None
    if data and data.exists() and not force and not unedited(data):
        return
    ptype, pname = copied(spec)
    if ptype not in TYPES:
        raise SystemExit(f"prototype.copy: kit.py writes the graphics of {', '.join(TYPES)}, not {ptype} "
                         f"({ptype}/{pname})")
    if TYPES[ptype]["facings"] == 1 and spec.get("directions", 1) != 1:
        raise SystemExit(f"a {ptype} has one picture for every facing: drop directions: {spec['directions']}")


def lua(v, indent=""):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return f"{v:g}" if isinstance(v, float) else str(v)
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, (list, tuple)):
        return "{ " + ", ".join(lua(x, indent) for x in v) + " }"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {lua(x, indent)}" for k, x in v.items()) + " }"
    if v is None:
        return "nil"
    raise TypeError(v)


def game_version():
    """major.minor of the installed game (from data/base/info.json), else 2.0."""
    try:
        import ingame_shot
        exe = ingame_shot.find_factorio(None)
        info = json.loads((ingame_shot.find_data_dir(exe) / "base" / "info.json").read_text(encoding="utf-8"))
        return ".".join(info["version"].split(".")[:2])
    except BaseException:          # find_factorio exits when the game is missing
        return "2.0"


def four_way(spec):
    """A building rendered in all four facings (kit.py builds one model per facing)."""
    return spec.get("kind", "building") == "building" and spec.get("layout") == "tiles" \
        and spec.get("directions") == 4


def heating_energy(spec):
    """Heating a frozen-capable building needs (Space Age), or None without a `frozen:` key.
    Defaults follow vanilla: 100kW for a 3x3 machine, 200kW for the 5x5 refinery."""
    f = spec.get("frozen")
    if f is None or f is False:         # `frozen: {}` and `frozen: true` both opt in
        return None
    if isinstance(f, dict) and f.get("heating"):
        return str(f["heating"])
    W, D = spec.get("tiles", [3, 3])
    return f"{max(50, math.ceil(8 * W * D / 50) * 50)}kW"


FINAL_FIXES_HEAD = "-- Generated by tools/kit.py for a frozen spec."


def frozen_final_fixes(name, ptype, pname):
    """Space Age adds frozen pipe covers to vanilla machines in its data-updates, after data.lua
    copied the prototype; carry them over to this entity's fluid boxes at the very end."""
    return "\n".join([
        FINAL_FIXES_HEAD + " Space Age gives vanilla machines frozen pipe covers in",
        "-- data-updates, after data.lua copied the prototype: carry them over to this entity.",
        f'local e = data.raw["{ptype}"]["{name}"]',
        f'local source = data.raw["{ptype}"]["{pname}"]',
        "local function boxes(p)",
        "  local out = {}",
        "  for _, box in pairs(p.fluid_boxes or {}) do",
        '    if type(box) == "table" then',
        "      table.insert(out, box)",
        "    end",
        "  end",
        '  for _, key in pairs({ "fluid_box", "input_fluid_box", "output_fluid_box" }) do',
        "    if p[key] then",
        "      table.insert(out, p[key])",
        "    end",
        "  end",
        "  return out",
        "end",
        "if e and source then",
        "  local frozen",
        "  for _, box in pairs(boxes(source)) do",
        "    if box.pipe_covers_frozen then",
        "      frozen = box.pipe_covers_frozen",
        "      break",
        "    end",
        "  end",
        "  for _, box in pairs(boxes(e)) do",
        "    if box.pipe_covers and not box.pipe_covers_frozen then",
        "      box.pipe_covers_frozen = frozen",
        "    end",
        "  end",
        "end",
    ]) + "\n"


STAMP = "-- kit.py "


def _digest(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def stamped(text):
    """Generated Lua with a last line that lets the next build tell whether it was edited."""
    return text + f"{STAMP}{_digest(text)}: kit.py replaces this file on rebuilds until you edit it\n"


def unedited(path):
    """The file is exactly what kit.py wrote (its stamp still matches), so a rebuild may replace it."""
    text = Path(path).read_text(encoding="utf-8")
    body, _, last = text.rstrip("\n").rpartition("\n")
    return last.startswith(STAMP) and last[len(STAMP):len(STAMP) + 16] == _digest(body + "\n")


def has_remnants(spec):
    """The spec asks for the corpse a destroyed building leaves (blender/wreck.py)."""
    return spec.get("kind", "building") == "building" and spec.get("remnants") not in (None, False)


def remnants_lua(spec):
    """Lua for the corpse prototype, as vanilla's *-remnants: one still sprite on the remnants
    layer for 15 minutes. Without it the copied prototype leaves the other building's remnants."""
    W, D = spec.get("tiles", [3, 3])
    return [
        "",
        "-- What is left when it is destroyed: the wreck tools/kit.py rendered from the same model",
        "local remnants =",
        "{",
        '  type = "corpse",',
        '  name = name .. "-remnants",',
        "  icon = e.icon,",
        "  icon_size = 64,",
        '  flags = { "placeable-neutral", "building-direction-8-way", "not-on-map" },',
        "  hidden_in_factoriopedia = true,",
        '  subgroup = "production-machine-remnants",',
        '  order = "z-[" .. name .. "]",',
        f"  selection_box = {{ {{ {-W / 2:g}, {-D / 2:g} }}, {{ {W / 2:g}, {D / 2:g} }} }},",
        f"  tile_width = {int(W)},",
        f"  tile_height = {int(D)},",
        "  selectable_in_game = false,",
        "  time_before_removed = 60 * 60 * 15, -- 15 minutes, like vanilla",
        "  expires = false,",
        '  final_render_layer = "remnants",',
        "  remove_on_tile_placement = false,",
        '  animation = require(path .. name .. "-remnants-graphics").animation,',
        "}",
        "e.corpse = remnants.name",
    ]


def facing_sets():
    """Lua that gathers the four packed facings: locals animation, glow and frozen by facing."""
    return [
        "-- one model per facing: the ground plan turns with the fluid connections",
        "local sets = { north = graphics }",
        'for _, way in pairs({ "east", "south", "west" }) do',
        '  sets[way] = require(path .. name .. "-" .. way .. "-graphics")',
        "end",
        "local animation, glow, frozen = {}, { fadeout = true }, {}",
        "for way, set in pairs(sets) do",
        "  animation[way] = set.animation",
        "  frozen[way] = set.frozen_patch",
        "  if set.working_visualisations then",
        '    glow[way .. "_animation"] = set.working_visualisations[1].animation',
        "  end",
        "end",
    ]


def four_way_graphics(spec):
    """Lua that joins the four packed facings into the entity's graphics_set."""
    return facing_sets() + [
        "e.graphics_set = { animation = animation, working_visualisations = { glow } }",
        "if next(frozen) then",
        "  e.graphics_set.frozen_patch = frozen",
        "  e.graphics_set.reset_animation_when_frozen = true",
        "end",
    ]


# The first frame of each layer, for the types whose pictures are still (Sprite, Sprite4Way)
STILL = [
    "-- the first frame of each layer: this type's picture stands still",
    "local function still(animation)",
    "  local layers = {}",
    "  for i, layer in ipairs(animation.layers) do",
    "    local s = table.deepcopy(layer)",
    "    if s.filenames then",
    "      s.filename = s.filenames[1]",
    "    end",
    "    s.filenames, s.lines_per_file, s.frame_count, s.repeat_count = nil, nil, nil, nil",
    "    s.line_length, s.animation_speed, s.frames = nil, nil, nil",
    "    layers[i] = s",
    "  end",
    "  return { layers = layers }",
    "end",
]
# The animation with the working glow on top, for the pictures shown only while it works
LIT = [
    "-- the animation with its working glow on top, for the pictures shown while it works",
    "local function lit(animation, visualisations)",
    "  local layers = {}",
    "  for _, layer in ipairs(animation.layers) do",
    "    table.insert(layers, layer)",
    "  end",
    "  for _, v in ipairs(visualisations or {}) do",
    "    if v.animation then",
    "      table.insert(layers, v.animation)",
    "    end",
    "  end",
    "  return { layers = layers }",
    "end",
]


def type_graphics(spec, ptype):
    """Lua that puts the packed graphics into the fields a non-crafting type draws: its
    graphics_set, pictures, on and off animations... (TYPES). `graphics` is the north facing's,
    or the only one."""
    four = four_way(spec)
    if ptype == "mining-drill":
        lines = four_way_graphics(spec) if four else ["e.graphics_set = graphics"]
        return lines + [
            "e.graphics_set_flipped = nil",
            "e.wet_mining_graphics_set = nil              -- mining with fluid shows graphics_set too",
            "e.wet_mining_graphics_set_flipped = nil",
        ]
    if ptype == "storage-tank":
        if four:
            lines = STILL + facing_sets() + [
                "local picture = {}",
                "for way, a in pairs(animation) do",
                "  picture[way] = still(a)",
                "end",
                "e.pictures = { picture = picture, frozen_patch = next(frozen) and frozen or nil }",
            ]
        else:
            lines = STILL + ["e.pictures = { picture = still(graphics.animation), frozen_patch = graphics.frozen_patch }"]
        return lines + ["e.window_bounding_box = { { 0, 0 }, { 0, 0 } }  -- no fluid window: the copied one "
                        "is drawn for the other tank"]
    if ptype == "lab":
        return STILL + LIT + [
            "e.on_animation = lit(graphics.animation, graphics.working_visualisations)",
            "e.off_animation = still(graphics.animation)",
            "e.frozen_patch = graphics.frozen_patch",
        ]
    if ptype == "beacon":
        return [
            "-- the body always, each working visualisation while it is powered",
            'local list = { { render_layer = "object", always_draw = true, animation = graphics.animation } }',
            "for _, v in ipairs(graphics.working_visualisations or {}) do",
            '  table.insert(list, { render_layer = "object", always_draw = v.always_draw or false, '
            "animation = v.animation })",
            "end",
            "e.graphics_set = { animation_list = list, frozen_patch = graphics.frozen_patch,",
            "                   reset_animation_when_frozen = graphics.reset_animation_when_frozen }",
            "e.animation = nil",
            "e.base_picture = nil",
        ]
    if ptype == "solar-panel":
        return STILL + ["e.picture = still(graphics.animation)", "e.overlay = nil"]
    if ptype == "accumulator":
        return STILL + LIT + [
            "e.chargable_graphics.picture = still(graphics.animation)",
            "e.chargable_graphics.charge_animation = lit(graphics.animation, graphics.working_visualisations)",
            "e.chargable_graphics.discharge_animation = lit(graphics.animation, graphics.working_visualisations)",
        ]
    if ptype == "container":
        return STILL + ["e.picture = still(graphics.animation)"]
    raise ValueError(ptype)


LIGHT_PARTS = ("furnace_mouth",)
LIGHT_DEFAULTS = {"intensity": 0.4, "size": 4, "color": [1.0, 0.55, 0.2], "flicker": True}


def light_lua(spec, report, ptype):
    """`light:` in a building spec: its working glow flickers like fire and lights the ground at
    night, as vanilla's furnaces do. One light stands at the foot of each glowing part (every
    furnace_mouth, or the ids in `parts:`), placed on screen as the camera sees it: the render's
    centre is the model's ground point (0, 0.2071 D), and a metre of depth or of height is 0.71
    tiles up the screen. `light: true` takes the defaults (LIGHT_DEFAULTS)."""
    cfg = spec.get("light")
    if not cfg:
        return []
    cfg = {**LIGHT_DEFAULTS, **(cfg if isinstance(cfg, dict) else {})}
    if ptype not in CRAFTING:
        raise ValueError(f"light: only crafting machines and furnaces have a working glow to light, not {ptype}")
    if four_way(spec):
        raise ValueError("light: one facing only for now (the lights would have to turn with the facings)")
    boxes = report.get("part_boxes") or {}
    ids = cfg.get("parts") or [k for k, b in boxes.items() if b.get("type") in LIGHT_PARTS]
    if not ids:
        raise ValueError("light: no furnace_mouth in the spec; name the glowing parts in light: {parts: [...]}")
    aim = (math.sqrt(2) - 1) / 2 * float(report["tiles"][1])
    r, g, b = (float(c) for c in cfg["color"])
    lights = []
    for pid in ids:
        box = boxes.get(pid)
        if box is None:
            raise ValueError(f"light: no part {pid!r}")
        x = (box["lo"][0] + box["hi"][0]) / 2
        y = (box["lo"][1] + box["hi"][1]) / 2
        sx, sy = x, -math.sqrt(0.5) * (y - aim)           # its foot, on the ground
        lights.append(f"{{ intensity = {float(cfg['intensity']):g}, size = {float(cfg['size']):g}, "
                      f"shift = {{ {sx:.3f}, {sy:.3f} }}, color = {{ {r:g}, {g:g}, {b:g} }} }}")
    lines = ["-- the fire lights the ground while it works (spec `light:`)",
             "for _, v in pairs(e.graphics_set.working_visualisations or {}) do"]
    if cfg.get("flicker"):
        lines.append('  v.effect = "flicker"')
    lines += ["  v.light = {", *[f"    {L}," for L in lights], "  }", "  break", "end"]
    return lines


def write_mod(mod, mod_name, spec, report, force=False):
    mod = Path(mod)
    name = spec["name"]
    kind = spec.get("kind", "building")
    proto = spec.get("prototype") or {}
    check_prototype(spec, mod, force)
    ptype, pname = copied(spec)
    title = spec.get("title") or name.replace("fa-", "").replace("-", " ").capitalize()
    mod.mkdir(parents=True, exist_ok=True)
    (mod / "locale" / "en").mkdir(parents=True, exist_ok=True)

    info = mod / "info.json"
    fv = spec.get("factorio_version") or game_version()
    if not info.exists() or force or json.loads(info.read_text(encoding="utf-8")).get("factorio_version") != fv:
        info.write_text(json.dumps({
            "name": mod_name, "version": "0.1.0", "title": title,
            "author": "factorio-art-style kit", "factorio_version": fv,
            "dependencies": [f"base >= {fv}"],
            "description": f"{title}: built from a factorio-art-style spec.",
        }, indent=2) + "\n", encoding="utf-8")

    corpse = f"{name}-remnants={title} remnants\n" if has_remnants(spec) else ""
    (mod / "locale" / "en" / "locale.cfg").write_text(
        f"[entity-name]\n{name}={title}\n{corpse}\n[item-name]\n{name}={title}\n", encoding="utf-8")

    heating = heating_energy(spec) if kind == "building" else None
    fixes = mod / "data-final-fixes.lua"
    if heating and (force or not fixes.exists()
                    or fixes.read_text(encoding="utf-8").startswith(FINAL_FIXES_HEAD)):
        fixes.write_text(frozen_final_fixes(name, ptype, pname), encoding="utf-8")

    data = mod / "data.lua"
    if data.exists() and not force and not unedited(data):
        print(f"mod: kept {data}: edited, or written before kit.py stamped it (--force-mod regenerates it)")
        return
    W, D = spec.get("tiles", [3, 3])
    head = [
        f"-- Generated by tools/kit.py from the {name} spec. Edit freely: once edited, kit.py keeps",
        "-- this file (--force-mod replaces it).",
        f'local name = "{name}"',
        f'local path = "__{mod_name}__/graphics/entity/" .. name .. "/"',
        'local graphics = require(path .. name .. "-graphics")',
        "",
        f'local e = table.deepcopy(data.raw["{ptype}"]["{pname}"])',
        "e.name = name",
        'e.icon = path .. name .. "-icon.png"',
        "e.icon_size = 64",
        "e.icons = nil",
        "e.minable = { mining_time = 0.3, result = name }",
        "e.next_upgrade = nil",
        "e.fast_replaceable_group = nil",
    ]
    body = []
    if kind == "building" and ptype in CRAFTING:
        cw, cd = W / 2 - 0.3, D / 2 - 0.3
        body += [
            f"e.collision_box = {{ {{ {-cw:g}, {-cd:g} }}, {{ {cw:g}, {cd:g} }} }}",
            f"e.selection_box = {{ {{ {-W / 2:g}, {-D / 2:g} }}, {{ {W / 2:g}, {D / 2:g} }} }}",
            "e.graphics_set = graphics",
            "e.graphics_set_flipped = nil",
            "e.fixed_recipe = nil",
        ]
        cats = proto.get("crafting_categories", ["crafting", "advanced-crafting"])
        body.append(f"e.crafting_categories = {lua(cats)}")
        if "crafting_speed" in proto:
            body.append(f"e.crafting_speed = {lua(proto['crafting_speed'])}")
        if any(p.get("type") == "port" for p in spec.get("parts", [])):
            body.append("e.water_reflection = nil")          # the copied one is the other building's
        if four_way(spec):
            body += four_way_graphics(spec)
    elif kind == "building":
        body += [
            "-- the copied machine's margin between its collision box and its tile edges",
            "local margin = math.ceil(e.collision_box[2][1] * 2 - 0.01) / 2 - e.collision_box[2][1]",
            f"e.collision_box = {{ {{ {-W / 2:g} + margin, {-D / 2:g} + margin }}, "
            f"{{ {W / 2:g} - margin, {D / 2:g} - margin }} }}",
            f"e.selection_box = {{ {{ {-W / 2:g}, {-D / 2:g} }}, {{ {W / 2:g}, {D / 2:g} }} }}",
        ]
        body += [f"e.{k} = {lua(proto[k])}" for k in TYPES[ptype]["fields"] if k in proto]
        body += ["e.water_reflection = nil                   -- the copied ones are the other building's",
                 "e.integration_patch = nil"]
        body += type_graphics(spec, ptype)
        if heating and ptype in NO_FROZEN_PATCH:
            print(f"mod: a {ptype} has no frozen picture: it gets heating_energy only")
    if kind == "building":
        if has_remnants(spec):
            body += remnants_lua(spec)
        if heating:         # Space Age: freezes without heat, then shows graphics.frozen_patch
            body += ['if feature_flags["freezing"] then      -- without it the game rejects heating_energy',
                     f'  e.heating_energy = "{heating}"',
                     "end"]
        if proto.get("fluid_boxes", "none") == "none":
            if ptype in CRAFTING:
                body += ["e.fluid_boxes = nil", "e.fluid_boxes_off_when_no_fluid_recipe = nil"]
            else:
                body += [f"e.{k} = nil" for k in TYPES[ptype]["optional_fluid"]]
        # the render centre is the entity position, so the selection box top is at +D/2 on screen
        top = (report.get("screen_bounds") or {}).get("y", [0, 0])[1]
        ext = max(0.0, top - D / 2)
        if ext > 0.5:
            body.append(f"e.drawing_box_vertical_extension = {round(ext, 1):g}")
        body += light_lua(spec, report, ptype)
    elif kind == "turret":
        body += [
            "-- one rotated head animation serves every turret state; the pedestal never turns",
            "local head = graphics.animation",
            'local pedestal = require(path .. name .. "-pedestal-graphics")',
            "e.graphics_set = { base_visualisation = { animation = pedestal.animation } }",
            "e.folded_animation = head",
            "e.preparing_animation = head",
            "e.prepared_animation = head",
            "e.attacking_animation = head",
            "e.folding_animation = head",
            "e.energy_glow_animation = nil",
            "e.glow_light_intensity = nil",
        ]
    elif kind == "vehicle":
        body += [
            "e.animation = graphics.animation",
            "e.light_animation = graphics.light",
            "e.turret_animation = nil",
            "e.water_reflection = nil",
            "e.has_belt_immunity = true",
        ]
    item_lines = [
        "",
        f'local item = table.deepcopy(data.raw["item-with-entity-data"]["{pname}"] or data.raw["item"]["{pname}"]',
        '                             or data.raw["item"]["assembling-machine-2"])',
        "item.name = name",
        "item.icon = e.icon",
        "item.icon_size = 64",
        "item.icons = nil",
        "item.place_result = name",
        'item.order = (item.order or "z") .. "-z[" .. name .. "]"',
        "",
        "local recipe =",
        "{",
        '  type = "recipe",',
        "  name = name,",
        "  enabled = true,",
        "  energy_required = 1,",
        '  ingredients = { { type = "item", name = "iron-plate", amount = 10 } },',
        '  results = { { type = "item", name = name, amount = 1 } },',
        "}",
        "",
        "data:extend({ e, item, recipe })" if not (kind == "building" and has_remnants(spec))
        else "data:extend({ e, item, recipe, remnants })",
    ]
    data.write_text(stamped("\n".join(head + body + item_lines) + "\n"), encoding="utf-8")
    print(f"mod: wrote {data}")
