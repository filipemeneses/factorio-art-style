-- Power parasite: creatures that never attack. They scuttle to the nearest live electric pole,
-- latch on at its foot and drain a flat amount of power through an invisible consumer on the
-- pole's own force (it shows in the power statistics under the creature's name). Fed long
-- enough, a creature splits or lays a nest; cut the power and they let go and wander off to
-- find another line. Nests erupt near poles that draw them: big poles and substations on long,
-- busy, unguarded lines, away from players.
--
-- Copied into the mod as control.lua by tools/creature_kit.py; config.lua (generated from the
-- spec) names the creature, its tiers and the numbers below.

local C = require("config")
local B = C.behavior or {}
local NAME = C.name
local FORCE = NAME .. "s"
local NEST = NAME .. "-nest"
local CHECK = 30                  -- ticks between feeding checks
local SQRT_HALF = math.sqrt(0.5)  -- ground depth on screen under the 45 degree camera

local tiers = C.tiers
local tier_of = {}
for i, t in ipairs(tiers) do
  tier_of[t.name] = i
  tier_of[t.name .. "-latched"] = i
end

-- how far a pole's mast or body reaches from its centre, as the creature sees it
local POLE_RADIUS = { ["small-electric-pole"] = 0.12, ["medium-electric-pole"] = 0.18,
                      ["big-electric-pole"] = 0.75, ["substation"] = 0.85 }
local POLE_PULL = { ["small-electric-pole"] = 1.0, ["medium-electric-pole"] = 1.5,
                    ["big-electric-pole"] = 3.0, ["substation"] = 4.0 }
local per_pole = B.per_pole or {}

local function setting(key)
  local o = storage.overrides and storage.overrides[key]
  if o ~= nil then return o end
  local s = settings.global[NAME .. "-" .. key]
  return s and s.value
end

local function xy(p)
  return { x = p.x or p[1], y = p.y or p[2] }
end

local function dist2(a, b)
  local dx, dy = a.x - b.x, a.y - b.y
  return dx * dx + dy * dy
end

-- ------------------------------------------------------------------------------- forces
local function setup_force()
  local f = game.forces[FORCE] or game.create_force(FORCE)
  for _, other in pairs(game.forces) do
    if other ~= f then
      f.set_cease_fire(other, true)           -- they never attack anything or anyone
      if other.name == "enemy" then
        other.set_cease_fire(f, true)         -- and biters leave them alone
      end
    end
  end
  return f
end

local function is_prey_force(force)
  return force.name ~= FORCE and force.name ~= "enemy" and force.name ~= "neutral"
end

