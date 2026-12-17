-- In-game check for raw resources, run as a scenario by tools/ingame_resources.py.
--
-- One column per ore (vanilla peers first, then yours): a round patch whose amount falls from
-- the middle out, so all eight stages show; a belt carrying the ore on one lane and its plate on
-- the other; loose items on the ground; and a storage tank of the molten metal when the fluid
-- exists. Takes day, night and alt-mode screenshots, then a bare-ground shot for the report.
-- Writes layout.json and done.txt. ingame_resources.py generates config.lua next to this file.

local cfg = require("config")
local OUT = cfg.out_prefix
local SPACING = 12        -- tiles between column centres
local RADIUS = 4.5        -- patch radius in tiles
local PATCH_Y = -4        -- patch centre row
local BELT_Y = 3
local GROUND_Y = 5        -- loose items
local TANK_Y = 9
local errors = {}

local function err(msg) errors[#errors + 1] = msg; log("fa-ingame-resources: " .. msg) end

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

local function placed(list)
  local out = {}
  for _, e in pairs(list) do if e and e.valid then out[#out + 1] = e end end
  return out
end

script.on_init(function()
  local s = game.surfaces[1]
  s.freeze_daytime = true
  s.daytime = 0
  game.forces.enemy.kill_all_units()
  local n = #cfg.columns
  local x_first = -SPACING * (n - 1) / 2
  local fx0, fx1 = x_first - SPACING / 2, x_first + SPACING * (n - 1) + SPACING / 2
  local fy0, fy1 = PATCH_Y - RADIUS - 2, TANK_Y + 3
  prepare_ground(s, fx0 - 10, fy0 - 10, fx1 + 10, fy1 + 10)
  local f = game.forces.player
  storage.columns = {}
  for i, col in ipairs(cfg.columns) do
    local cx = math.floor(x_first + SPACING * (i - 1))
    local c = { ore = col.ore, plate = col.plate, fluid = col.fluid, x = cx, entities = {}, belts = {} }
    if not prototypes.entity[col.ore] then
      err("resource '" .. col.ore .. "' does not exist")
    else
      local r = math.ceil(RADIUS)
      for dx = -r, r do
        for dy = -r, r do
          local d = math.sqrt((dx + 0.5) ^ 2 + (dy + 0.5) ^ 2)
          if d <= RADIUS then
            -- richest in the middle, thinning to the last stage at the rim
            local amount = math.floor(30000 * (1 - d / RADIUS) ^ 2.2 + 60)
            local e = s.create_entity { name = col.ore, position = { cx + dx + 0.5, PATCH_Y + dy + 0.5 }, amount = amount }
            c.entities[#c.entities + 1] = e
          end
        end
      end
    end
    -- belt: ore on the left lane, plate on the right, compressed against the belt's end
    for bx = -3, 3 do
      local b = s.create_entity { name = "transport-belt", position = { cx + bx + 0.5, BELT_Y + 0.5 },
                                  direction = defines.direction.east, force = f }
      c.belts[#c.belts + 1] = b
      c.entities[#c.entities + 1] = b
    end
    -- loose items on the ground: the belt pictures again, at random variations
    for k = 0, 5 do
      local name = (k % 2 == 0) and col.ore or col.plate
      if name and prototypes.item[name] then
        local e = s.create_entity { name = "item-on-ground", position = { cx - 2.5 + k, GROUND_Y + 0.5 },
                                    stack = { name = name, count = 1 } }
        c.entities[#c.entities + 1] = e
      end
    end
    if col.fluid and prototypes.fluid[col.fluid] then
      local t = s.create_entity { name = "storage-tank", position = { cx + 0.5, TANK_Y + 0.5 }, force = f }
      if t then
        t.insert_fluid { name = col.fluid, amount = 30000 }
        c.entities[#c.entities + 1] = t
      end
    elseif col.fluid then
      err("fluid '" .. col.fluid .. "' does not exist (enable space-age for vanilla molten metals)")
    end
    storage.columns[i] = c
  end
  local ppt = 32 * cfg.zoom
  local function even(v) return 2 * math.ceil(v / 2) end
  storage.shot = { zoom = cfg.zoom, ppt = ppt, center = { (fx0 + fx1) / 2, (fy0 + fy1) / 2 },
                   resolution = { even((fx1 - fx0) * ppt), even((fy1 - fy0) * ppt) },
                   frame = { fx0, fy0, fx1, fy1 } }
end)

script.on_event(defines.events.on_player_created, function(e)
  local p = game.get_player(e.player_index)
  if p.character then p.character.destroy() end
  p.set_controller { type = defines.controllers.spectator }
  p.teleport(storage.shot and storage.shot.center or { 0, 0 }, game.surfaces[1])
  p.zoom = 1
end)

local function shot(path, daytime, info)
  local sh = storage.shot
  game.take_screenshot {
    surface = game.surfaces[1], position = sh.center, resolution = sh.resolution, zoom = sh.zoom,
    path = OUT .. path, daytime = daytime, show_entity_info = info or false, show_gui = false,
    anti_alias = false, quality = 100, force_render = true, hide_clouds = true,
  }
end

local function write_layout()
  local cols = {}
  for _, c in ipairs(storage.columns) do
    cols[#cols + 1] = {
      ore = c.ore, plate = c.plate, fluid = c.fluid,
      patch = { c.x - RADIUS, PATCH_Y - RADIUS, c.x + 1 + RADIUS, PATCH_Y + 1 + RADIUS },
      belt = { c.x - 3, BELT_Y, c.x + 4, BELT_Y + 1 },
      tank = { c.x - 1, TANK_Y - 1, c.x + 2, TANK_Y + 2 },
    }
  end
  local sh = storage.shot
  helpers.write_file(OUT .. "layout.json", helpers.table_to_json {
    zoom = sh.zoom, ppt = sh.ppt, center = sh.center, resolution = sh.resolution, frame = sh.frame,
    columns = cols, errors = errors, game_version = script.active_mods["base"],
  })
end

script.on_event(defines.events.on_tick, function(e)
  -- keep the belts fed until they are full and compressed
  if storage.columns and e.tick < cfg.warmup - 30 then
    for _, c in ipairs(storage.columns) do
      local first = c.belts[1]
      if first and first.valid then
        for lane, item in ipairs { c.ore, c.plate } do
          if item and prototypes.item[item] then
            pcall(function() first.get_transport_line(lane).insert_at_back { name = item, count = 1 } end)
          end
        end
      end
    end
  end
  local t = e.tick - cfg.warmup
  if t < 0 then return end
  if t == 0 then
    write_layout()
    shot("day.png", 0)
    shot("night.png", 0.5)
    shot("alt.png", 0, true)
  elseif t == 6 then
    for _, c in ipairs(storage.columns) do
      for _, ent in ipairs(placed(c.entities)) do ent.destroy() end
    end
    for _, ent in pairs(game.surfaces[1].find_entities_filtered { type = "item-entity" }) do ent.destroy() end
  elseif t == 10 then
    shot("ground.png", 0)
  elseif t == 40 then
    helpers.write_file(OUT .. "done.txt", "ok")
  end
end)
