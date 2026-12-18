-- In-game screenshot harness, run as a scenario by tools/ingame_shot.py.
--
-- Places your entities in a row next to vanilla comparison buildings on flat ground, powers and
-- feeds them so they are actually working, then takes day, night and animation screenshots with
-- game.take_screenshot, plus a bare-ground shot after removing them (the report diffs against it).
-- With cfg.destroyed every placed entity dies early in the warmup, so the shots show the corpses
-- (remnants) each one leaves, after the explosions have cleared.
-- Writes layout.json (positions, sizes, status) and done.txt when finished. ingame_shot.py
-- generates config.lua next to this file.

local cfg = require("config")
local setup = cfg.has_setup and require("setup") or nil   -- require only works at load time
local OUT = cfg.out_prefix
local BOTTOM = 2          -- every entity's south edge sits on this y, so heights compare directly
local GAP = 4             -- tiles between entities: room for each shadow without overlap
local errors = {}

local function err(msg) errors[#errors + 1] = msg; log("fa-ingame-shot: " .. msg) end

local function status_name(s)
  if s == nil then return "none" end
  for k, v in pairs(defines.entity_status) do if v == s then return k end end
  return tostring(s)
end

-- Entities a mod created, for when no --entity was given and none is named like the mod.
local function discover(mod)
  local found = {}
  for name, p in pairs(prototypes.entity) do
    local ok, h = pcall(prototypes.get_history, p.type, name)
    if ok and h and h.created == mod and p.items_to_place_this and #p.items_to_place_this > 0 then
      found[#found + 1] = name
    end
  end
  table.sort(found)
  while #found > 8 do table.remove(found) end
  return found
end

local function plan()
  local list = {}
  for _, n in ipairs(cfg.compare) do
    if prototypes.entity[n] then list[#list + 1] = { name = n, role = "compare", direction = "north" }
    else err("comparison entity '" .. n .. "' does not exist") end
  end
  local names = {}
  for _, n in ipairs(cfg.entities) do
    if prototypes.entity[n] then names[#names + 1] = n else err("entity '" .. n .. "' does not exist") end
  end
  if #cfg.entities == 0 then
    if prototypes.entity[cfg.mod] then names = { cfg.mod } else names = discover(cfg.mod) end
    if #names == 0 then err("no entity named '" .. cfg.mod .. "' and none found that the mod created; pass --entity") end
  end
  for _, n in ipairs(names) do
    local p = prototypes.entity[n]
    local ok, rotatable = pcall(function() return p.supports_direction end)
    local dirs = (ok and rotatable == false) and { "north" } or cfg.directions
    for _, d in ipairs(dirs) do list[#list + 1] = { name = n, role = "subject", direction = d } end
  end
  return list
end

-- Machines that cannot take --recipe (a different crafting category) get one that works with a
-- single fluid input, so a vanilla comparison building is working too.
local FALLBACK_RECIPE = { ["oil-refinery"] = "basic-oil-processing" }

local function feed(e)
  -- Recipe, ingredients, fuel. Everything is pcall'd: entity types differ in what they accept.
  -- --recipe only fills an empty machine. This runs again every 15 ticks, and setting a recipe
  -- the machine cannot craft clears the one a --setup file chose.
  local has, current = pcall(function() return e.get_recipe() end)
  if e.type == "assembling-machine" and cfg.recipe ~= "" and not (has and current) then
    pcall(function() e.set_recipe(cfg.recipe) end)
  end
  if e.type == "assembling-machine" and FALLBACK_RECIPE[e.name] and not e.get_recipe() then
    pcall(function() e.set_recipe(FALLBACK_RECIPE[e.name]) end)
  end
  local ok, recipe = pcall(function() return e.get_recipe() end)
  if ok and recipe then
    for _, ing in pairs(recipe.ingredients) do
      if ing.type == "item" then
        pcall(function() e.insert { name = ing.name, count = math.max(1, ing.amount) * 50 } end)
      else
        pcall(function() e.insert_fluid { name = ing.name, amount = 1000 } end)
      end
    end
    -- Keep it running through the animation: one insert runs dry in seconds and an assembling
    -- machine's loop stops while it waits. Take the products away so a full output cannot stop it.
    if e.type == "assembling-machine" then
      pcall(function()
        for i = 1, #e.fluidbox do
          local proto = e.fluidbox.get_prototype(i)
          if proto.production_type == "output" then e.fluidbox[i] = nil end
        end
        e.get_output_inventory().clear()
      end)
    end
  end
  if e.type == "furnace" then pcall(function() e.insert { name = cfg.furnace_input, count = 100 } end) end
  pcall(function() if e.prototype.burner_prototype then e.insert { name = cfg.fuel, count = 50 } end end)
end

local function prepare_ground(s, x0, y0, x1, y1)
  local radius = math.ceil(math.max(math.abs(x0), math.abs(x1), math.abs(y0), math.abs(y1)) / 32) + 1
  s.request_to_generate_chunks({ 0, 0 }, radius)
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
  if not pcall(function() s.set_tiles(tiles) end) then
    err("tile '" .. cfg.tile .. "' could not be placed; using grass-1")
    for _, t in pairs(tiles) do t.name = "grass-1" end
    s.set_tiles(tiles)
  end
end

-- The surface everything is built on: Nauvis, or a planet's own surface with --planet (on Aquilo
-- buildings that need heating freeze, and their frozen_patch shows).
local function stage()
  return game.surfaces[storage.surface or 1]
end

script.on_init(function()
  local s = game.surfaces[1]
  if cfg.planet ~= "" then
    local planet = game.planets[cfg.planet]
    if planet then
      s = planet.surface or planet.create_surface()
      storage.surface = s.index
    else
      err("planet '" .. cfg.planet .. "' does not exist; staying on " .. s.name)
    end
  end
  s.freeze_daytime = true
  s.daytime = 0
  game.forces.enemy.kill_all_units()

  local list = plan()
  -- Row layout, left to right, bottoms aligned on BOTTOM.
  local x, top = 0, BOTTOM
  for _, it in ipairs(list) do
    local p = prototypes.entity[it.name]
    local w, h = p.tile_width, p.tile_height
    if it.direction == "east" or it.direction == "west" then w, h = h, w end
    it.left, it.right, it.top = x, x + w, BOTTOM - h
    it.tile = { w, h }
    x = x + w + GAP
    top = math.min(top, it.top)
  end
  local width = math.max(0, x - GAP)
  -- Odd-width rows otherwise start half a tile off grid. Factorio then snaps
  -- buildings away from the boxes used for motion probes and shadow metrics.
  local origin = -math.floor(width / 2)
  for _, it in ipairs(list) do it.left, it.right = it.left + origin, it.right + origin end

  -- Screenshot frame: room above for tall sprites, to the east for shadows.
  local fx0, fx1 = origin - 2, origin + width + 4
  local fy0 = top - math.max(2, (BOTTOM - top) * 0.5)
  local fy1 = BOTTOM + 1.5
  -- Power row sits below the frame: substations every 12 tiles, each fed by its own interface.
  local power_y = BOTTOM + 6
  prepare_ground(s, fx0 - 12, fy0 - 12, fx1 + 12, power_y + 12)

  local f = game.forces.player
  pcall(function() f.research_all_technologies() end)     -- every recipe is available to every machine
  for _, it in ipairs(list) do
    local pos = { (it.left + it.right) / 2, (it.top + BOTTOM) / 2 }
    local e = s.create_entity { name = it.name, position = pos, direction = defines.direction[it.direction],
                                force = f, raise_built = true }
    if e then
      it.entity = e
      it.placed = true
      it.position = { e.position.x, e.position.y }
      feed(e)
      if setup and it.role == "subject" then
        local ok, msg = pcall(setup, e, it)
        if not ok then err("setup.lua failed on " .. it.name .. ": " .. tostring(msg)) end
      end
    else
      err("could not place " .. it.name .. " facing " .. it.direction)
    end
  end
  for px = fx0, fx1 + 12, 12 do
    local sx = math.floor(px)
    s.create_entity { name = "substation", position = { sx, power_y }, force = f }
    local eei = s.create_entity { name = "electric-energy-interface", position = { sx, power_y + 3 }, force = f }
    if eei then eei.power_production = 1e12; eei.electric_buffer_size = 1e12 end
  end

  local zoom = cfg.zoom
  local ppt = 32 * zoom
  local function even(v) return 2 * math.ceil(v / 2) end
  storage.list = list
  storage.area = { { fx0 - 2, fy0 - 2 }, { fx1 + 2, fy1 + 2 } }
  storage.shot = {
    zoom = zoom, ppt = ppt,
    center = { (fx0 + fx1) / 2, (fy0 + fy1) / 2 },
    resolution = { even((fx1 - fx0) * ppt), even((fy1 - fy0) * ppt) },
  }
end)

script.on_event(defines.events.on_player_created, function(e)
  local p = game.get_player(e.player_index)
  if p.character then p.character.destroy() end
  p.set_controller { type = defines.controllers.spectator }
  local c = storage.shot and storage.shot.center or { 0, 0 }
  p.teleport(c, stage())
  p.zoom = 1
end)

local function shot(path, daytime)
  local sh = storage.shot
  game.take_screenshot {
    surface = stage(), position = sh.center, resolution = sh.resolution, zoom = sh.zoom,
    path = OUT .. path, daytime = daytime, show_entity_info = false, show_gui = false,
    anti_alias = false, quality = 100, force_render = true, hide_clouds = true,
  }
end

local function write_layout()
  local ents = {}
  for _, it in ipairs(storage.list) do
    local e = it.entity
    local status = (e and e.valid) and status_name(e.status) or "not placed"
    if it.died then status = it.corpse and ("destroyed: " .. it.corpse) or "destroyed: no corpse" end
    ents[#ents + 1] = {
      name = it.name, role = it.role, direction = it.direction, tile = it.tile,
      box = { it.left, it.top, it.right, BOTTOM },
      placed = it.placed or false,
      status = status,
      frozen = (e and e.valid) and e.frozen or false,
      corpse = it.corpse,
    }
  end
  local sh = storage.shot
  helpers.write_file(OUT .. "layout.json", helpers.table_to_json {
    zoom = sh.zoom, ppt = sh.ppt, center = sh.center, resolution = sh.resolution, gap = GAP,
    surface = stage().name,
    frames = cfg.frames, every = cfg.every, entities = ents, errors = errors,
    night_frames = cfg.night_frames or nil,
    game_version = script.active_mods["base"],
  })
end

-- Kill every placed entity (the game's own death: explosion, corpse) and note the corpse it left.
local DIE_TICK = 30
local function destroy_all()
  local s = stage()
  for _, it in ipairs(storage.list) do
    local e = it.entity
    if e and e.valid then
      local pos = e.position
      local ok, msg = pcall(function() e.die() end)
      if not ok then err("could not destroy " .. it.name .. ": " .. tostring(msg)) end
      it.died = true
      for _, c in pairs(s.find_entities_filtered { position = pos, radius = 0.5, type = "corpse" }) do
        it.corpse = c.name
      end
    end
  end
end

script.on_event(defines.events.on_tick, function(e)
  if cfg.destroyed and e.tick == DIE_TICK and storage.list then destroy_all() end
  if e.tick % 15 == 0 and storage.list then
    for _, it in ipairs(storage.list) do
      -- A setup may supply a different recipe or deliberately starve a control.
      if it.auto_feed ~= false and it.entity and it.entity.valid then feed(it.entity) end
    end
  end
  local t = e.tick - cfg.warmup
  if t < 0 then return end
  if t == 0 then
    write_layout()
    shot("day.png", 0)
    shot("night.png", 0.5)
  end
  local i = t / cfg.every
  if t > 0 and t % cfg.every == 0 and i <= cfg.frames then
    shot(string.format("anim_%03d.png", math.floor(i)), 0)
    if cfg.night_frames then
      shot(string.format("night_%03d.png", math.floor(i)), 0.5)
    end
  end
  -- Bare-ground reference: the report compares against it to separate building, shadow and ground.
  local tf = cfg.every * cfg.frames
  if t == tf + 6 then
    for _, it in ipairs(storage.list) do
      if it.entity and it.entity.valid then it.entity.destroy() end
    end
    if cfg.destroyed then           -- corpses, and any scorch marks the deaths left
      local s = stage()
      for _, c in pairs(s.find_entities_filtered { area = storage.area, type = "corpse" }) do c.destroy() end
      s.destroy_decoratives { area = storage.area }
    end
  elseif t == tf + 10 then
    shot("ground.png", 0)
  elseif t == tf + 40 then
    helpers.write_file(OUT .. "done.txt", "ok")
  end
end)
