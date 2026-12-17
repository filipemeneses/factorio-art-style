-- Same process and fluid as every Reedworks edition; whichever loads first defines them, so this
-- mod coexists with all of them (its info.json orders it after the others).
local machine = data.raw["assembling-machine"]["fa-reedworks-destroyed"]
local category = "fa-reedworks"
local product = category .. "-clean-water"

if not data.raw.fluid[product] then
  local clean = table.deepcopy(data.raw.fluid.water)
  clean.name = product
  clean.base_color = {r=0.10, g=0.63, b=0.55}
  clean.flow_color = {r=0.59, g=0.98, b=0.91}
  clean.icons = {{icon="__base__/graphics/icons/fluid/water.png", icon_size=64, tint={r=0.5, g=1, b=0.72}}}
  clean.icon = nil
  clean.auto_barrel = false
  data:extend({clean})
end
if not data.raw["recipe-category"][category] then
  data:extend({{type="recipe-category", name=category}})
end
if not data.raw.recipe[product] then
  data:extend({{
    type="recipe", name=product, categories={category}, enabled=true, hidden=true,
    energy_required=2,
    ingredients={{type="fluid", name="water", amount=100}},
    results={{type="fluid", name=product, amount=100}}
  }})
end

machine.fixed_recipe = product
machine.crafting_categories = {category}
machine.energy_usage = "300kW"
machine.energy_source.emissions_per_minute = nil
local covers = machine.fluid_boxes[1].pipe_covers
local function port(flow, filter, x)
  return {
    production_type=flow, filter=filter, volume=1000, pipe_covers=covers,
    pipe_connections={{flow_direction=flow, direction=defines.direction.south, position={x, 2}}}
  }
end
machine.fluid_boxes = {port("input", "water", -1), port("output", product, 1)}
machine.fluid_boxes_off_when_no_fluid_recipe = false
table.insert(machine.flags, "not-rotatable")
