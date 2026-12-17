-- For tools/ingame_shot.py --setup: unlock chemistry and pick the recipe. The harness keeps the
-- machine fed and empties its output while it runs.
return function(e)
  e.force.research_all_technologies()
  e.set_recipe("sulfur")
end
