-- ingame_shot.py --setup examples/reedworks/check.lua
return function(entity)
  entity.force.recipes["basic-oil-processing"].enabled = true
  local recipe = entity.get_recipe()
  assert(recipe and recipe.name == "fa-reedworks-clean-water", "unexpected recipe")
  assert(#recipe.ingredients == 1 and recipe.ingredients[1].name == "water", "expected only water")
  assert(#recipe.products == 1 and recipe.products[1].name == recipe.name, "unexpected output")
  assert(entity.fluids_count == 2, "expected two fluid boxes")
  assert(entity.get_fluid_count("water") > 0, "water inlet was not filled")
  assert(entity.insert_fluid{name="crude-oil", amount=1} == 0, "unexpected fluid accepted")
end
