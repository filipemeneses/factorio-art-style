-- Run on Aquilo (--planet aquilo): nothing is heated, so the refinery and the frozen Reedworks
-- freeze once their heat runs out. Checks the process like the other editions.
return function(entity, info)
  entity.force.recipes["basic-oil-processing"].enabled = true
  if entity.name ~= "fa-reedworks-frozen" then return end
  assert(entity.prototype.heating_energy > 0, "no heating_energy: it would never freeze")
  local recipe = entity.get_recipe()
  assert(recipe and recipe.name == "fa-reedworks-clean-water", "unexpected recipe")
  assert(#recipe.ingredients == 1 and recipe.ingredients[1].name == "water", "expected only water")
  assert(entity.insert_fluid{name="crude-oil", amount=1} == 0, "unexpected fluid accepted")
end
