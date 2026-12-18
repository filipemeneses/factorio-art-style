-- Run with --enable space-age --warmup 630. Plant outside the camera on prepared land.
local area = {{-9, -17}, {9, -9}}
script.on_nth_tick(600, function(event)
  if event.tick == 0 then return end
  local surface = game.surfaces[1]
  assert(surface.count_entities_filtered{area=area, type="tree"} > 0, "No regrowth")
  assert(storage.test_machine.products_finished > 0, "No compost produced")
end)
script.on_nth_tick(11, function(event)
  if event.tick ~= 11 then return end
  local surface = game.surfaces[1]
  assert(surface.count_entities_filtered{area=area, type="tree"} == 0)
  local tiles = {}
  for x = -9,8 do
    for y = -17,-10 do
      tiles[#tiles+1] = {name="fa-enriched-soil",position={x,y}}
    end
  end
  surface.set_tiles(tiles, true, false, false, true)
  surface.pollute({0,-13}, 50)
end)
return function(entity, info)
  assert(entity.force.recipes["fa-compost-spoilage"])
  entity.set_recipe("fa-compost-spoilage")
  assert(entity.get_recipe().name == "fa-compost-spoilage")
  entity.insert{name="spoilage", count=50}
  storage.test_machine = entity
end
