-- Keep process logic separate from the kit's generated data.lua.
local name = "fa-reedworks"
local product = name .. "-clean-water"
local machine = data.raw["assembling-machine"][name]
local clean = table.deepcopy(data.raw.fluid.water)
clean.name = product
clean.base_color = {r=0.10, g=0.63, b=0.55}
clean.flow_color = {r=0.59, g=0.98, b=0.91}
clean.icon = "__base__/graphics/icons/fluid/water.png"
clean.icons = {{icon=clean.icon, icon_size=64, tint={r=0.5, g=1, b=0.72}}}
clean.icon = nil
clean.auto_barrel = false

data:extend({
  clean,
  {type="recipe-category", name=name},
  {
    type="recipe", name=product, categories={name}, enabled=true, hidden=true,
    energy_required=2,
    ingredients={{type="fluid", name="water", amount=100}},
    results={{type="fluid", name=product, amount=100}}
  }
})

machine.fixed_recipe = product
machine.crafting_categories = {name}
machine.energy_usage = "300kW"
machine.energy_source.emissions_per_minute = nil
local covers = machine.fluid_boxes[1].pipe_covers
machine.fluid_boxes = {
  {
    pipe_covers=covers,
    production_type="input", filter="water", volume=1000,
    pipe_connections={{flow_direction="input", direction=defines.direction.south, position={-1, 2}}}
  },
  {
    pipe_covers=covers,
    production_type="output", filter=product, volume=1000,
    pipe_connections={{flow_direction="output", direction=defines.direction.south, position={1, 2}}}
  }
}
machine.fluid_boxes_off_when_no_fluid_recipe = false
table.insert(machine.flags, "not-rotatable")
