"""Load V1 art on a temporary clone of the current machine, with identical recipes."""
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "mods" / "fa-composter"
OUT = HERE / "build" / "fa-composter-baseline"


def prepare():
    original = json.loads((SOURCE / "info.json").read_text())
    if original["version"] != "0.1.0":
        raise ValueError("Expected the original 0.1.0 artwork")
    shutil.copytree(SOURCE / "graphics", OUT / "graphics", dirs_exist_ok=True)
    for file in (OUT / "graphics").rglob("*.lua"):
        file.write_text(file.read_text().replace("__fa-composter__", "__fa-composter-baseline__"))
    original.update(name=OUT.name, title="Composter comparison fixture",
                    dependencies=["base >= 2.1", "fa-composter >= 0.2.0"])
    (OUT / "info.json").write_text(json.dumps(original, indent=2))
    (OUT / "data.lua").write_text("""local e = table.deepcopy(data.raw["assembling-machine"]["fa-composter"])
e.name = "fa-composter-baseline"
e.graphics_set = require("__fa-composter-baseline__/graphics/entity/fa-composter/fa-composter-graphics")
e.minable = nil
e.placeable_by = {item="fa-composter", count=1}
data:extend({e})
""")


if __name__ == "__main__":
    prepare()
