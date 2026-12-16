"""Export vehicle form measurements from off-compass sheet slots only."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import gamedata as game
import score
from spritesheet import lab


def fingerprint(im):
    """Ignore transparent margins when checking for reused artwork."""
    cropped = im.crop(im.getbbox())
    return hashlib.sha256(str(cropped.size).encode() + cropped.tobytes()).hexdigest()


def export(exe=None):
    _, data_dir = game.find_game(exe)
    data = game.dump(exe=exe)
    files = game.Files(data_dir)
    vehicles = {}
    seen = set()
    for name in game.PEER_SETS["vehicle"]:
        layers = [l for l in game.main_layers(*game.find_entity(data, name))
                  if not game.is_drawn_separately(l)]
        rotating = [l for l in layers if l.get("direction_count", 1) > 1]
        period = 32 if all(l.get("back_equals_front") for l in rotating) else 64
        samples = {}
        for centre in range(8, period, 16):
            for index in (centre - 1, centre + 1):
                im = game.place([game.frame0(game.oriented_layer(l, index, divisions=64), files)
                                 for l in layers])[0]
                key = fingerprint(im)
                if key in seen:
                    raise ValueError(f"duplicate training frame {name} {index}")
                seen.add(key)
                a = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
                form = score.form(lab(a[..., :3].astype(np.float64))[..., 0], a[..., 3] > 0.5)
                samples[str(index)] = {"sha256": key, **form}
        vehicles[name] = {"period": period, "samples": samples}
    return {"game_version": game.game_version(data_dir), "metrics_version": score.METRICS_VERSION,
            "vehicles": vehicles}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--factorio")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(export(args.factorio), indent=2) + "\n", encoding="utf-8")
