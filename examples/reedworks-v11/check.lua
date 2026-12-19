-- Place X and XI alongside each other. A second XI is deliberately starved and has patches of
-- vanilla water and water-green east of it, to compare the kit's water with the game's.
local first = true
return function(entity, info)
  entity.force.recipes["basic-oil-processing"].enabled = true
  if entity.name == "chemical-plant" then
    info.auto_feed = false
    entity.force.recipes["lubricant"].enabled = true
    entity.set_recipe("lubricant")
    entity.insert_fluid{name="heavy-oil", amount=1000}
    return
  end
  local recipe = entity.get_recipe()
  assert(recipe and recipe.name == "fa-reedworks-clean-water", "unexpected recipe")
  assert(#recipe.ingredients == 1 and recipe.ingredients[1].name == "water", "expected only water")
  assert(#recipe.products == 1 and recipe.products[1].name == recipe.name, "unexpected product")
  assert(entity.fluids_count == 2 and entity.get_fluid_count("water") > 0, "water inlet failed")
  assert(entity.insert_fluid{name="crude-oil", amount=1} == 0, "unexpected fluid accepted")
  if entity.name == "fa-reedworks-v11" then
    if not first then
      info.auto_feed = false
      entity.clear_fluids()
      assert(entity.get_fluid_count("water") == 0)
      -- Vanilla water to the north, and to the south, past two rows of land, the murky
      -- water-green to compare with the settling bed.
      local tiles = {}
      for x = info.right + 1, info.right + 10 do
        for y = info.top - 5, -2 do tiles[#tiles + 1] = {name="water", position={x, y}} end
        for y = 1, 4 do tiles[#tiles + 1] = {name="water-green", position={x, y}} end
      end
      entity.surface.set_tiles(tiles)
    end
    first = false
  end
end
