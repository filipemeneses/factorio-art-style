-- For tools/ingame_shot.py --setup: unlock chemistry and keep the machine fed so it runs through the
-- whole animation. A single insert runs dry within a few crafts and the loop then freezes.
return function(e)
  e.force.research_all_technologies()
  e.set_recipe("sulfur")
  local function feed()
    if not e.valid then return end
    e.insert_fluid{name="water", amount=1000}
    e.insert_fluid{name="petroleum-gas", amount=1000}
    e.get_output_inventory().clear()
  end
  feed()
  script.on_nth_tick(15, feed)
end
