-- Solar Wind Power runtime: 90 kW peak, with a local wake-interference penalty.
--
-- Geometry contract (tiles / metres, the game's tile grid):
--   * each building is 2×2, modelled as a footprint with half-size FOOTPRINT_HALF = 1;
--   * two footprints are "within 2 tiles" when the shortest edge-to-edge distance between
--     them is at most NEIGHBOUR_LIMIT = 2 (inclusive);
--   * every qualifying other Solar Wind building (any force) applies one 25% loss;
--     losses are multiplicative and clamp at 25% of nominal output (22.5 kW).
-- This gives 90 kW alone, 67.5 kW with one neighbour, 50.625 kW with two, 37.97 kW with
-- three, 28.48 kW with four, and the 22.5 kW floor at five or more.
--
-- power_production on an electric-energy-interface is a maximum, not a free bonus: the
-- electric network still only receives what consumers actually demand up to that limit.

local NAME = "fa-solar-wind"
local NOMINAL_W = 90000
local NEIGHBOUR_LIMIT = 2.0
local FOOTPRINT_HALF = 1.0
local LOSS_PER_NEIGHBOUR = 0.25
local OUTPUT_FLOOR = 0.25
local EPSILON = 0.001
-- A building whose output could be affected by a change at `pos` has its centre within
-- FOOTPRINT_HALF*2 + NEIGHBOUR_LIMIT of pos. Add a small margin for the inclusive edge.
local SCAN_RADIUS = FOOTPRINT_HALF * 2 + NEIGHBOUR_LIMIT + 0.05

local function is_turbine(entity)
  return entity and entity.valid and entity.name == NAME
end

local function count_neighbours(entity, skip_unit_number)
  if not is_turbine(entity) then return 0 end
  local surface = entity.surface
  local pos = entity.position
  local half = FOOTPRINT_HALF * 2
  local area = {
    { pos.x - SCAN_RADIUS, pos.y - SCAN_RADIUS },
    { pos.x + SCAN_RADIUS, pos.y + SCAN_RADIUS }
  }
  local found = surface.find_entities_filtered { name = NAME, area = area }
  local count = 0
  local limit2 = NEIGHBOUR_LIMIT * NEIGHBOUR_LIMIT + EPSILON
  for _, other in ipairs(found) do
    if other.valid and other.unit_number ~= entity.unit_number
        and other.unit_number ~= skip_unit_number then
      local dx = math.max(0, math.abs(other.position.x - pos.x) - half)
      local dy = math.max(0, math.abs(other.position.y - pos.y) - half)
      if dx * dx + dy * dy <= limit2 then
        count = count + 1
      end
    end
  end
  return count
end

local function output_for(neighbours)
  local watts = NOMINAL_W * (1 - LOSS_PER_NEIGHBOUR) ^ neighbours
  return math.max(watts, NOMINAL_W * OUTPUT_FLOOR)
end

local function kilowatts(watts)
  return string.format("%.1f", watts / 1000)
end

local function status_for(neighbours, watts)
  if neighbours == 0 then
    return {
      diode = defines.entity_status_diode.green,
      label = { "entity-status.fa-solar-wind-nominal", kilowatts(watts) }
    }
  end
  return {
    diode = defines.entity_status_diode.yellow,
    label = { "entity-status.fa-solar-wind-degraded", kilowatts(watts), neighbours }
  }
end

local function refresh(entity, skip_unit_number)
  if not is_turbine(entity) or entity.unit_number == skip_unit_number then
    return 0, 0
  end
  local neighbours = count_neighbours(entity, skip_unit_number)
  local watts = output_for(neighbours)
  -- ElectricEnergyInterface is set to output mode explicitly, once per refresh. This also
  -- repairs a fresh clone from a blueprint before it delivers any power.
  entity.electric_interface_mode = defines.electric_interface_mode.primary_output
  entity.power_production = watts
  -- In Factorio 2.1 output_flow_limit is the hard per-tick delivery cap, expressed in
  -- joules per tick (reading the prototype's "90kW" returns 1500). power_production alone
  -- only controls how fast the interface's internal buffer refills, so a previously filled
  -- buffer could otherwise keep delivering more than the penalised rate. Set both.
  entity.output_flow_limit = watts / 60
  entity.custom_status = status_for(neighbours, watts)
  return watts, neighbours
end

local function refresh_area(surface, pos, skip_unit_number)
  if not surface or not surface.valid or not pos then return 0 end
  local area = {
    { pos.x - SCAN_RADIUS, pos.y - SCAN_RADIUS },
    { pos.x + SCAN_RADIUS, pos.y + SCAN_RADIUS }
  }
  local found = surface.find_entities_filtered { name = NAME, area = area }
  local updated = 0
  for _, turbine in ipairs(found) do
    refresh(turbine, skip_unit_number)
    updated = updated + 1
  end
  return updated
end

local function scan_all()
  local count = 0
  for _, surface in pairs(game.surfaces) do
    for _, turbine in ipairs(surface.find_entities_filtered { name = NAME }) do
      refresh(turbine)
      count = count + 1
    end
  end
  return count
end

-- Newly placed entities: refresh the new turbine and every existing one close enough that
-- its neighbour count just changed.
local function on_built(event)
  local entity = event.entity or event.created_entity or event.destination
  if is_turbine(entity) then
    refresh_area(entity.surface, entity.position)
  end
end

local built_events = {
  defines.events.on_built_entity,
  defines.events.on_robot_built_entity,
  defines.events.script_raised_built,
  defines.events.script_raised_revive
}
if defines.events.on_space_platform_built_entity then
  built_events[#built_events + 1] = defines.events.on_space_platform_built_entity
end
script.on_event(built_events, on_built)
script.on_event(defines.events.on_entity_cloned, function(event)
  local entity = event.destination
  if is_turbine(entity) then
    refresh_area(entity.surface, entity.position)
  end
end)

-- Removed entities: the entity may still be present and valid inside these callbacks, so
-- exclude its unit number from every neighbour count. This updates former neighbours
-- immediately when a turbine is mined, destroyed or otherwise removed.
local function on_removed(event)
  local entity = event.entity
  if not entity then return end
  local name_ok, name = pcall(function() return entity.name end)
  if not name_ok or name ~= NAME then return end
  local read_ok, surface, pos, unit_number = pcall(function()
    return entity.surface, entity.position, entity.unit_number
  end)
  if read_ok then
    refresh_area(surface, pos, unit_number)
  end
end

script.on_event({
  defines.events.on_player_mined_entity,
  defines.events.on_robot_mined_entity,
  defines.events.on_entity_died,
  defines.events.script_raised_destroy
}, on_removed)

-- If the mod is added to an existing save, adopt any matching entities already present.
script.on_configuration_changed(function()
  scan_all()
end)

remote.add_interface("fa-solar-wind", {
  nominal_output = function() return NOMINAL_W end,
  neighbour_limit = function() return NEIGHBOUR_LIMIT end,
  neighbour_loss = function() return LOSS_PER_NEIGHBOUR end,
  output_floor = function() return OUTPUT_FLOOR end,
  power_for_neighbours = function(n) return output_for(n) end,
  refresh = function(entity) return refresh(entity) end,
  inspect = function(entity)
    local watts, neighbours = refresh(entity)
    return { power = watts, neighbours = neighbours }
  end,
  scan_all = function() return scan_all() end
})
