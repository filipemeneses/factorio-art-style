"""Stage the previous artwork for local comparison and package only the new version."""
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
MODS = HERE.parents[1] / "mods"
OLD = MODS / "composter-v2" / "fa-composter"
NEW = MODS / "composter-v3" / "fa-composter"
FIXTURE = HERE / "build" / "fa-composter-baseline"


def comparison():
    shutil.copytree(OLD / "graphics", FIXTURE / "graphics", dirs_exist_ok=True)
    for lua in (FIXTURE / "graphics").rglob("*.lua"):
        lua.write_text(lua.read_text().replace("__fa-composter__", "__fa-composter-baseline__"))
    info = json.loads((OLD / "info.json").read_text())
    info.update(name=FIXTURE.name, title="V2 comparison", dependencies=["base >= 2.1","fa-composter >= 0.3.0"])
    (FIXTURE / "info.json").write_text(json.dumps(info, indent=2))
    (FIXTURE / "data.lua").write_text("""local e = table.deepcopy(data.raw["assembling-machine"]["fa-composter"])
e.name = "fa-composter-baseline"
e.graphics_set = require("__fa-composter-baseline__/graphics/entity/fa-composter/fa-composter-graphics")
e.minable = nil
e.placeable_by = {item="fa-composter", count=1}
data:extend({e})
""")


def package():
    info = json.loads((NEW / "info.json").read_text())
    name = info["name"] + "_" + info["version"]
    output = HERE / (name + ".zip")
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for file in sorted(NEW.rglob("*")):
            if file.is_file() and file.suffix in {".png",".lua",".json",".cfg"}:
                archive.write(file, name + "/" + file.relative_to(NEW).as_posix())
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        for path in ("data.lua","control.lua","locale/en/soil.cfg"):
            assert archive.read(name+"/"+path) == (OLD / path).read_bytes()
        assert name + "/graphics/entity/fa-composter/fa-composter-anim.png" in archive.namelist()
    print(output)


if __name__ == "__main__":
    comparison()
    package()
