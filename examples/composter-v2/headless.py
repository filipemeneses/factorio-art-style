"""Run V1 and V2 side by side without requiring a desktop or touching player data."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from baseline import HERE, OUT, prepare
from package_mod import MOD

prepare()
exe = Path(os.environ["FACTORIO_EXE"])
with tempfile.TemporaryDirectory(dir=HERE / "build") as folder:
    tmp = Path(folder)
    mods = tmp / "mods"
    write = tmp / "write"
    scenario = write / "scenarios" / "parity"
    scenario.mkdir(parents=True)
    shutil.copy(HERE / "parity.lua", scenario / "control.lua")
    for mod in (MOD, OUT):
        shutil.copytree(mod, mods / mod.name)
    names = ["base", MOD.name, OUT.name, "quality", "space-age", "elevated-rails", "recycler"]
    (mods / "mod-list.json").write_text(json.dumps({"mods":[
        {"name":name,"enabled":i<3} for i,name in enumerate(names)]}))
    config = tmp / "config.ini"
    config.write_text(f"[path]\nread-data={(exe.parents[2]/'data').as_posix()}\nwrite-data={write.as_posix()}\n")
    result = subprocess.run([exe, "--config", config, "--mod-directory", mods,
                             "--test-scenario", "parity", "--test-ticks", "600"],
                            capture_output=True, timeout=90)
    report = write / "script-output" / "parity.json"
    if result.returncode or not report.exists():
        print((write / "factorio-current.log").read_text(errors="replace")[-1700:])
        raise SystemExit(1)
    target = HERE / "ingame"
    target.mkdir(exist_ok=True)
    shutil.copy(report, target / report.name)
    print(report.read_text())
