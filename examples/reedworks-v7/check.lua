-- Place all seven versions alongside each other. A second v7 is deliberately starved.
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
  if entity.name == "fa-reedworks-v7" then
    if not first then
      info.auto_feed = false
      entity.clear_fluids()
      assert(entity.get_fluid_count("water") == 0)
    end
    first = false
  end
end
