-- Map settings for a power-parasite creature (copied into the mod as settings.lua).
local C = require("config")
local B = C.behavior or {}
local N = C.name

data:extend({
  { type = "bool-setting", name = N .. "-spawning", setting_type = "runtime-global", default_value = true, order = "a" },
  { type = "double-setting", name = N .. "-spawn-interval", setting_type = "runtime-global",
    default_value = B.spawn_interval or 180, minimum_value = 10, order = "b" },
  { type = "int-setting", name = N .. "-max", setting_type = "runtime-global",
    default_value = B.max_mites or 60, minimum_value = 0, order = "c" },
  { type = "double-setting", name = N .. "-split-after", setting_type = "runtime-global",
    default_value = B.split_after or 120, minimum_value = 5, order = "d" },
})
