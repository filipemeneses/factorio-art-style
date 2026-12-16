-- Example: a crafting machine that uses sprites produced by the factorio-art pipeline.
--
--   blender/factorio_rig.py  ->  renders every layer
--   tools/spritesheet.py     ->  graphics/entity/fa-demo-machine/*.png + *.lua (+ the -graphics.lua below)
--
-- The generated "-graphics.lua" returns a ready-made CraftingMachineGraphicsSet
-- (animation layers + working_visualisations), built with util.sprite_load() exactly like vanilla.

local entity_path = "__fa-demo-machine__/graphics/entity/fa-demo-machine/"
local graphics = require(entity_path .. "fa-demo-machine-graphics")
local icon = entity_path .. "fa-demo-machine-icon.png"

-- Start from assembling-machine-2 for stats, fluid boxes, sounds, remnants...
local machine = table.deepcopy(data.raw["assembling-machine"]["assembling-machine-2"])
machine.name = "fa-demo-machine"
machine.icon = icon
machine.icon_size = 64
machine.icons = nil
machine.minable = { mining_time = 0.2, result = "fa-demo-machine" }
machine.next_upgrade = nil
machine.fast_replaceable_group = nil
machine.graphics_set = graphics            -- <- the rendered sprites

local item = table.deepcopy(data.raw["item"]["assembling-machine-2"])
item.name = "fa-demo-machine"
item.icon = icon
item.icon_size = 64
item.icons = nil
item.place_result = "fa-demo-machine"
item.order = "c[assembling-machine-2]-z[fa-demo-machine]"

local recipe =
{
  type = "recipe",
  name = "fa-demo-machine",
  enabled = true,
  energy_required = 1,
  ingredients =
  {
    { type = "item", name = "iron-plate", amount = 10 },
    { type = "item", name = "iron-gear-wheel", amount = 5 },
    { type = "item", name = "electronic-circuit", amount = 3 },
  },
  results = { { type = "item", name = "fa-demo-machine", amount = 1 } },
}

data:extend({ machine, item, recipe })