-- ---------------------------------------------------------------------------- registry
local function add_pole(e)
  if e and e.valid and e.type == "electric-pole" and is_prey_force(e.force)
      and not storage.poles[e.unit_number] then
    storage.poles[e.unit_number] = true
    storage.pole_list[#storage.pole_list + 1] = e
  end
end

local function random_pole()
  local list = storage.pole_list
  for _ = 1, 8 do
    local n = #list
    if n == 0 then return nil end
    local i = math.random(n)
    local e = list[i]
    if e.valid then return e end
    list[i] = list[n]
    list[n] = nil
  end
end

local function init_storage()
  storage.poles = storage.poles or {}
  storage.pole_list = storage.pole_list or {}
  storage.units = storage.units or {}         -- [unit_number] = { entity, tier, target, avoid, fails }
  storage.feeding = storage.feeding or {}     -- [pole unit_number] = { pole, mites, starving, light }
  storage.nests = storage.nests or {}         -- [unit_number] = { entity, next, broods }
  storage.dead_networks = storage.dead_networks or {}
  storage.stats = storage.stats or { latched = 0, fled = 0, splits = 0, nests_laid = 0, erupted = 0, hatched = 0 }
  storage.power_cache = {}
end

script.on_init(function()
  init_storage()
  setup_force()
  for _, surface in pairs(game.surfaces) do
    for _, e in pairs(surface.find_entities_filtered({ type = "electric-pole" })) do
      add_pole(e)
    end
  end
end)

script.on_configuration_changed(function()
  init_storage()
  setup_force()
end)

script.on_event(defines.events.on_force_created, function()
  setup_force()
end)

local pole_filter = { { filter = "type", type = "electric-pole" } }
for _, ev in pairs({ "on_built_entity", "on_robot_built_entity", "script_raised_built", "script_raised_revive",
                     "on_space_platform_built_entity" }) do
  if defines.events[ev] then
    script.on_event(defines.events[ev], function(event) add_pole(event.entity) end, pole_filter)
  end
end

-- ------------------------------------------------------------------------------- power
-- Watts produced and consumed on a pole's network over the last five seconds (cached per tick).
local function network_power(pole)
  local id = pole.electric_network_id
  if not id then return 0, 0 end
  local cached = storage.power_cache[id]
  if cached and cached.tick == game.tick then return cached.out, cached.inp end
  local out, inp = 0, 0
  local ok, stats = pcall(function() return pole.electric_network_statistics end)
  if ok and stats then
    local p = defines.flow_precision_index.five_seconds
    for name in pairs(stats.output_counts) do
      out = out + stats.get_flow_count({ name = name, category = "output", precision_index = p, count = false })
    end
    for name in pairs(stats.input_counts) do
      inp = inp + stats.get_flow_count({ name = name, category = "input", precision_index = p, count = false })
    end
  end
  out, inp = out * 60, inp * 60         -- joules per tick to watts
  storage.power_cache[id] = { tick = game.tick, out = out, inp = inp }
  return out, inp
end

local function is_dead(pole)
  local id = pole.electric_network_id
  local t = id and storage.dead_networks[id]
  return t and game.tick - t < 60 * 60
end

local function capacity(pole)
  return math.min(C.directions, per_pole[pole.name] or 3)
end

local function feeding_on(pole)
  local slot = storage.feeding[pole.unit_number]
  return slot and #slot.mites or 0
end

-- --------------------------------------------------------------------------- counting
local function mite_count()
  local n = 0
  for _, rec in pairs(storage.units) do
    if rec.entity.valid then n = n + 1 end
  end
  for _, slot in pairs(storage.feeding) do n = n + #slot.mites end
  return n
end

local function can_add()
  return mite_count() < (setting("max") or 60)
end

local function choose_tier(surface)
  local evo = game.forces.enemy.get_evolution_factor(surface)
  local pick = 1
  for i, t in ipairs(tiers) do
    local need = t.min_evolution or 0
    if evo >= need and (i == 1 or math.random() < math.min(1, (evo - need) / 0.35)) then pick = i end
  end
  return pick
end

-- ------------------------------------------------------------------------------ seeking
local function find_pole(surface, position, avoid)
  local poles = surface.find_entities_filtered({ type = "electric-pole", position = position,
                                                 radius = B.seek_radius or 48 })
  local best, bd
  for _, p in pairs(poles) do
    if is_prey_force(p.force) and p.electric_network_id and p.electric_network_id ~= avoid and not is_dead(p)
        and feeding_on(p) < capacity(p) and network_power(p) > 0 then
      local d = dist2(p.position, position)
      if not bd or d < bd then best, bd = p, d end
    end
  end
  return best
end

local function seek(rec)
  local u = rec.entity
  if not u.valid then return end
  -- A previously drained line becomes eligible again after its cooldown.
  if rec.avoid and not storage.dead_networks[rec.avoid] then rec.avoid = nil end
  local pole = find_pole(u.surface, u.position, rec.avoid)
  rec.target = pole
  if pole then
    rec.fails = 0
    local dx, dy = u.position.x - pole.position.x, u.position.y - pole.position.y
    local distance = math.max(0.01, math.sqrt(dx * dx + dy * dy))
    local offset = ((POLE_RADIUS[pole.name] or 0.5) + 1.25) / distance
    u.commandable.set_command({
      type = defines.command.go_to_location,
      -- Aim for walkable ground on the approach side, outside the mast.
      destination = { x = pole.position.x + dx * offset, y = pole.position.y + dy * offset },
      radius = 0.45,
      distraction = defines.distraction.none,
      pathfind_flags = { prefer_straight_paths = true },
    })
  else
    rec.fails = (rec.fails or 0) + 1
    u.commandable.set_command({ type = defines.command.wander, radius = 12, distraction = defines.distraction.none,
                                ticks_to_wait = 240 + math.random(240) })
  end
end

local function new_unit(surface, tier, position, avoid)
  local name = tiers[tier].name
  local pos = surface.find_non_colliding_position(name, position, 6, 0.3) or position
  local u = surface.create_entity({ name = name, position = pos, force = FORCE })
  if not u then return nil end
  local rec = { entity = u, tier = tier, fails = 0, avoid = avoid }
  storage.units[u.unit_number] = rec
  seek(rec)
  return rec
end

-- ------------------------------------------------------------------------------ latching
local DIRS = C.directions
local function direction_index(fx, fy)
  -- facing (fx, fy) in game coordinates (y down) -> 0..DIRS-1, 0 = north, clockwise
  local o = math.atan2(fx, -fy) / (2 * math.pi)
  return math.floor(o * DIRS + 0.5) % DIRS
end

local function update_light(slot, satisfaction)
  local n = #slot.mites
  if n == 0 then
    if slot.light and slot.light.valid then slot.light.destroy() end
    slot.light = nil
    return
  end
  local t = tiers[slot.mites[1].tier]
  if not (slot.light and slot.light.valid) then
    local hex = t.glow_tint
    slot.light = rendering.draw_light({
      sprite = "utility/light_medium", surface = slot.pole.surface, target = slot.pole,
      color = { r = tonumber(hex:sub(2, 3), 16) / 255, g = tonumber(hex:sub(4, 5), 16) / 255,
                b = tonumber(hex:sub(6, 7), 16) / 255 },
      intensity = 0.3, scale = 1, minimum_darkness = 0.2,
    })
  end
  -- a cluster glows brighter, and flickers with the current it draws
  slot.light.intensity = math.min(1, (0.15 + 0.12 * n) * satisfaction * (0.8 + 0.4 * math.random()))
  slot.light.scale = 0.8 + 0.35 * n
end

local function latch(rec, pole)
  local u = rec.entity
  local slot = storage.feeding[pole.unit_number]
  if not slot then
    slot = { pole = pole, mites = {}, starving = 0 }
    storage.feeding[pole.unit_number] = slot
  end
  if #slot.mites >= capacity(pole) then
    rec.target = nil
    seek(rec)
    return
  end
  local t = tiers[rec.tier]
  -- face the pole from where it arrived, spread around the foot of the pole
  local dx, dy = u.position.x - pole.position.x, u.position.y - pole.position.y
  -- Space the available poses evenly, then choose the nearest vacant one.
  -- Checking the rendered heading prevents two arrivals snapping to the same spot.
  local taken = {}
  for _, m in pairs(slot.mites) do taken[m.dir] = true end
  local wanted = direction_index(-dx, -dy)
  local count = capacity(pole)
  local dir, best = wanted, math.huge
  for i = 0, count - 1 do
    local d = math.floor(i * DIRS / count + 0.5)
    local gap = math.abs((d - wanted + DIRS / 2) % DIRS - DIRS / 2)
    if not taken[d] and gap < best then dir, best = d, gap end
  end
  local th = dir * 2 * math.pi / DIRS        -- heading of the sprite, clockwise from north
  -- the render puts the pole's surface `wall` tiles ahead on the ground; on screen that is
  -- (sin th, -cos th * sqrt(1/2)) in game tiles
  local wall = C.feed.wall * t.scale
  local fx, fy = math.sin(th), -math.cos(th) * SQRT_HALF
  local fl = math.sqrt(fx * fx + fy * fy)
  local r = POLE_RADIUS[pole.name] or 0.3
  local pos = { x = pole.position.x - fx * (wall + r / fl), y = pole.position.y - fy * (wall + r / fl) }
  local health = u.health
  local latched = pole.surface.create_entity({ name = t.name .. "-latched", position = pos, force = FORCE })
  if not latched then return end
  latched.graphics_variation = dir + 1
  latched.health = health
  local drain = pole.surface.create_entity({ name = t.name .. "-drain", position = pole.position, force = pole.force })
  if drain then drain.energy = 0 end
  storage.units[u.unit_number] = nil
  u.destroy()
  slot.mites[#slot.mites + 1] = { latched = latched, drain = drain, tier = rec.tier, fed = 0, dir = dir }
  storage.stats.latched = storage.stats.latched + 1
end

local function detach_all(slot, avoid)
  for _, m in pairs(slot.mites) do
    if m.drain and m.drain.valid then m.drain.destroy() end
    if m.latched.valid then
      local surface, pos, health = m.latched.surface, m.latched.position, m.latched.health
      m.latched.destroy()
      local rec = new_unit(surface, m.tier, pos, avoid)
      storage.stats.fled = storage.stats.fled + 1
      if rec then
        rec.entity.health = health
      end
    end
  end
  slot.mites = {}
  update_light(slot, 0)
end

-- --------------------------------------------------------------------------- reproducing
local function nests_near(surface, position, radius)
  return surface.count_entities_filtered({ name = NEST, position = position, radius = radius })
end

local function place_nest(surface, around, min_d, max_d)
  for _ = 1, 6 do
    local a = math.random() * 2 * math.pi
    local d = min_d + math.random() * (max_d - min_d)
    local p = { x = around.x + math.cos(a) * d, y = around.y + math.sin(a) * d }
    local pos = surface.find_non_colliding_position(NEST, p, 4, 0.5)
    if pos then
      local nest = surface.create_entity({ name = NEST, position = pos, force = FORCE })
      if nest then
        nest.graphics_variation = math.random(C.nest.variations)
        storage.nests[nest.unit_number] = { entity = nest, next = game.tick + 120, broods = 0 }
        return nest
      end
    end
  end
end

local function reproduce(slot, m)
  if not can_add() then return end
  local pole = slot.pole
  local limit = setting("nests-per-area") or B.nests_per_area or 2
  if math.random() < (B.egg_chance or 0.5) and nests_near(pole.surface, pole.position, 24) < limit then
    if place_nest(pole.surface, pole.position, 3, 6) then storage.stats.nests_laid = storage.stats.nests_laid + 1 end
  else
    new_unit(pole.surface, m.tier, m.latched.position)    -- it splits in two
    storage.stats.splits = storage.stats.splits + 1
  end
end

-- ------------------------------------------------------------------------------- ticks
local function feed_tick()
  local split = (setting("split-after") or B.split_after or 120) * 60
  for id, slot in pairs(storage.feeding) do
    local pole = slot.pole
    if not pole.valid then
      detach_all(slot, nil)
      storage.feeding[id] = nil
    else
      local delivered, wanted = 0, 0
      for i = #slot.mites, 1, -1 do
        local m = slot.mites[i]
        if not m.latched.valid then
          if m.drain and m.drain.valid then m.drain.destroy() end
          table.remove(slot.mites, i)
        elseif m.drain and m.drain.valid then
          delivered = delivered + m.drain.energy
          wanted = wanted + tiers[m.tier].drain_w * CHECK / 60
          m.drain.energy = 0
        end
      end
      if #slot.mites == 0 then
        update_light(slot, 0)
        storage.feeding[id] = nil
      else
        local sat = wanted > 0 and delivered / wanted or 0
        slot.starving = sat < 0.05 and slot.starving + 1 or 0
        if slot.starving >= 3 then
          -- the line went dead: let go and look for live current elsewhere
          local net = pole.electric_network_id
          if net then storage.dead_networks[net] = game.tick end
          detach_all(slot, net)
          storage.feeding[id] = nil
        else
          for _, m in pairs(slot.mites) do
            if sat > 0.5 then m.fed = m.fed + CHECK * sat end
            if m.fed >= split then
              m.fed = 0
              reproduce(slot, m)
            end
          end
          update_light(slot, math.min(sat, 1))
        end
      end
    end
  end
end

local function nest_tick()
  local hatch = (B.hatch_after or 240) * 60
  for id, n in pairs(storage.nests) do
    local nest = n.entity
    if not nest.valid then
      storage.nests[id] = nil
    elseif game.tick >= n.next then
      n.next = game.tick + math.floor(hatch * (0.75 + 0.5 * math.random()))
      -- hatch only while there is live current nearby to feed on
      if can_add() and find_pole(nest.surface, nest.position, nil) then
        for _ = 1, math.random(B.brood_min or 1, B.brood_max or 3) do
          if not can_add() then break end
          if new_unit(nest.surface, choose_tier(nest.surface), nest.position) then
            storage.stats.hatched = storage.stats.hatched + 1
          end
        end
        n.broods = n.broods + 1
      end
    end
  end
end

local function within_reach(rec, pole)
  local reach = (POLE_RADIUS[pole.name] or 0.5) + 2.0
  return dist2(rec.entity.position, pole.position) <= reach * reach
end

-- A crowd can keep the pathfinder from completing its final step indefinitely.
-- Collect arrivals first so latching can safely remove them from storage.units.
script.on_nth_tick(15, function()
  local arrivals = {}
  for _, rec in pairs(storage.units) do
    local p = rec.target
    if rec.entity.valid and p and p.valid then
      if is_dead(p) or feeding_on(p) >= capacity(p) then
        seek(rec)
      elseif within_reach(rec, p) then
        arrivals[#arrivals + 1] = rec
      end
    end
  end
  for _, rec in ipairs(arrivals) do latch(rec, rec.target) end
end)

local function unit_tick()
  for id, rec in pairs(storage.units) do
    if not rec.entity.valid then
      storage.units[id] = nil
    elseif rec.fails > (B.give_up or 8) then
      rec.entity.destroy()                    -- burrows away
      storage.units[id] = nil
    elseif not (rec.target and rec.target.valid) and rec.fails == 0 then
      seek(rec)
    end
  end
  for net, t in pairs(storage.dead_networks) do
    if game.tick - t > 60 * 60 then storage.dead_networks[net] = nil end
  end
end

local function score(pole)
  local surface = pole.surface
  local out, inp = network_power(pole)
  if out <= 0 or is_dead(pole) then return 0 end
  if surface.count_entities_filtered({ type = "character", position = pole.position, radius = 32 }) > 0 then return 0 end
  local s = POLE_PULL[pole.name] or 1.5
  -- long cross-country lines
  local con = pole.get_wire_connector(defines.wire_connector_id.pole_copper, false)
  if con then
    for _, c in pairs(con.connections) do
      local o = c.target.owner
      if o.valid and dist2(o.position, pole.position) > 20 * 20 then s = s + 0.75 end
    end
  end
  -- unguarded and remote
  local turrets = surface.count_entities_filtered({ position = pole.position, radius = 30, force = pole.force,
    type = { "ammo-turret", "electric-turret", "fluid-turret", "artillery-turret" } })
  s = s * (turrets == 0 and 2 or 0.2)
  if surface.count_entities_filtered({ position = pole.position, radius = 12, force = pole.force }) < 6 then s = s * 1.5 end
  -- busy networks draw them: high consumption
  s = s * math.min(3, 0.6 + inp / 20e6)
  if nests_near(surface, pole.position, 40) >= (setting("nests-per-area") or B.nests_per_area or 2) then return 0 end
  return s
end

local function erupt()
  local best, bs
  for _ = 1, 12 do
    local p = random_pole()
    if p then
      local s = score(p)
      if s > 0 and (not bs or s > bs) then best, bs = p, s end
    end
  end
  if best then
    local nest = place_nest(best.surface, best.position, 10, 18)
    if nest then storage.stats.erupted = storage.stats.erupted + 1 end
    return nest
  end
end

local function spawn_tick()
  if setting("spawning") == false then return end
  if not can_add() then return end
  local interval = (setting("spawn-interval") or B.spawn_interval or 180) * 60
  if math.random() > 600 / interval then return end
  erupt()
end

script.on_nth_tick(CHECK, feed_tick)
script.on_nth_tick(60, nest_tick)
script.on_nth_tick(300, unit_tick)
script.on_nth_tick(600, spawn_tick)

script.on_event(defines.events.on_ai_command_completed, function(event)
  local rec = storage.units[event.unit_number]
  if not rec or not rec.entity.valid then return end
  local pole = rec.target
  if pole and pole.valid then
    if within_reach(rec, pole) and not is_dead(pole) then
      latch(rec, pole)
      return
    end
  end
  seek(rec)
end)

-- a latched creature leaves its body facing the pole, like one that died running
script.on_event(defines.events.on_entity_died, function(event)
  local e = event.entity
  local i = tier_of[e.name]
  if not i or e.type ~= "simple-entity-with-force" then return end
  if event.cause and event.cause.valid and event.cause.type == "ammo-turret" then
    storage.stats.turret_kills = (storage.stats.turret_kills or 0) + 1
  end
  -- corpses come in 16 directions whatever the sheets have (a quick build has 4)
  local dir = math.floor(((e.graphics_variation or 1) - 1) * 16 / DIRS)
  e.surface.create_entity({ name = tiers[i].name .. "-corpse", position = e.position, direction = dir })
end, { { filter = "type", type = "simple-entity-with-force" } })

-- for tests and scenarios
remote.add_interface(NAME, {
  -- override map settings for tests and scenarios: { spawning = false, ["split-after"] = 5 };
  -- a nil value hands the key back to the map setting
  configure = function(t)
    storage.overrides = storage.overrides or {}
    for k, v in pairs(t) do storage.overrides[k] = v end
  end,
  spawn = function(surface, position, tier)
    surface = game.get_surface(surface)
    local rec = new_unit(surface, tier or 1, xy(position))
    return rec and rec.entity.unit_number
  end,
  nest = function(surface, position)
    surface = game.get_surface(surface)
    local n = place_nest(surface, xy(position), 0, 1)
    return n and n.unit_number
  end,
  -- a nest erupts near the most attractive pole now, as spawning would (ignores the setting)
  erupt = function()
    local n = erupt()
    return n and n.unit_number
  end,
  -- every nest hatches on its next check
  hatch_now = function()
    for _, n in pairs(storage.nests) do n.next = game.tick end
  end,
  status = function()
    local latched, units, nests, drain = 0, 0, 0, 0
    for _, slot in pairs(storage.feeding) do
      latched = latched + #slot.mites
      for _, m in pairs(slot.mites) do drain = drain + tiers[m.tier].drain_w end
    end
    for _, rec in pairs(storage.units) do if rec.entity.valid then units = units + 1 end end
    for _, n in pairs(storage.nests) do if n.entity.valid then nests = nests + 1 end end
    local out = { latched = latched, walking = units, nests = nests, drain_w = drain, poles = {} }
    for k, v in pairs(storage.stats) do out[k == "latched" and "total_latches" or k] = v end
    for _, slot in pairs(storage.feeding) do
      if slot.pole.valid and #slot.mites > 0 then
        out.poles[#out.poles + 1] = { name = slot.pole.name, x = slot.pole.position.x, y = slot.pole.position.y,
                                      mites = #slot.mites }
      end
    end
    return out
  end,
})
