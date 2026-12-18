"""Package only the production mod, without the V1 comparison fixture."""
from pathlib import Path
import json
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
MOD = HERE.parents[1] / "mods" / "composter-v2" / "fa-composter"


def package():
    info = json.loads((MOD / "info.json").read_text())
    folder = f"{info['name']}_{info['version']}"
    output = HERE / (folder + ".zip")
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for file in sorted(MOD.rglob("*")):
            if file.is_file() and file.suffix in {".png", ".json", ".cfg", ".lua"}:
                archive.write(file, folder + "/" + file.relative_to(MOD).as_posix())
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert folder + "/graphics/entity/fa-composter/fa-composter-working.png" in archive.namelist()
    print(output)


if __name__ == "__main__":
    package()
