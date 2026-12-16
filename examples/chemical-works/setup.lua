-- For tools/ingame_shot.py --setup: unlock chemistry and feed the machine so it runs.
return function(e)
  e.force.research_all_technologies()
  e.set_recipe("sulfur")
  e.insert_fluid{name="water", amount=1000}
  e.insert_fluid{name="petroleum-gas", amount=1000}
end
