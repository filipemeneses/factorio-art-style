local first = true
return function(entity, info)
  local recipe = entity.get_recipe()
  assert(recipe and recipe.name == "fa-compost-wood")
  assert(recipe.products[1].name == "fa-enriched-soil")
  assert(entity.force.recipes["fa-compost-dust"])
  if script.active_mods["space-age"] then
    assert(entity.force.recipes["fa-compost-spoilage"])
  end
  if first then
    first = false
    assert(entity.get_item_count("wood") > 0)
  else
    info.auto_feed = false
    entity.remove_item{name="wood",count=10000}
  end
end
