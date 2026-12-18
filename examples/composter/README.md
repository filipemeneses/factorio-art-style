# Composter

Copy [the packaged mod](fa-composter_0.1.0.zip) into your Factorio 2.1 mods folder. Keep the ZIP intact. Enable Composter and restart the game. The building and recipes start unlocked.

Build the 5×5 machine with 12 steel plates, 10 iron gear wheels and 5 electronic circuits. Connect power and select a recipe. Harvest dead trees for wood. Crush one coal into two coal dust by hand or in an assembler.

| Feed | Enriched soil | Seconds at base speed |
| --- | --- | --- |
| 4 wood | 2 | 6 |
| 4 coal dust | 1 | 8 |
| 10 spoilage with Space Age | 3 | 5 |

Place enriched soil on grass, dirt, sand or landfill. Leave space between your defenses and the planting strip. Each tile absorbs 0.12 pollution per minute and removes up to 0.06 more per minute from a location within two tiles on each axis. Factorio tracks pollution by chunk, so the bonus can cross a chunk boundary. These rates are initial tuning values.

Each planted tile gets one 20% chance per minute to grow a tree, with a 2.4-tile exclusion radius around other trees. The tree must fit at the tile center. Harvesting trees leaves the soil active. Mine the soil to stop regrowth.

## Rebuild and check

The [spec](composter.yaml) uses a northeast drum with a southwest drive, northwest feed hopper and southeast discharge. The static shell carries eight rotating rows of seams and bolts. The flywheel, cutter, conveyor, steam and indicators respond to production. The inherited assembler provides circuit connections and destruction effects.

Run from the repository root in the project Python environment. Keep the custom data.lua when rebuilding. The optional flights.py regenerates flights.obj.

~~~sh
python tools/kit.py all examples/composter/composter.yaml --mod mods/fa-composter
python tools/lint.py mods/fa-composter
python tools/score.py examples/composter/composter.yaml --mod mods/fa-composter
python tools/ingame_shot.py mods/fa-composter --compare oil-refinery --recipe fa-compost-wood --entity fa-composter --entity fa-composter --setup examples/composter/check.lua --frames 24 --every 8 --keep-frames --out examples/composter/ingame
python tools/check_motion.py examples/composter/composter.yaml examples/composter/ingame --map examples/composter/ingame/motion.png
python tools/ingame_shot.py mods/fa-composter --compare oil-refinery --recipe fa-compost-wood --enable space-age --setup examples/composter/check-soil.lua --warmup 630 --zoom 1 --frames 4 --every 4 --out examples/composter/ingame32
~~~
