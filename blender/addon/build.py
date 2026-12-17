"""Build the installable add-on: the factorio_art package, the repository's LICENSE and the two
kit files it renders with (blender/factorio_rig.py and blender/fakit/layout.py), so the add-on
never carries a copy of them in the repository.

    python blender/addon/build.py [--out DIR]     -> blender/addon/dist/factorio_art-VERSION.zip

Install it in Blender 4.2+ (tested on 5.2): Edit > Preferences > Add-ons > (v) > Install from
Disk..., or drag the zip onto the Blender window. Standard library only: Blender's own Python
runs it too (blender -b --python blender/addon/build.py).
"""
import argparse
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE / "factorio_art"
BUNDLED = {
    HERE.parent / "factorio_rig.py": "factorio_rig.py",
    HERE.parent / "frost.py": "frost.py",
    HERE.parent / "wreck.py": "wreck.py",
    HERE.parent / "fakit" / "layout.py": "layout.py",
    HERE.parent.parent / "LICENSE": "LICENSE",
}


def version():
    text = (PACKAGE / "blender_manifest.toml").read_text(encoding="utf-8")
    return re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)


def build(out_dir=None):
    out_dir = Path(out_dir) if out_dir else HERE / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"factorio_art-{version()}.zip"
    files = sorted(f for f in PACKAGE.iterdir() if f.is_file() and f.suffix in (".py", ".toml"))
    clash = {f.name for f in files} & set(BUNDLED.values())
    if clash:
        sys.exit(f"{PACKAGE} must not hold its own {', '.join(sorted(clash))}: build.py bundles the kit's")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.name)                 # an extension zip has its manifest at the top
        for src, name in BUNDLED.items():
            z.write(src, name)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="folder for the zip (default blender/addon/dist)")
    a = ap.parse_args(argv)
    print(build(a.out))


if __name__ == "__main__":
    if "--" in sys.argv:
        main(sys.argv[sys.argv.index("--") + 1:])
    else:
        main([] if "bpy" in sys.modules else None)      # inside Blender, argv holds Blender's own options
