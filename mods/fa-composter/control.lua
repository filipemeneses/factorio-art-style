-- Spread the work over a minute. Replacing a tile invalidates its entry on the next visit.
local soil = "fa-enriched-soil"
local function register(event)
  local index = event.surface_index
  local surface = game.surfaces[index]
  storage.plots = storage.plots or {}
  for _, tile in pairs(event.tiles) do
    local p = tile.position
    if surface.get_tile(p).name == soil then
      local slot = (p.x * 17 + p.y * 31) % 60
      local plots = storage.plots[slot] or {}
      storage.plots[slot] = plots
      plots[index .. "/" .. p.x .. "/" .. p.y] = {index, p.x, p.y}
    end
  end
end
script.on_event({defines.events.on_player_built_tile, defines.events.on_robot_built_tile,
                 defines.events.script_raised_set_tiles}, register)

script.on_nth_tick(60, function(event)
  local plots = storage.plots and storage.plots[(event.tick / 60) % 60]
  if not plots then return end
  for key, plot in pairs(plots) do
    local surface = game.surfaces[plot[1]]
    local x, y = plot[2], plot[3]
    if not surface or not surface.is_chunk_generated({math.floor(x/32), math.floor(y/32)})
       or surface.get_tile(x,y).name ~= soil then
      plots[key] = nil
    else
      -- The tile absorbs pollution natively. Give an adjacent patch a smaller bonus.
      local nearby = {x + math.random(-2,2) + 0.5, y + math.random(-2,2) + 0.5}
      local amount = math.min(0.06, surface.get_pollution(nearby))
      if amount > 0 then surface.pollute(nearby, -amount) end
      local pos = {x+0.5,y+0.5}
      if math.random(5) == 1 and surface.count_entities_filtered{
        type="tree", position=pos, radius=2.4, limit=1
      } == 0 then
        local tree = {name="tree-0" .. math.random(1,5), position=pos, force="neutral"}
        if surface.can_place_entity(tree) then surface.create_entity(tree) end
      end
    end
  end
end)
