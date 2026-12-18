-- Headless parity check for the two installed graphics sets and a starved V2 control.
script.on_init(function()
  local s = game.surfaces[1]
  s.request_to_generate_chunks({0,0},2)
  s.force_generate_chunk_requests()
  local tiles = {}
  for x=-16,16 do for y=-8,8 do
    tiles[#tiles+1]={name="dirt-4", position={x,y}}
  end end
  s.set_tiles(tiles,true,true,true)
  storage.machines = {}
  for i, name in ipairs({"fa-composter-baseline","fa-composter","fa-composter"}) do
    local machine=s.create_entity{name=name,position={(i-2)*8,0},force="player"}
    machine.set_recipe("fa-compost-wood")
    assert(machine.get_recipe().name=="fa-compost-wood")
    if i < 3 then assert(machine.insert{name="wood",count=20}>=8) end
    storage.machines[i]=machine
  end
  s.create_entity{name="substation",position={0,5},force="player"}
  local supply=s.create_entity{name="electric-energy-interface",position={3,5},force="player"}
  supply.power_production=1e12
  supply.electric_buffer_size=1e12
end)

script.on_nth_tick(480,function(e)
  if e.tick == 0 then return end
  local results={}
  for i,m in ipairs(storage.machines) do
    local status = i==3 and defines.entity_status.item_ingredient_shortage or defines.entity_status.working
    assert(m.status==status, m.name.." unexpected state "..m.status)
    local soil=m.get_item_count("fa-enriched-soil")
    assert(soil==(i==3 and 0 or 2), m.name.." unexpected soil count "..soil)
    results[i]={name=m.name,working=i~=3,soil=soil}
  end
  helpers.write_file("parity.json",helpers.table_to_json{tick=e.tick,results=results})
  script.finish_test(true)
end)
