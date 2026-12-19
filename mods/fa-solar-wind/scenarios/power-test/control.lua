-- Headless regression test for Solar Wind Power's neighbour-dependent output.
-- Run from the repo root with Factorio 2.1+:
--   factorio --mod-directory <test-mods-dir> --test-scenario fa-solar-wind/power-test
-- The scenario builds a small isolated grid, measures accumulator charge rate in joules per
-- second (90 kW = 90 kJ per second at 60 ticks/s), and checks every boundary case.

local NAME = "fa-solar-wind"
local passed, failed = 0, 0
local reports = {}
local ready = false
local stage = 0
local stage_tick = 0
local surface
local force
local t0, accumulator, substation
local t1_handle

local function record(line)
  reports[#reports + 1] = line
  log("[fa-solar-wind-test] " .. line)
end

local function check(label, condition, detail)
  if condition then
    passed = passed + 1
    record("PASS " .. label .. (detail and (" | " .. detail) or ""))
  else
    failed = failed + 1
    record("FAIL " .. label .. (detail and (" | " .. detail) or ""))
  end
end

local function near(label, actual, expected, tolerance)
  check(label, math.abs(actual - expected) <= tolerance,
    string.format("actual=%.3f expected=%.3f tolerance=%.3f", actual, expected, tolerance))
end

local function create_turbine(x, y)
  return surface.create_entity {
    name = NAME,
    position = { x = x, y = y },
    force = force,
    raise_built = true
  }
end

local function destroy(entity)
  if entity and entity.valid then
    entity.destroy { raise_destroy = true }
  end
end

local function setup()
  surface = game.surfaces[1]
  force = game.forces.player
  surface.request_to_generate_chunks({ 0, 0 }, 4)
  surface.force_generate_chunk_requests()

  -- Clear the freshly generated patch and flatten it so placement is deterministic.
  local area = { { -13, -13 }, { 13, 13 } }
  for _, entity in pairs(surface.find_entities_filtered { area = area }) do
    if entity.valid and entity.type ~= "character" then entity.destroy() end
  end
  local tiles = {}
  for x = -13, 13 do
    for y = -13, 13 do
      tiles[#tiles + 1] = { name = "concrete", position = { x, y } }
    end
  end
  surface.set_tiles(tiles, true)

  -- One turbine, one accumulator load and one pole form an isolated electric network.
  t0 = create_turbine(0, 0)
  accumulator = surface.create_entity { name = "accumulator", position = { 0, 2 }, force = force }
  substation = surface.create_entity { name = "substation", position = { -3, 2 }, force = force }
  accumulator.energy = 0
end

local function begin_stage(n, tick)
  stage = n
  stage_tick = tick
end

local function finish()
  record(string.format("SUMMARY passed=%d failed=%d", passed, failed))
  if helpers and helpers.write_file then
    helpers.write_file("fa-solar-wind-power-test.txt", table.concat(reports, "\n") .. "\n", false)
  end
  script.finish_test(failed == 0)
end

script.on_init(function()
  -- on_tick rather than on_nth_tick makes the two 60-tick charge windows exact.
  script.on_event(defines.events.on_tick, function(event)
    local tick = event.tick
    if not ready then
      if tick < 2 then return end
      setup()
      ready = true
      stage_tick = tick
      return
    end

    if stage == 0 and tick - stage_tick >= 60 then
      check("isolated turbine is 90 kW", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))
      check("green clear-airflow status", t0.custom_status and t0.custom_status.label
        and t0.custom_status.label[1] == "entity-status.fa-solar-wind-nominal",
        tostring(t0.custom_status and t0.custom_status.label and t0.custom_status.label[1]))
      local charge = accumulator.energy
      check("single turbine charges at 90 kW", charge >= 85000 and charge <= 92000,
        string.format("accumulator gained %.0f J in about one second", charge))
      record(string.format("status=%s output_flow_limit=%.1f energy=%.1f buffer=%.1f",
        tostring(t0.status), t0.output_flow_limit, t0.energy, t0.electric_buffer_size))

      local t1 = create_turbine(t0.position.x + 2, t0.position.y)
      check("adjacent neighbour lowers first to 67.5 kW", t0.power_production == 67500,
        string.format("power_production=%.1f", t0.power_production))
      check("adjacent neighbour lowers second to 67.5 kW", t1.power_production == 67500,
        string.format("power_production=%.1f", t1.power_production))
      check("yellow wake-loss status", t0.custom_status and t0.custom_status.label
        and t0.custom_status.label[1] == "entity-status.fa-solar-wind-degraded",
        tostring(t0.custom_status and t0.custom_status.label and t0.custom_status.label[1]))
      record(string.format("after adjacency: flow_limit=%.1f energy=%.1f buffer=%.1f",
        t0.output_flow_limit, t0.energy, t0.electric_buffer_size))
      accumulator.energy = 0
      t1_handle = t1
      begin_stage(1, tick)
      return
    end

    if stage == 1 and tick - stage_tick >= 60 then
      local charge = accumulator.energy
      check("two adjacent turbines deliver 135 kW, not 180 kW", charge >= 128000 and charge <= 137000,
        string.format("accumulator gained %.0f J in one second", charge))
      local t1 = t1_handle
      destroy(t1)
      check("removing neighbour restores 90 kW", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))
      check("restored turbine is green again", t0.custom_status and t0.custom_status.label
        and t0.custom_status.label[1] == "entity-status.fa-solar-wind-nominal",
        tostring(t0.custom_status and t0.custom_status.label and t0.custom_status.label[1]))
      accumulator.energy = 0
      begin_stage(2, tick)
      return
    end

    if stage == 2 and tick - stage_tick >= 60 then
      local charge = accumulator.energy
      check("output after removal is again 90 kW", charge >= 85000 and charge <= 92000,
        string.format("accumulator gained %.0f J in one second", charge))

      -- Distance is between the two 2x2 footprints. Centre distance 4 = a 2-tile edge gap.
      local gap2 = create_turbine(t0.position.x + 4, t0.position.y)
      check("2-tile edge gap is penalised (first)", t0.power_production == 67500,
        string.format("power_production=%.1f", t0.power_production))
      check("2-tile edge gap is penalised (second)", gap2.power_production == 67500,
        string.format("power_production=%.1f", gap2.power_production))
      destroy(gap2)
      check("destroying gap-2 neighbour restores output", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))

      local gap3 = create_turbine(t0.position.x + 5, t0.position.y)
      check("3-tile edge gap is clear (first)", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))
      check("3-tile edge gap is clear (second)", gap3.power_production == 90000,
        string.format("power_production=%.1f", gap3.power_production))
      destroy(gap3)

      local diagonal = create_turbine(t0.position.x + 3, t0.position.y + 3)
      check("1-tile diagonal gaps are penalised (first)", t0.power_production == 67500,
        string.format("power_production=%.1f", t0.power_production))
      check("1-tile diagonal gaps are penalised (second)", diagonal.power_production == 67500,
        string.format("power_production=%.1f", diagonal.power_production))
      destroy(diagonal)
      check("destroying diagonal neighbour restores output", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))

      -- Two real neighbours on the same line exercise stacking and asymmetric counts.
      local adjacent = create_turbine(t0.position.x + 2, t0.position.y)
      local far = create_turbine(t0.position.x + 4, t0.position.y)
      check("two neighbours stack on the first turbine", t0.power_production == 50625,
        string.format("power_production=%.1f", t0.power_production))
      check("middle turbine sees both neighbours", adjacent.power_production == 50625,
        string.format("power_production=%.1f", adjacent.power_production))
      check("outer turbine also counts the 2-tile-gap turbine", far.power_production == 50625,
        string.format("power_production=%.1f", far.power_production))
      destroy(far)
      check("removing far neighbour leaves 67.5 kW on first", t0.power_production == 67500,
        string.format("power_production=%.1f", t0.power_production))
      check("removing far neighbour leaves 67.5 kW on middle", adjacent.power_production == 67500,
        string.format("power_production=%.1f", adjacent.power_production))
      destroy(adjacent)
      check("removing last neighbour restores nominal", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))

      -- A vanilla solar panel is not a Solar Wind Power building and must not trigger wake loss.
      local solar = surface.create_entity { name = "solar-panel", position = { -4, -1 }, force = force }
      check("vanilla solar panel is ignored", t0.power_production == 90000,
        string.format("power_production=%.1f", t0.power_production))
      destroy(solar)

      local expected = {
        [0] = 90000, [1] = 67500, [2] = 50625, [3] = 37968.75,
        [4] = 28476.5625, [5] = 22500, [8] = 22500
      }
      for n, watts in pairs(expected) do
        near("remote formula for " .. n .. " neighbours",
          remote.call("fa-solar-wind", "power_for_neighbours", n), watts, 0.01)
      end

      -- Factorio logs any missing or malformed localisation keys found for prototypes.
      helpers.check_prototype_translations()
      finish()
      return
    end
  end)
end)
