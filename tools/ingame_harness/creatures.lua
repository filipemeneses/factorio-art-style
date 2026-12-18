-- In-game check for a power-parasite creature, run as a scenario by tools/ingame_creatures.py.
--
-- Builds two powered networks on flat ground, out of each other's wire reach. Network A: a small pole, a medium pole, a big
-- pole and a substation in a line, fed by an energy interface, with a radar as load. Network
-- B, out of sight to the north: a big and a medium pole with their own source and load.
-- Then, in order:
--   spawn    mites around every pole of A, one tier per pole
--   latched  have they latched on? how much power do the drains take, by the network's stats?
--            screenshots: day, night and a close-up, with runners on their way and the frozen
--            peers (vanilla biters, a wriggler, our tiers) and the nest beside a biter spawner
--   fed      split-after cut to a few seconds: do they split or lay nests?
--   cut      the source of A is destroyed: do they let go?
--   refuge   do they find network B?
--   turret   a gun turret beside B: are latched mites shot, and do they leave corpses?
--   erupt    does a nest erupt near an attractive pole?
-- Writes layout.json (every check's numbers) and done.txt. config.lua is generated.

local cfg = require("config")
local OUT = cfg.out_prefix
local NAME = cfg.name
local errors = {}
local report = { checks = {}, errors = errors }

local function err(msg) errors[#errors + 1] = msg; log("fa-ingame-creatures: " .. msg) end

local A = { gen = { -23, -2 }, radar = { -18, -4 },
            poles = { { "small-electric-pole", -20.5, 0.5 }, { "medium-electric-pole", -13.5, 0.5 },
                      { "big-electric-pole", -4, 1 }, { "substation", 6, 1 } } }
-- out of wire reach of A (a big pole reaches 30 tiles), within a mite's 48-tile search
local B = { gen = { 3, -43 }, radar = { 8, -43 },
            poles = { { "big-electric-pole", 0, -40 }, { "medium-electric-pole", 6.5, -40.5 } } }
local PEERS_Y = 14
local NEST_Y = 22
local VIEW = { -28, -6, 14, 27 }        -- the main shots: x0, y0, x1, y1 in tiles

local T = { power = 10, spawn = 120, runners = 420, latched = 640, drain = 1000, split = 1010, fed = 1650, cut = 1660,
            flee = 2050, refuge = 3200, turret = 3210, shot_turret = 3800, erupt = 3820, ground = 3830,
            done = 3860 }

local function surface() return game.surfaces[1] end

local function prepare_ground(s, x0, y0, x1, y1)
  s.request_to_generate_chunks({ 0, 0 }, math.ceil(math.max(-x0, x1, -y0, y1) / 32) + 1)
  s.force_generate_chunk_requests()
  local area = { { x0, y0 }, { x1, y1 } }
  for _, e in pairs(s.find_entities_filtered { area = area }) do
    if e.valid and e.type ~= "character" then e.destroy() end
  end
  s.destroy_decoratives { area = area }
  local tiles = {}
  for x = math.floor(x0), math.ceil(x1) - 1 do
    for y = math.floor(y0), math.ceil(y1) - 1 do tiles[#tiles + 1] = { name = cfg.tile, position = { x, y } } end
  end
  s.set_tiles(tiles)
end

local function network(s, net, tag)
  local f = game.forces.player
  local gen = s.create_entity { name = "electric-energy-interface", position = net.gen, force = f }
  gen.power_production = 1e9 / 60
  gen.electric_buffer_size = 1e9
  s.create_entity { name = "radar", position = net.radar, force = f }
  local poles = {}
  for i, p in ipairs(net.poles) do
    -- raise_built, as a player or robot building it would: the mod tracks poles by that event
    local e = s.create_entity { name = p[1], position = { p[2], p[3] }, force = f, raise_built = true }
    if not e then err(tag .. ": could not place " .. p[1]) end
    if e then e.get_wire_connector(defines.wire_connector_id.pole_copper, true).disconnect_all() end
    poles[i] = e
    if i > 1 and e and poles[i - 1] then
      local a = e.get_wire_connector(defines.wire_connector_id.pole_copper, true)
      local b = poles[i - 1].get_wire_connector(defines.wire_connector_id.pole_copper, true)
      a.connect_to(b, false)
    end
  end
  return gen, poles
end

local function freeze(e)
  if e then
    e.disabled_by_script = true
    if e.commandable then pcall(function() e.commandable.set_command { type = defines.command.stop, distraction = defines.distraction.none } end) end
  end
  return e
end

local function status()
  return remote.call(NAME, "status")
end

-- energy the drains took over the last five seconds, by the network's own statistics
local function drain_flow(pole)
  if not (pole and pole.valid) then return nil end
  local stats = pole.electric_network_statistics
  local out = {}
  for _, t in ipairs(cfg.tiers) do
    local ok, v = pcall(function()
      return stats.get_flow_count { name = t .. "-drain", category = "input",
                                    precision_index = defines.flow_precision_index.five_seconds, count = false }
    end)
    out[t] = ok and v or ("error: " .. tostring(v))
  end
  return out
end

local function count(name)
  return surface().count_entities_filtered { name = name }
end

local function corpses()
  local n = 0
  for _, t in ipairs(cfg.tiers) do n = n + count(t .. "-corpse") end
  return n
end

local function check(key, extra)
  local st = status()
  st.tick = game.tick
  for k, v in pairs(extra or {}) do st[k] = v end
  report.checks[key] = st
  log("fa-ingame-creatures: " .. key .. " " .. helpers.table_to_json(st))
end

local function shot(path, view, zoom, daytime)
  local ppt = 32 * zoom
  local function even(v) return 2 * math.ceil(v / 2) end
  game.take_screenshot {
    surface = surface(), position = { (view[1] + view[3]) / 2, (view[2] + view[4]) / 2 },
    resolution = { even((view[3] - view[1]) * ppt), even((view[4] - view[2]) * ppt) }, zoom = zoom,
    path = OUT .. path, daytime = daytime, show_entity_info = false, show_gui = false,
    anti_alias = false, quality = 100, force_render = true, hide_clouds = true,
  }
end

local function spawn_around(pole, tier, n, dist)
  for k = 1, n do
    local a = 2 * math.pi * (k - 0.5) / n + 0.4
    remote.call(NAME, "spawn", 1, { pole.position.x + math.cos(a) * dist, pole.position.y + math.sin(a) * dist }, tier)
  end
end

script.on_init(function()
  local s = surface()
  s.freeze_daytime = true
  s.daytime = 0
  s.peaceful_mode = false
  game.map_settings.enemy_expansion.enabled = false
  game.map_settings.pollution.enabled = false
  game.forces.enemy.set_cease_fire(game.forces.player, true)
  game.forces.player.set_cease_fire(game.forces.enemy, true)
  game.forces.enemy.kill_all_units()
  prepare_ground(s, -60, -60, 60, 60)
end)

script.on_event(defines.events.on_player_created, function(e)
  local p = game.get_player(e.player_index)
  if p.character then p.character.destroy() end
  p.set_controller { type = defines.controllers.spectator }
  p.teleport({ -6, 8 }, surface())
  p.zoom = 1
end)

script.on_event(defines.events.on_tick, function(e)
  local t = e.tick
  local s = surface()
  if t == T.power then
    if not remote.interfaces[NAME] then
      err("the mod has no remote interface '" .. NAME .. "'")
      return
    end
    remote.call(NAME, "configure", { spawning = false })    -- only what this test places
    storage.genA, storage.polesA = network(s, A, "A")
    storage.genB, storage.polesB = network(s, B, "B")
  elseif t == T.spawn then
    -- Give the networks time to report production before the first search.
    -- Otherwise every mite starts a random wander on the first tick.
    local tiers = #cfg.tiers
    for i, pole in ipairs(storage.polesA) do
      if pole then spawn_around(pole, math.min(i <= 2 and 1 or i - 1, tiers), i == 3 and 4 or 3, 5) end
    end
    -- frozen peers for the side-by-side shots, left to right: vanilla, then ours
    local x = -24
    for _, name in ipairs(cfg.peers) do
      if prototypes.entity[name] then
        freeze(s.create_entity { name = name, position = { x, PEERS_Y }, force = "enemy" })
        x = x + 4
      end
    end
    for _, tier in ipairs(cfg.tiers) do
      freeze(s.create_entity { name = tier, position = { x, PEERS_Y }, force = NAME .. "s" })
      x = x + 4
    end
    remote.call(NAME, "nest", 1, { -10, NEST_Y })
    freeze(s.create_entity { name = "biter-spawner", position = { 4, NEST_Y + 0.5 }, force = "enemy" })
    storage.peer_box = { -26, PEERS_Y - 2, x - 2, PEERS_Y + 2 }
  elseif t == T.runners then
    -- on their way to the small pole at screenshot time
    for k = 0, 2 do remote.call(NAME, "spawn", 1, { -27 + k * 0.8, 6 + k * 1.6 }, 1) end
  elseif t == T.latched then
    check("latched", { network_a = storage.polesA[3].electric_network_id, network_b = storage.polesB[1].electric_network_id })
    shot("day.png", VIEW, 2, 0)
    shot("night.png", VIEW, 2, 0.5)
    shot("close.png", { -9, -3, 1, 4 }, 4, 0)
    shot("close-night.png", { -9, -3, 1, 4 }, 4, 0.5)
    shot("nest.png", { -16, NEST_Y - 5, 10, NEST_Y + 4 }, 2, 0)
    shot("nest-night.png", { -16, NEST_Y - 5, 10, NEST_Y + 4 }, 2, 0.5)
  elseif t == T.drain then
    -- six seconds without new latches, so the five-second window holds only steady feeding
    check("drain", { flow = drain_flow(storage.polesA[3]) })
  elseif t == T.split then
    remote.call(NAME, "configure", { ["split-after"] = 5 })
  elseif t == T.fed then
    check("fed")
    remote.call(NAME, "configure", { ["split-after"] = 100000 })
    shot("fed.png", VIEW, 2, 0)
  elseif t == T.cut then
    if storage.genA and storage.genA.valid then storage.genA.destroy() end
  elseif t == T.flee then
    check("cut")
  elseif t == T.refuge then
    check("refuge")
    shot("refuge.png", { -12, -48, 16, -32 }, 2, 0)
  elseif t == T.turret then
    -- Isolate the attached targets. Walkers get priority and can absorb
    -- the entire burst, leaving corpses even if no feeder was hit.
    for _, u in pairs(s.find_entities_filtered { type = "unit", force = NAME .. "s",
                                                position = { 0, -40 }, radius = 30 }) do
      u.destroy()
    end
    storage.corpses_before = corpses()
    local tur = s.create_entity { name = "gun-turret", position = { -3, -36 }, force = "player" }
    tur.insert { name = "uranium-rounds-magazine", count = 50 }
  elseif t == T.shot_turret then
    check("turret", { corpses_before = storage.corpses_before, corpses_after = corpses() })
    shot("turret.png", { -12, -48, 16, -32 }, 2, 0)
  elseif t == T.erupt then
    remote.call(NAME, "configure", { ["nests-per-area"] = 100 })   -- the test has laid nests everywhere
    local id = remote.call(NAME, "erupt")
    report.erupt = id ~= nil
  elseif t == T.ground then
    -- bare ground under the peers for the brightness comparison
    local b = storage.peer_box
    shot("peers.png", b, 2, 0)
  elseif t == T.ground + 4 then
    local b = storage.peer_box
    for _, ent in pairs(s.find_entities_filtered { area = { { b[1], b[2] }, { b[3], b[4] } } }) do
      if ent.type ~= "character" then ent.destroy() end
    end
  elseif t == T.ground + 8 then
    shot("ground.png", storage.peer_box, 2, 0)
  elseif t == T.done then
    report.peer_box = storage.peer_box
    report.peers = cfg.peers
    report.tiers = cfg.tiers
    helpers.write_file(OUT .. "layout.json", helpers.table_to_json(report))
    helpers.write_file(OUT .. "done.txt", "ok")
  end
end)
