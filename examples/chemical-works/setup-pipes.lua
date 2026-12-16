-- For tools/ingame_shot.py --setup: real pipes on this machine and on the vanilla peers beside it,
-- to check the connections. Keep it out of the measured run (setup.lua): pipes would be counted.
return function(e)
  e.force.research_all_technologies()
  local s = e.surface
  local function pipes(c, list)
    for _, at in pairs(list) do
      for k = 0, 1 do
        s.create_entity{ name = "pipe", force = e.force,
          position = { c.x + at[1], c.y + at[2] + k * (at[2] > 0 and 1 or -1) } }
      end
    end
  end
  local big = { { -1, 3 }, { 1, 3 }, { -2, -3 }, { 0, -3 }, { 2, -3 } }
  for _, m in pairs(s.find_entities_filtered{ type = "assembling-machine" }) do
    if m.name == "chemical-plant" then
      m.set_recipe("sulfur"); pipes(m.position, { { -1, 2 }, { 1, 2 }, { -1, -2 }, { 1, -2 } })
    elseif m.name == "oil-refinery" then
      m.set_recipe("advanced-oil-processing"); pipes(m.position, big)
    else
      m.set_recipe("sulfur"); pipes(m.position, big)
    end
  end
end
